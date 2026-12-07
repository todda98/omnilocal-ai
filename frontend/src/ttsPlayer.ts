let sharedPlaybackCtx: AudioContext | null = null;
let sharedGainNode: GainNode | null = null;

function getPlaybackContext(): AudioContext | null {
  if (typeof window === 'undefined') return null;
  const Ctx = window.AudioContext || (window as any).webkitAudioContext;
  if (!Ctx) return null;
  if (!sharedPlaybackCtx || sharedPlaybackCtx.state === 'closed') {
    sharedPlaybackCtx = new Ctx();
    sharedGainNode = sharedPlaybackCtx.createGain();
    sharedGainNode.gain.value = 1.25;
    sharedGainNode.connect(sharedPlaybackCtx.destination);
  }
  return sharedPlaybackCtx;
}

/**
 * Sblocca l'AudioContext di riproduzione in modo sincrono dentro un tap/click utente
 * (garantisce riproduzione sulle casse principali anche dopo attese asincrone di rete/LLM).
 */
export function unlockSharedAudioSync(): void {
  const ctx = getPlaybackContext();
  if (!ctx) return;
  try {
    if (ctx.state === 'suspended') {
      ctx.resume().catch(() => {});
    }
    const buf = ctx.createBuffer(1, 1, 22050);
    const src = ctx.createBufferSource();
    src.buffer = buf;
    src.connect(sharedGainNode || ctx.destination);
    src.start(0);
  } catch {}
}

export function stripMarkdownForSpeech(raw: string): string {
  return (raw || '')
    .replace(/```[\s\S]*?```/g, ' Blocco di codice omesso. ')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/\[([^\]]+)\]\([^\)]+\)/g, '$1')
    .replace(/https?:\/\/\S+/g, ' link ')
    .replace(/[*_~>#]+/g, ' ')
    .replace(/\|/g, ', ')
    .replace(/\s+/g, ' ')
    .trim();
}

export interface StreamingTtsQueue {
  enqueue: (rawText: string) => void;
  enqueueWavBytes: (wavBytes: ArrayBuffer, fallbackText?: string) => void;
  stop: () => void;
  isBusy: () => boolean;
}

export function createStreamingTtsQueue(
  apiBase: (path: string) => string,
  getSpeed: () => number,
  onSpeakingChange: (speaking: boolean) => void,
  onIdle?: () => void,
  onError?: (msg: string) => void,
  getVoice?: () => string,
  getLanguage?: () => string
): StreamingTtsQueue {
  const queue: Array<{ text: string; audioPromise: Promise<ArrayBuffer | null> }> = [];
  let running = false;
  let aborted = false;
  let activeBufferSource: AudioBufferSourceNode | null = null;
  let activeHtmlAudio: HTMLAudioElement | null = null;
  let activeUrl: string | null = null;
  const controllers = new Set<AbortController>();

  const cleanupHtmlAudio = () => {
    if (activeHtmlAudio) {
      try {
        activeHtmlAudio.onended = null;
        activeHtmlAudio.onerror = null;
        activeHtmlAudio.pause();
      } catch {}
      activeHtmlAudio = null;
    }
    if (activeUrl) {
      try {
        URL.revokeObjectURL(activeUrl);
      } catch {}
      activeUrl = null;
    }
  };

  const fallbackBrowserSpeak = (text: string): Promise<void> =>
    new Promise(resolve => {
      if (aborted || typeof window === 'undefined' || !('speechSynthesis' in window)) {
        resolve();
        return;
      }
      try {
        const utter = new SpeechSynthesisUtterance(text);
        utter.lang = 'it-IT';
        utter.volume = 1.0;
        utter.rate = getSpeed();
        const voices = window.speechSynthesis.getVoices() || [];
        const it = voices.find(v => v.lang.toLowerCase().startsWith('it'));
        if (it) utter.voice = it;
        utter.onend = () => resolve();
        utter.onerror = () => resolve();
        window.speechSynthesis.speak(utter);
      } catch {
        resolve();
      }
    });

  const playViaHtmlAudio = (wavBytes: ArrayBuffer): Promise<boolean> =>
    new Promise(resolve => {
      if (aborted || typeof Audio === 'undefined') {
        resolve(false);
        return;
      }
      cleanupHtmlAudio();
      const blob = new Blob([wavBytes], { type: 'audio/wav' });
      const url = URL.createObjectURL(blob);
      activeUrl = url;
      const el = new Audio(url);
      el.volume = 1.0;
      activeHtmlAudio = el;

      el.onended = () => {
        cleanupHtmlAudio();
        resolve(true);
      };
      el.onerror = () => {
        cleanupHtmlAudio();
        resolve(false);
      };
      const p = el.play();
      if (p && typeof p.catch === 'function') {
        p.catch(err => {
          console.warn('HTMLAudio play blocked/failed:', err);
          cleanupHtmlAudio();
          resolve(false);
        });
      }
    });

  const playViaWebAudio = async (wavBytes: ArrayBuffer): Promise<boolean> => {
    if (aborted) return false;
    const ctx = getPlaybackContext();
    if (!ctx) return false;
    try {
      if (ctx.state === 'suspended') {
        await ctx.resume();
      }
      if (ctx.state !== 'running') {
        return false;
      }
      // Copia il buffer perché decodeAudioData trasferisce la proprietà dell'ArrayBuffer
      const decoded = await ctx.decodeAudioData(wavBytes.slice(0));
      if (aborted) return true;
      await new Promise<void>(resolve => {
        const src = ctx.createBufferSource();
        src.buffer = decoded;
        src.connect(sharedGainNode || ctx.destination);
        activeBufferSource = src;
        src.onended = () => {
          if (activeBufferSource === src) activeBufferSource = null;
          resolve();
        };
        src.start(0);
      });
      return true;
    } catch (err) {
      console.warn('WebAudio playback fallback to HTMLAudio:', err);
      return false;
    }
  };

  const drain = async () => {
    if (running) return;
    running = true;
    onSpeakingChange(true);
    try {
      while (queue.length > 0 && !aborted) {
        const item = queue.shift()!;
        const wavBytes = await item.audioPromise;
        if (aborted) break;
        if (wavBytes && wavBytes.byteLength > 44) {
          let played = await playViaWebAudio(wavBytes);
          if (!played && !aborted) {
            played = await playViaHtmlAudio(wavBytes);
          }
          if (!played && !aborted) {
            onError?.('Audio bloccato dal browser: tocca un punto della pagina o verifica il volume.');
            await fallbackBrowserSpeak(item.text);
          }
        } else if (!aborted) {
          await fallbackBrowserSpeak(item.text);
        }
      }
    } finally {
      running = false;
      onSpeakingChange(false);
      if (!aborted && queue.length === 0) {
        onIdle?.();
      }
    }
  };

  const enqueue = (rawText: string) => {
    const clean = stripMarkdownForSpeech(rawText);
    if (!clean || clean.length < 2) return;
    aborted = false;

    const ctrl = new AbortController();
    controllers.add(ctrl);

    const audioPromise = fetch(apiBase('/api/voice/tts'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        text: clean,
        speed: getSpeed(),
        ...(getVoice?.() ? { voice: getVoice() } : {}),
        ...(getLanguage?.() ? { language: getLanguage() } : {}),
      }),
      signal: ctrl.signal,
    })
      .then(async res => {
        if (!res.ok) throw new Error(`TTS HTTP ${res.status}`);
        return await res.arrayBuffer();
      })
      .catch(err => {
        if (err?.name !== 'AbortError') {
          console.warn('Piper TTS fetch error:', err);
        }
        return null;
      })
      .finally(() => {
        controllers.delete(ctrl);
      });

    queue.push({ text: clean, audioPromise });
    drain();
  };

  const enqueueWavBytes = (wavBytes: ArrayBuffer, fallbackText = '') => {
    if (!wavBytes || wavBytes.byteLength <= 44) return;
    aborted = false;
    queue.push({
      text: stripMarkdownForSpeech(fallbackText),
      audioPromise: Promise.resolve(wavBytes),
    });
    drain();
  };

  const stop = () => {
    aborted = true;
    queue.length = 0;
    controllers.forEach(c => {
      try {
        c.abort();
      } catch {}
    });
    controllers.clear();
    if (activeBufferSource) {
      try {
        activeBufferSource.onended = null;
        activeBufferSource.stop();
        activeBufferSource.disconnect();
      } catch {}
      activeBufferSource = null;
    }
    cleanupHtmlAudio();
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      try {
        window.speechSynthesis.cancel();
      } catch {}
    }
    running = false;
    onSpeakingChange(false);
  };

  return {
    enqueue,
    enqueueWavBytes,
    stop,
    isBusy: () => running || queue.length > 0,
  };
}
