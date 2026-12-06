const SILENT_WAV_DATA_URI =
  'data:audio/wav;base64,UklGRigAAABXQVZFZm10IBIAAAABAAEARKwAAIhYAQACABAAAABkYXRhAgAAAAEA';

let sharedAudioEl: HTMLAudioElement | null = null;

export function getSharedAudioElement(): HTMLAudioElement | null {
  if (typeof window === 'undefined' || typeof Audio === 'undefined') return null;
  if (!sharedAudioEl) {
    sharedAudioEl = new Audio();
    sharedAudioEl.preload = 'auto';
  }
  return sharedAudioEl;
}

/**
 * Sblocca l'audio HTML5 in modo sincrono dentro un evento tap/click dell'utente
 * (necessario su Chrome Android, Samsung Internet e Safari iOS prima di stream asincroni).
 */
export function unlockSharedAudioSync(): void {
  const el = getSharedAudioElement();
  if (!el) return;
  try {
    if (el.paused && !el.src) {
      el.src = SILENT_WAV_DATA_URI;
      const p = el.play();
      if (p && typeof p.catch === 'function') {
        p.catch(() => {});
      }
    }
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
  stop: () => void;
  isBusy: () => boolean;
}

export function createStreamingTtsQueue(
  apiBase: (path: string) => string,
  getSpeed: () => number,
  onSpeakingChange: (speaking: boolean) => void,
  onIdle?: () => void
): StreamingTtsQueue {
  const queue: Array<Promise<Blob | null>> = [];
  let running = false;
  let aborted = false;
  let currentUrl: string | null = null;
  const controllers = new Set<AbortController>();

  const cleanupCurrentUrl = () => {
    if (currentUrl) {
      try {
        URL.revokeObjectURL(currentUrl);
      } catch {}
      currentUrl = null;
    }
  };

  const fallbackBrowserSpeak = (text: string): Promise<void> =>
    new Promise(resolve => {
      if (aborted || typeof window === 'undefined' || !('speechSynthesis' in window)) {
        resolve();
        return;
      }
      const utter = new SpeechSynthesisUtterance(text);
      utter.lang = 'it-IT';
      utter.rate = getSpeed();
      const voices = window.speechSynthesis.getVoices() || [];
      const it = voices.find(v => v.lang.toLowerCase().startsWith('it'));
      if (it) utter.voice = it;
      utter.onend = () => resolve();
      utter.onerror = () => resolve();
      window.speechSynthesis.speak(utter);
    });

  const playBlob = (blob: Blob): Promise<void> =>
    new Promise(resolve => {
      if (aborted) {
        resolve();
        return;
      }
      const el = getSharedAudioElement();
      if (!el) {
        resolve();
        return;
      }
      cleanupCurrentUrl();
      const url = URL.createObjectURL(blob);
      currentUrl = url;
      el.onended = () => {
        cleanupCurrentUrl();
        resolve();
      };
      el.onerror = () => {
        cleanupCurrentUrl();
        resolve();
      };
      el.src = url;
      el.playbackRate = 1.0;
      const playPromise = el.play();
      if (playPromise && typeof playPromise.catch === 'function') {
        playPromise.catch(() => {
          cleanupCurrentUrl();
          resolve();
        });
      }
    });

  const drain = async () => {
    if (running) return;
    running = true;
    onSpeakingChange(true);
    try {
      while (queue.length > 0 && !aborted) {
        const nextPromise = queue.shift()!;
        const blob = await nextPromise;
        if (aborted) break;
        if (blob && blob.size > 44) {
          await playBlob(blob);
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

    // Prefetch parallelo del WAV dal server (Piper TTS neurale italiano)
    const fetchPromise = fetch(apiBase('/api/voice/tts'), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ text: clean, speed: getSpeed() }),
      signal: ctrl.signal,
    })
      .then(async res => {
        if (!res.ok) throw new Error(`TTS HTTP ${res.status}`);
        return await res.blob();
      })
      .catch(async () => {
        if (aborted) return null;
        await fallbackBrowserSpeak(clean);
        return null;
      })
      .finally(() => {
        controllers.delete(ctrl);
      });

    queue.push(fetchPromise);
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
    const el = getSharedAudioElement();
    if (el) {
      try {
        el.onended = null;
        el.onerror = null;
        el.pause();
        el.removeAttribute('src');
        el.load();
      } catch {}
    }
    cleanupCurrentUrl();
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
    stop,
    isBusy: () => running || queue.length > 0,
  };
}
