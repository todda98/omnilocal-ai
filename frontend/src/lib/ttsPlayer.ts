import type { VoiceStyleConfig } from '../types';

let sharedPlaybackCtx: AudioContext | null = null;
let sharedGainNode: GainNode | null = null;
let activePreviewEl: HTMLAudioElement | null = null;

export function stopPreviewAudio() {
  if (activePreviewEl) {
    try {
      activePreviewEl.pause();
      activePreviewEl.currentTime = 0;
    } catch {}
    activePreviewEl = null;
  }
}

export function registerPreviewAudio(el: HTMLAudioElement | null) {
  if (!el) return;
  if (activePreviewEl && activePreviewEl !== el) {
    try {
      activePreviewEl.pause();
      activePreviewEl.currentTime = 0;
    } catch {}
  }
  activePreviewEl = el;
}

export function playSinglePreviewAudio(el: HTMLAudioElement | null) {
  if (!el) return;
  registerPreviewAudio(el);
  try {
    el.currentTime = 0;
  } catch {}
  void el.play().catch(() => {});
}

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

const LATEX_WORDS: Record<string, string> = {
  alpha: 'alfa', beta: 'beta', gamma: 'gamma', delta: 'delta', epsilon: 'epsilon',
  zeta: 'zeta', eta: 'eta', theta: 'teta', iota: 'iota', kappa: 'kappa', lambda: 'lambda',
  mu: 'mu', nu: 'nu', xi: 'xi', pi: 'pi greco', rho: 'ro', sigma: 'sigma', tau: 'tau',
  phi: 'fi', chi: 'chi', psi: 'psi', omega: 'omega',
  Gamma: 'gamma maiuscolo', Delta: 'delta maiuscolo', Theta: 'teta maiuscolo',
  Lambda: 'lambda maiuscolo', Sigma: 'sigma maiuscolo', Phi: 'fi maiuscolo', Omega: 'omega maiuscolo',
  sin: 'seno di', cos: 'coseno di', tan: 'tangente di', cot: 'cotangente di',
  sec: 'secante di', csc: 'cosecante di', sinh: 'seno iperbolico di', cosh: 'coseno iperbolico di',
  log: 'logaritmo di', ln: 'logaritmo naturale di', lg: 'logaritmo di',
  exp: 'esponenziale di', lim: 'limite', min: 'minimo', max: 'massimo', sup: 'sup', inf: 'inf',
  det: 'determinante di', tr: 'traccia di', ker: 'nucleo di',
  leq: 'minore o uguale a', le: 'minore o uguale a', geq: 'maggiore o uguale a', ge: 'maggiore o uguale a',
  neq: 'diverso da', ne: 'diverso da', approx: 'circa', sim: 'simile a', cong: 'congruente a',
  to: 'che tende a', rightarrow: 'che tende a', gets: 'che tende a', mapsto: 'mappa in',
  infty: 'infinito', cdot: 'per', times: 'per', div: 'diviso',
  pm: 'piu o meno', mp: 'meno o piu', sum: 'sommatoria', prod: 'prodotto', int: 'integrale',
  partial: 'derivata parziale', nabla: 'nabla', forall: 'per ogni', exists: 'esiste',
  in: 'appartiene a', notin: 'non appartiene a', subset: 'incluso in', supset: 'contiene',
  cup: 'unione', cap: 'intersezione', emptyset: 'insieme vuoto', propto: 'proporzionale a',
  angle: 'angolo', perp: 'perpendicolare a', parallel: 'parallelo a',
  text: '', mathrm: '', mathbf: '', mathit: '', operatorname: '', displaystyle: '', limits: '',
};

function _readLatexGroup(s: string, openIdx: number): [string, number] {
  let depth = 0;
  for (let i = openIdx; i < s.length; i++) {
    if (s[i] === '{') depth++;
    else if (s[i] === '}') {
      depth--;
      if (depth === 0) return [s.slice(openIdx + 1, i), i + 1];
    }
  }
  return [s.slice(openIdx + 1), s.length];
}

function _spokenExponent(raw: string): string {
  const t = latexToSpeech(raw).trim();
  if (t === '2') return 'al quadrato';
  if (t === '3') return 'al cubo';
  return `alla ${t}`;
}

/** Converte un frammento LaTeX in testo italiano parlato (formule lette, non omesse). */
export function latexToSpeech(tex: string): string {
  let s = ` ${(tex || '').replace(/\\\[/g, ' ').replace(/\\\]/g, ' ')} `;

  // \text{...} conserva il testo; le strutture con argomenti si espandono ricorsivamente.
  s = s.replace(/\\text(?:rm|sf|tt)?\{([^{}]*)\}/g, ' $1 ');
  const structural = ['frac', 'dfrac', 'tfrac'];
  for (let guard = 0; guard < 40; guard++) {
    const m = new RegExp(`\\\\(${structural.join('|')})\\s*\\{`).exec(s);
    if (!m) break;
    const open1 = m.index + m[0].length - 1;
    const [num, afterNum] = _readLatexGroup(s, open1);
    let den = '';
    let afterDen = afterNum;
    const open2 = s.indexOf('{', afterNum);
    if (open2 >= 0 && /^\s*$/.test(s.slice(afterNum, open2))) {
      [den, afterDen] = _readLatexGroup(s, open2);
    }
    s = `${s.slice(0, m.index)} (${latexToSpeech(num)}) fratto (${latexToSpeech(den)}) ${s.slice(afterDen)}`;
  }
  for (let guard = 0; guard < 20; guard++) {
    const m = /\\sqrt\s*(\[[^\]]*\])?\s*\{/.exec(s);
    if (!m) break;
    const rootIdx = m[1] ? m[1].replace(/[\[\]]/g, '').trim() : '';
    const open = m.index + m[0].length - 1;
    const [inner, after] = _readLatexGroup(s, open);
    const ordinals: Record<string, string> = {
      '2': 'quadrata', '3': 'terza', '4': 'quarta', '5': 'quinta', '6': 'sesta', '7': 'settima', '8': 'ottava',
    };
    const rootWords = rootIdx
      ? ` ${ordinals[latexToSpeech(rootIdx).trim()] || `${latexToSpeech(rootIdx).trim()} esima`}`
      : '';
    s = `${s.slice(0, m.index)} radice${rootWords} di (${latexToSpeech(inner)}) ${s.slice(after)}`;
  }
  s = s.replace(/\\lim\s*_?\s*\{([^{}]*)\}/g, (_m, sub: string) => ` limite per ${latexToSpeech(sub)} `);
  s = s.replace(/\\sum\s*_?\s*\{([^{}]*)\}/g, (_m, sub: string) => ` sommatoria per ${latexToSpeech(sub)} `);
  s = s.replace(/\\prod\s*_?\s*\{([^{}]*)\}/g, (_m, sub: string) => ` prodotto per ${latexToSpeech(sub)} `);
  s = s.replace(/\\int\s*_?\s*\{([^{}]*)\}/g, (_m, sub: string) => ` integrale ${latexToSpeech(sub)} `);

  // Parole/comandi noti (greco, funzioni, relazioni).
  s = s.replace(/\\([a-zA-Z]+)/g, (_m, cmd: string) => {
    const w = LATEX_WORDS[cmd];
    return w !== undefined ? ` ${w} ` : ' ';
  });

  // Apici e pedici (gruppi e singoli caratteri).
  s = s.replace(/([A-Za-z0-9)])\s*\^\{([^{}]*)\}/g, (_m, b: string, e: string) => `${b} ${_spokenExponent(e)}`);
  s = s.replace(/([A-Za-z0-9)])\s*\^(-?\d+)/g, (_m, b: string, e: string) => `${b} ${_spokenExponent(e)}`);
  s = s.replace(/([A-Za-z0-9)])\s*\^([A-Za-z])/g, (_m, b: string, e: string) => `${b} ${_spokenExponent(e)}`);
  s = s.replace(/([A-Za-z0-9)])_\{([^{}]*)\}/g, (_m, b: string, e: string) => `${b} ${latexToSpeech(e)}`);
  s = s.replace(/([A-Za-z0-9)])_([A-Za-z0-9])/g, '$1 $2');
  s = s.replace(/([A-Za-z0-9)])_\{([^{}]*)\}/g, (_m, b: string, e: string) => `${b} ${latexToSpeech(e)}`);
  s = s.replace(/([A-Za-z0-9)])_(\d+)/g, '$1 $2');

  // Simboli rimasti dentro la formula: letti a parole.
  s = s.replace(/<=/g, ' minore o uguale a ')
       .replace(/>=/g, ' maggiore o uguale a ')
       .replace(/!=/g, ' diverso da ')
       .replace(/=/g, ' uguale ')
       .replace(/</g, ' minore di ')
       .replace(/>/g, ' maggiore di ')
       .replace(/\//g, ' fratto ')
       .replace(/\*/g, ' per ')
       .replace(/\+/g, ' piu ')
       .replace(/-/g, ' meno ')
       .replace(/[{}\\()[\]]/g, ' ');
  return s.replace(/\s+/g, ' ').trim();
}

export function stripMarkdownForSpeech(raw: string): string {
  return (raw || '')
    .replace(/```[\s\S]*?```/g, ' Blocco di codice omesso. ')
    .replace(/`([^`]+)`/g, '$1')
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/https?:\/\/\S+/g, ' link ')
    // Valute ($75.66, -$4.22): lette come importi, mai accoppiate come formule.
    .replace(/([+\-−]?)\$\s*(\d[\d.,]*)/g, (_m, sign: string, num: string) =>
      ` ${sign === '-' || sign === '−' ? 'meno ' : ''}${num} dollari `)
    // Formule LaTeX (display e inline): lette in parole italiane,
    // mai come simboli grezzi ("dollaro dollaro parentesi...").
    .replace(/\$\$([\s\S]*?)\$\$/g, (_m, tex: string) => ` ${latexToSpeech(tex)} `)
    .replace(/\$([^$\n]*)\$/g, (_m, tex: string) => {
      // Coppia di $ da valuta ("+$75.66 lordi ... fee $36.54"): non e' matematica.
      const t = (tex || '').trim();
      if (/^[+\-]?\d[\d.,\s]*$/.test(t)) return ` ${t} dollari `;
      return ` ${latexToSpeech(tex)} `;
    })
    .replace(/\\[a-zA-Z]+/g, ' ')
    // Emoji e pittogrammi: rimossi (alcuni sintetizzatori li leggono col nome).
    .replace(/[\p{Extended_Pictographic}\uFE0F\u200D]/gu, ' ')
    // Simboli residui di markup/formattazione: via tutto tranne lettere,
    // numeri e punteggiatura comune (apostrofo incluso per l'italiano).
    .replace(/[$^_{}\\|~`()[\]]/g, ' ')
    .replace(/[^\p{L}\p{N}\s'.,;:!?%+\-]/gu, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

const EDGE_FALLBACK_BY_LANG: Record<string, string> = {
  it: 'edge:it-IT-IsabellaNeural',
  en: 'edge:en-US-AriaNeural',
  es: 'edge:es-ES-ElviraNeural',
  fr: 'edge:fr-FR-DeniseNeural',
  de: 'edge:de-DE-KatjaNeural',
};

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
  getLanguage?: () => string,
  getVoiceStyle?: () => VoiceStyleConfig | undefined,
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
          // HTMLAudio prima: piu' affidabile di WebAudio nelle WebView Android.
          let played = await playViaHtmlAudio(wavBytes);
          if (!played && !aborted) {
            played = await playViaWebAudio(wavBytes);
          }
          if (!played && !aborted) {
            onError?.('Audio bloccato dal browser: tocca un punto della pagina o verifica il volume.');
            await fallbackBrowserSpeak(item.text);
          }
        } else if (!aborted) {
          onError?.('Audio non ricevuto dal server: uso la voce di sistema.');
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

    const fetchTts = async (voiceOverride?: string): Promise<ArrayBuffer | null> => {
      // Timeout per-tentativo: un motore GPU occupato non deve lasciare
      // l'utente in silenzio appeso. Controller separato per tentativo,
      // collegato allo stop() esterno.
      const c2 = new AbortController();
      controllers.add(c2);
      const onOuterAbort = () => { try { c2.abort(); } catch {} };
      if (ctrl.signal.aborted) onOuterAbort();
      else ctrl.signal.addEventListener('abort', onOuterAbort, { once: true });
      const timeoutId = setTimeout(onOuterAbort, 45000);
      try {
        const res = await fetch(apiBase('/api/voice/tts'), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            text: clean,
            speed: getSpeed(),
            ...(voiceOverride ? { voice: voiceOverride } : getVoice?.() ? { voice: getVoice() } : {}),
            ...(getLanguage?.() ? { language: getLanguage() } : {}),
            ...(getVoiceStyle?.() ? { voice_style: getVoiceStyle() } : {}),
          }),
          signal: c2.signal,
        });
        if (!res.ok) throw new Error(`TTS HTTP ${res.status}`);
        return await res.arrayBuffer();
      } catch (err) {
        if ((err as any)?.name !== 'AbortError') {
          console.warn('TTS fetch error:', err);
        }
        return null;
      } finally {
        clearTimeout(timeoutId);
        try { ctrl.signal.removeEventListener('abort', onOuterAbort); } catch {}
        controllers.delete(c2);
      }
    };

    const audioPromise = (async () => {
      let buf = await fetchTts();
      if (!buf && !aborted) {
        // Retry con voce Edge (cloud, sempre pronta) se il motore scelto
        // (es. Qwen3 GPU) non risponde o e' in errore.
        const lang = (getLanguage?.() || 'it').toLowerCase();
        buf = await fetchTts(EDGE_FALLBACK_BY_LANG[lang] || EDGE_FALLBACK_BY_LANG.it);
      }
      return buf;
    })().finally(() => {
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
