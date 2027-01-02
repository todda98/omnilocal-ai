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

const LATEX_WORDS_IT: Record<string, string> = {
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

const LATEX_WORDS_EN: Record<string, string> = {
  alpha: 'alpha', beta: 'beta', gamma: 'gamma', delta: 'delta', epsilon: 'epsilon',
  zeta: 'zeta', eta: 'eta', theta: 'theta', iota: 'iota', kappa: 'kappa', lambda: 'lambda',
  mu: 'mu', nu: 'nu', xi: 'xi', pi: 'pi', rho: 'rho', sigma: 'sigma', tau: 'tau',
  phi: 'phi', chi: 'chi', psi: 'psi', omega: 'omega',
  Gamma: 'capital gamma', Delta: 'capital delta', Theta: 'capital theta',
  Lambda: 'capital lambda', Sigma: 'capital sigma', Phi: 'capital phi', Omega: 'capital omega',
  sin: 'sine of', cos: 'cosine of', tan: 'tangent of', cot: 'cotangent of',
  sec: 'secant of', csc: 'cosecant of', sinh: 'hyperbolic sine of', cosh: 'hyperbolic cosine of',
  log: 'log of', ln: 'natural log of', lg: 'log of',
  exp: 'exponential of', lim: 'limit', min: 'minimum', max: 'maximum', sup: 'sup', inf: 'inf',
  det: 'determinant of', tr: 'trace of', ker: 'kernel of',
  leq: 'less than or equal to', le: 'less than or equal to', geq: 'greater than or equal to', ge: 'greater than or equal to',
  neq: 'not equal to', ne: 'not equal to', approx: 'approximately', sim: 'similar to', cong: 'congruent to',
  to: 'approaches', rightarrow: 'approaches', gets: 'approaches', mapsto: 'maps to',
  infty: 'infinity', cdot: 'times', times: 'times', div: 'divided by',
  pm: 'plus or minus', mp: 'minus or plus', sum: 'sum', prod: 'product', int: 'integral',
  partial: 'partial derivative', nabla: 'nabla', forall: 'for all', exists: 'there exists',
  in: 'in', notin: 'not in', subset: 'subset of', supset: 'superset of',
  cup: 'union', cap: 'intersection', emptyset: 'empty set', propto: 'proportional to',
  angle: 'angle', perp: 'perpendicular to', parallel: 'parallel to',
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

function _spokenExponent(raw: string, lang: 'en' | 'it'): string {
  const t = latexToSpeech(raw, lang).trim();
  if (lang === 'it') {
    if (t === '2') return 'al quadrato';
    if (t === '3') return 'al cubo';
    return `alla ${t}`;
  }
  if (t === '2') return 'squared';
  if (t === '3') return 'cubed';
  return `to the power of ${t}`;
}

/** Converte un frammento LaTeX in testo parlato (EN o IT). */
export function latexToSpeech(tex: string, lang: 'en' | 'it' = 'en'): string {
  const isIt = lang === 'it';
  const wordsMap = isIt ? LATEX_WORDS_IT : LATEX_WORDS_EN;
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
    const overWord = isIt ? 'fratto' : 'over';
    s = `${s.slice(0, m.index)} (${latexToSpeech(num, lang)}) ${overWord} (${latexToSpeech(den, lang)}) ${s.slice(afterDen)}`;
  }
  for (let guard = 0; guard < 20; guard++) {
    const m = /\\sqrt\s*(\[[^\]]*\])?\s*\{/.exec(s);
    if (!m) break;
    const rootIdx = m[1] ? m[1].replace(/[\[\]]/g, '').trim() : '';
    const open = m.index + m[0].length - 1;
    const [inner, after] = _readLatexGroup(s, open);
    if (isIt) {
      const ordinals: Record<string, string> = {
        '2': 'quadrata', '3': 'terza', '4': 'quarta', '5': 'quinta', '6': 'sesta', '7': 'settima', '8': 'ottava',
      };
      const rootWords = rootIdx
        ? ` ${ordinals[latexToSpeech(rootIdx, lang).trim()] || `${latexToSpeech(rootIdx, lang).trim()} esima`}`
        : '';
      s = `${s.slice(0, m.index)} radice${rootWords} di (${latexToSpeech(inner, lang)}) ${s.slice(after)}`;
    } else {
      const ordinals: Record<string, string> = {
        '2': 'square', '3': 'cube', '4': 'fourth', '5': 'fifth', '6': 'sixth', '7': 'seventh', '8': 'eighth',
      };
      const rootLabel = rootIdx
        ? `${ordinals[latexToSpeech(rootIdx, lang).trim()] || `${latexToSpeech(rootIdx, lang).trim()}th`} root of`
        : 'square root of';
      s = `${s.slice(0, m.index)} ${rootLabel} (${latexToSpeech(inner, lang)}) ${s.slice(after)}`;
    }
  }
  s = s.replace(/\\lim\s*_?\s*\{([^{}]*)\}/g, (_m, sub: string) =>
    isIt ? ` limite per ${latexToSpeech(sub, lang)} ` : ` limit as ${latexToSpeech(sub, lang)} `);
  s = s.replace(/\\sum\s*_?\s*\{([^{}]*)\}/g, (_m, sub: string) =>
    isIt ? ` sommatoria per ${latexToSpeech(sub, lang)} ` : ` sum over ${latexToSpeech(sub, lang)} `);
  s = s.replace(/\\prod\s*_?\s*\{([^{}]*)\}/g, (_m, sub: string) =>
    isIt ? ` prodotto per ${latexToSpeech(sub, lang)} ` : ` product over ${latexToSpeech(sub, lang)} `);
  s = s.replace(/\\int\s*_?\s*\{([^{}]*)\}/g, (_m, sub: string) =>
    isIt ? ` integrale ${latexToSpeech(sub, lang)} ` : ` integral ${latexToSpeech(sub, lang)} `);

  // Parole/comandi noti (greco, funzioni, relazioni).
  s = s.replace(/\\([a-zA-Z]+)/g, (_m, cmd: string) => {
    const w = wordsMap[cmd];
    return w !== undefined ? ` ${w} ` : ' ';
  });

  // Apici e pedici (gruppi e singoli caratteri).
  s = s.replace(/([A-Za-z0-9)])\s*\^\{([^{}]*)\}/g, (_m, b: string, e: string) => `${b} ${_spokenExponent(e, lang)}`);
  s = s.replace(/([A-Za-z0-9)])\s*\^(-?\d+)/g, (_m, b: string, e: string) => `${b} ${_spokenExponent(e, lang)}`);
  s = s.replace(/([A-Za-z0-9)])\s*\^([A-Za-z])/g, (_m, b: string, e: string) => `${b} ${_spokenExponent(e, lang)}`);
  s = s.replace(/([A-Za-z0-9)])_\{([^{}]*)\}/g, (_m, b: string, e: string) => `${b} ${latexToSpeech(e, lang)}`);
  s = s.replace(/([A-Za-z0-9)])_([A-Za-z0-9])/g, '$1 $2');
  s = s.replace(/([A-Za-z0-9)])_(\d+)/g, '$1 $2');

  // Simboli rimasti dentro la formula: letti a parole.
  if (isIt) {
    s = s.replace(/<=/g, ' minore o uguale a ')
         .replace(/>=/g, ' maggiore o uguale a ')
         .replace(/!=/g, ' diverso da ')
         .replace(/=/g, ' uguale ')
         .replace(/</g, ' minore di ')
         .replace(/>/g, ' maggiore di ')
         .replace(/\//g, ' fratto ')
         .replace(/\*/g, ' per ')
         .replace(/\+/g, ' piu ')
         .replace(/-/g, ' meno ');
  } else {
    s = s.replace(/<=/g, ' less than or equal to ')
         .replace(/>=/g, ' greater than or equal to ')
         .replace(/!=/g, ' not equal to ')
         .replace(/=/g, ' equals ')
         .replace(/</g, ' less than ')
         .replace(/>/g, ' greater than ')
         .replace(/\//g, ' over ')
         .replace(/\*/g, ' times ')
         .replace(/\+/g, ' plus ')
         .replace(/-/g, ' minus ');
  }
  s = s.replace(/[{}\\()[\]]/g, ' ');
  return s.replace(/\s+/g, ' ').trim();
}

const BRIEFING_ENUM_EN: ReadonlyArray<readonly [string, string]> = [
  ['active_block_then_light_admin', 'active focus block followed by light admin'],
  ['low_friction_maintenance', 'low-friction maintenance'],
  ['morning_deep_work', 'morning deep work'],
  ['smart_casual', 'smart casual'],
  ['warming_up', 'warming up'],
  ['on_track', 'on track'],
  ['drifting', 'needs attention'],
  ['resting', 'resting'],
];

const BRIEFING_ENUM_IT: ReadonlyArray<readonly [string, string]> = [
  ['active_block_then_light_admin', 'blocco attivo seguito da attività leggere'],
  ['low_friction_maintenance', 'manutenzione a basso carico'],
  ['morning_deep_work', 'lavoro concentrato al mattino'],
  ['smart_casual', 'smart casual'],
  ['warming_up', 'in ripresa'],
  ['on_track', 'in linea'],
  ['drifting', 'da riprendere'],
  ['resting', 'a riposo'],
];

const PRIORITY_EN: Record<string, string> = {
  high: 'High priority: ',
  medium: 'Medium priority: ',
  low: 'Low priority: ',
};

const PRIORITY_IT: Record<string, string> = {
  high: 'Priorità alta: ',
  medium: 'Priorità media: ',
  low: 'Priorità bassa: ',
};

function _replaceKnownEnums(text: string, isIt: boolean): string {
  const mapping = isIt ? BRIEFING_ENUM_IT : BRIEFING_ENUM_EN;
  let out = text;
  for (const [key, label] of mapping) {
    out = out.replace(new RegExp(`\\b${key}\\b`, 'gi'), label);
  }
  return out;
}

function _replacePriorityTags(text: string, isIt: boolean): string {
  const pmap = isIt ? PRIORITY_IT : PRIORITY_EN;
  return text.replace(/\[(high|medium|low)\]\s*/gi, (_m, p: string) => pmap[p.toLowerCase()] || '');
}

function _stripEmphasis(text: string): string {
  let out = text;
  for (let i = 0; i < 3; i++) {
    const prev = out;
    out = out
      .replace(/\*\*([^\n*]+?)\*\*/g, '$1')
      .replace(/__([^\n_]+?)__/g, '$1')
      .replace(/~~([^\n~]+?)~~/g, '$1')
      .replace(/(?<!\w)\*([^\s*\n](?:[^\n*]*?[^\s*\n])?)\*(?!\w)/g, '$1')
      .replace(/(?<!\w)_([^\s_\n](?:[^\n_]*?[^\s_\n])?)_(?!\w)/g, '$1');
    if (out === prev) break;
  }
  return out;
}

function _ensureTerminalPause(segment: string): string {
  let s = segment.trim();
  if (!s) return '';
  if (s.endsWith(',') || s.endsWith(' -') || s.endsWith(' –') || s.endsWith(' —')) {
    s = s.replace(/[,;:\-–—]+$/, '').trim();
  }
  if (!s) return '';
  if ('.!?:;…'.includes(s[s.length - 1])) return s;
  return `${s}.`;
}

export function formatBriefingForSpeech(raw: string, lang: 'en' | 'it' = 'en'): string {
  if (!raw || !raw.trim()) return '';
  const isIt = String(lang || 'en').trim().toLowerCase().startsWith('it');

  let s = raw.replace(/\r\n/g, '\n').replace(/\r/g, '\n');

  // 1. Code blocks, images, links, URLs, inline code
  s = s
    .replace(/```[\s\S]*?```/g, isIt ? ' Blocco di codice omesso. ' : ' Code block omitted. ')
    .replace(/!\[([^\]]*)\]\([^)]+\)/g, (_m, alt: string) => (alt.trim() ? ` ${alt.trim()} ` : ' '))
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/https?:\/\/[^\s)\]>,;!?"']+(?:[.,;:!?](?=\S)[^\s)\]>,;!?"']*)*/g, ' link ')
    .replace(/`([^`\n]+)`/g, '$1');

  // 2. Known snake_case enum tokens before general underscore stripping
  s = _replaceKnownEnums(s, isIt);

  // 3. Structural markdown (headings, horizontal rules, blockquotes, lists)
  const spokenLines: string[] = [];
  for (const rawLine of s.split('\n')) {
    let line = rawLine.trim();
    if (!line) continue;

    if (/^\s*([-*_])(?:\s*\1){2,}\s*$/.test(line) || /^\s*\|?\s*:?-{2,}:?(?:\s*\|\s*:?-{2,}:?)+\s*\|?\s*$/.test(line)) {
      if (spokenLines.length > 0) {
        spokenLines[spokenLines.length - 1] = _ensureTerminalPause(spokenLines[spokenLines.length - 1]);
      }
      continue;
    }

    line = line.replace(/^\s*(?:>\s*)+/, '').trim();
    if (!line) continue;

    const headMatch = /^\s*#{1,6}\s+(.+?)\s*#*\s*$/.exec(line);
    if (headMatch) {
      const body = _ensureTerminalPause(_replacePriorityTags(_stripEmphasis(headMatch[1]), isIt));
      if (body) spokenLines.push(body);
      continue;
    }

    const numMatch = /^\s*(\d+)[.)]\s+(.+)$/.exec(line);
    if (numMatch) {
      const body = _replacePriorityTags(_stripEmphasis(numMatch[2]), isIt);
      const formatted = _ensureTerminalPause(`${numMatch[1]}, ${body}`);
      if (formatted) spokenLines.push(formatted);
      continue;
    }

    const bulMatch = /^\s*[-*•+]\s+(.+)$/.exec(line);
    if (bulMatch) {
      const body = _ensureTerminalPause(_replacePriorityTags(_stripEmphasis(bulMatch[1]), isIt));
      if (body) spokenLines.push(body);
      continue;
    }

    line = _replacePriorityTags(_stripEmphasis(line), isIt);
    if (line) spokenLines.push(line);
  }

  s = spokenLines.join(' ');

  // 4. Inline HR, emphasis leftovers, underscores, separators
  s = s
    .replace(/(?:^|\s)[-*_]{3,}(?=\s|$|[.,;:!?])/g, '. ')
    .replace(/_/g, ' ');
  s = _stripEmphasis(s);
  s = s
    .replace(/\s*[·|]\s*/g, ', ')
    .replace(/\s*[—–]\s*/g, ', ')
    .replace(/\s+&\s+/g, isIt ? ' e ' : ' and ');

  // 5. Strip emojis/pictographs and remaining formatting symbols
  s = s
    .replace(/[\p{Extended_Pictographic}\uFE0F\u200D]/gu, ' ')
    .replace(/[^\p{L}\p{N}\s.,;:!?%°/+'’()-]/gu, ' ');

  // 6. Cleanup hyphens, punctuation, and whitespace (preserving 07:30, 18.5°C, 60/100, low-friction, -5)
  let out = s
    .replace(/\s*-{2,}\s*/g, ', ')
    .replace(/\s+-\s+/g, ', ')
    .replace(/(?<!\w)-(?!\d)/g, ' ')
    .replace(/(?<=\w)-(?!\w|\d)/g, ' ');

  for (let i = 0; i < 6; i++) {
    const prev = out;
    out = out
      .replace(/\s+/g, ' ')
      .trim()
      .replace(/\(\s*[,.;:\s-]*\s*\)/g, ' ')
      .replace(/\s+([.,;:!?])/g, '$1')
      .replace(/[,;:]+\s*([.!?:;])/g, '$1')
      .replace(/([.!?:;])\s*[,;:]+/g, '$1')
      .replace(/([!?])\s*\.+/g, '$1')
      .replace(/\.+\s*([!?])/g, '$1')
      .replace(/\.{2,}/g, '.')
      .replace(/,{2,}/g, ',')
      .replace(/;{2,}/g, ';')
      .replace(/:{2,}/g, ':')
      .replace(/([.,;:!?])(?=\p{L})/gu, '$1 ')
      .replace(/^[.,;:!?]+\s*/, '')
      .replace(/[,;:]+\s*$/, '')
      .replace(/\s+/g, ' ')
      .trim();
    if (out === prev) break;
  }
  return out;
}

export function stripMarkdownForSpeech(raw: string, lang: 'en' | 'it' = 'en'): string {
  const isIt = String(lang || 'en').trim().toLowerCase().startsWith('it');
  const effLang: 'en' | 'it' = isIt ? 'it' : 'en';
  const currencyWord = isIt ? 'dollari' : 'dollars';
  const minusWord = isIt ? 'meno ' : 'minus ';

  const withMath = (raw || '')
    .replace(/```[\s\S]*?```/g, isIt ? ' Blocco di codice omesso. ' : ' Code block omitted. ')
    .replace(/`([^`\n]+)`/g, '$1')
    .replace(/\[([^\]]+)\]\([^)]+\)/g, '$1')
    .replace(/https?:\/\/\S+/g, ' link ')
    // Valute ($75.66, -$4.22): lette come importi, mai accoppiate come formule.
    .replace(/([+\-−]?)\$\s*(\d[\d.,]*)/g, (_m, sign: string, num: string) =>
      ` ${sign === '-' || sign === '−' ? minusWord : ''}${num} ${currencyWord} `)
    // Formule LaTeX (display e inline): lette nella lingua attiva, mai simboli grezzi.
    .replace(/\$\$([\s\S]*?)\$\$/g, (_m, tex: string) => ` ${latexToSpeech(tex, effLang)} `)
    .replace(/\$([^$\n]*)\$/g, (_m, tex: string) => {
      const t = (tex || '').trim();
      if (/^[+\-]?\d[\d.,\s]*$/.test(t)) return ` ${t} ${currencyWord} `;
      return ` ${latexToSpeech(tex, effLang)} `;
    })
    .replace(/\\[a-zA-Z]+/g, ' ');

  return formatBriefingForSpeech(withMath, effLang);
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
  getLocalOnly?: () => boolean,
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

  const resolveSpeechLang = (): 'en' | 'it' => {
    const raw = (getLanguage?.() || '').trim().toLowerCase();
    return raw.startsWith('it') ? 'it' : 'en';
  };

  const fallbackBrowserSpeak = (text: string): Promise<void> =>
    new Promise(resolve => {
      if (aborted || typeof window === 'undefined' || !('speechSynthesis' in window)) {
        resolve();
        return;
      }
      try {
        const utter = new SpeechSynthesisUtterance(text);
        const effLang = resolveSpeechLang();
        utter.lang = effLang === 'it' ? 'it-IT' : 'en-US';
        utter.volume = 1.0;
        utter.rate = getSpeed();
        const voices = window.speechSynthesis.getVoices() || [];
        const matched = voices.find(v => v.lang.toLowerCase().startsWith(effLang));
        if (matched) utter.voice = matched;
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
            onError?.(
              (() => { try { return localStorage.getItem('omnilocal-lang') === 'it'; } catch { return false; } })()
                ? 'Audio bloccato dal browser: tocca un punto della pagina o verifica il volume.'
                : 'Audio blocked by the browser: tap anywhere on the page or check volume.',
            );
            await fallbackBrowserSpeak(item.text);
          }
        } else if (!aborted) {
          onError?.(
            (() => { try { return localStorage.getItem('omnilocal-lang') === 'it'; } catch { return false; } })()
              ? 'Audio non ricevuto dal server: uso la voce di sistema.'
              : 'No audio received from server: falling back to system voice.',
          );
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
    const clean = stripMarkdownForSpeech(rawText, resolveSpeechLang());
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
            ...(getLocalOnly?.() ? { local_only: true } : {}),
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
      if (!buf && !aborted && !getLocalOnly?.()) {
        // Retry con voce Edge (cloud, sempre pronta) solo se local_only NON e' attivo.
        const lang = (getLanguage?.() || 'en').toLowerCase();
        buf = await fetchTts(EDGE_FALLBACK_BY_LANG[lang] || EDGE_FALLBACK_BY_LANG.en);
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
      text: stripMarkdownForSpeech(fallbackText, resolveSpeechLang()),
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
