/**
 * Gestione esplicita di stop, risposta parziale ed errore per WebLLM (OL-11).
 *
 * - Propaga un esito tipizzato (`completed` | `aborted` | `error`) invece di
 *   restituire una stringa grezza che confonde annullamento e risposta vuota.
 * - Verifica `AbortSignal` prima dell'inizializzazione, durante il caricamento,
 *   prima della richiesta e durante lo streaming.
 * - Invoca `engine.interruptGenerate()` (supportato da `@mlc-ai/web-llm@0.2.89`)
 *   quando il segnale viene annullato durante la generazione.
 * - Gestisce lo stop PRIMA del fallback ibrido e impedisce perdite di messaggi
 *   al cambio conversazione.
 */

export type WebLlmAbortStage = 'before_init' | 'during_init' | 'before_request' | 'streaming';

export type WebLlmStreamOutcome =
  | { status: 'completed'; text: string; finishReason?: string }
  | { status: 'aborted'; partialText: string; stage: WebLlmAbortStage }
  | { status: 'error'; message: string; partialText: string };

export interface WebLlmEngineLike {
  interruptGenerate?: () => void | Promise<void>;
  chat: {
    completions: {
      create: (params: {
        messages: Array<{ role: 'system' | 'user' | 'assistant'; content: string }>;
        temperature: number;
        max_tokens: number;
        stream: true;
      }) => Promise<AsyncIterable<{ choices?: Array<{ delta?: { content?: string }; finish_reason?: string | null }> }>>;
    };
  };
}

export interface WebLlmRunParams {
  messages: Array<{ role: 'system' | 'user' | 'assistant'; content: string }>;
  temperature?: number;
  maxTokens?: number;
  onProgress: (msg: string) => void;
  onDelta: (delta: string) => void;
  onDeviceLost?: () => void;
  signal?: AbortSignal;
}

const WEBGPU_FAULT_RE = /(device\s*(was\s*)?lost|out\s*of\s*memory|oom|allocation\s*failed|shader-f16|gpu\s*context|vk::|webgpu\s*not\s*available)/i;

export function isWebGpuRecoverableFault(err: unknown): boolean {
  const msg = String((err as any)?.message || err || '');
  return WEBGPU_FAULT_RE.test(msg);
}

export function formatWebGpuError(err: unknown, fallbackStage: 'init' | 'exec'): string {
  const isIt = typeof localStorage !== 'undefined' && localStorage.getItem('omnilocal-lang') === 'it';
  const raw = String((err as any)?.message || '').trim();
  if (WEBGPU_FAULT_RE.test(raw)) {
    return isIt
      ? 'Memoria GPU WebGPU esaurita o contesto perso. Motore azzerato: riprova con un modello piu leggero o passa al server PC.'
      : 'WebGPU memory exhausted or GPU device lost. Engine reset: retry with a smaller model or switch to the PC server.';
  }
  if (raw) return raw;
  if (fallbackStage === 'init') {
    return isIt ? 'Errore inizializzazione WebGPU locale.' : 'Local WebGPU initialization error.';
  }
  return isIt ? 'Errore esecuzione WebGPU locale.' : 'Local WebGPU execution error.';
}

export async function executeWebLlmStreamWithEngine(
  opts: WebLlmRunParams,
  getEngine: (onProgress: (msg: string) => void) => Promise<WebLlmEngineLike>,
): Promise<WebLlmStreamOutcome> {
  const { signal } = opts;

  // 1) Controllo prima dell'inizializzazione del motore.
  if (signal?.aborted) {
    return { status: 'aborted', partialText: '', stage: 'before_init' };
  }

  let engine: WebLlmEngineLike;
  try {
    engine = await getEngine(msg => {
      if (!signal?.aborted) opts.onProgress(msg);
    });
  } catch (err: any) {
    if (signal?.aborted) {
      return { status: 'aborted', partialText: '', stage: 'during_init' };
    }
    if (isWebGpuRecoverableFault(err)) {
      try { opts.onDeviceLost?.(); } catch {}
    }
    return {
      status: 'error',
      message: formatWebGpuError(err, 'init'),
      partialText: '',
    };
  }

  // 2) Controllo dopo il caricamento / prima della richiesta di generazione.
  if (signal?.aborted) {
    return { status: 'aborted', partialText: '', stage: 'during_init' };
  }

  opts.onProgress('');

  if (signal?.aborted) {
    return { status: 'aborted', partialText: '', stage: 'before_request' };
  }

  const triggerInterrupt = () => {
    try {
      const maybePromise = engine.interruptGenerate?.();
      if (maybePromise && typeof (maybePromise as Promise<void>).catch === 'function') {
        (maybePromise as Promise<void>).catch(() => {});
      }
    } catch {
      // ignora errori secondari durante l'interruzione
    }
  };

  let full = '';
  let finishReason: string | undefined;

  if (signal) {
    signal.addEventListener('abort', triggerInterrupt, { once: true });
  }

  try {
    const chunks = await engine.chat.completions.create({
      messages: opts.messages,
      temperature: opts.temperature ?? 0.7,
      max_tokens: opts.maxTokens ?? 1024,
      stream: true,
    });

    if (signal?.aborted) {
      triggerInterrupt();
      return { status: 'aborted', partialText: full, stage: 'streaming' };
    }

    for await (const chunk of chunks) {
      if (signal?.aborted) {
        triggerInterrupt();
        return { status: 'aborted', partialText: full, stage: 'streaming' };
      }
      const choice = chunk?.choices?.[0];
      if (choice?.finish_reason) {
        finishReason = choice.finish_reason;
      }
      const delta = choice?.delta?.content || '';
      if (delta) {
        full += delta;
        opts.onDelta(delta);
      }
      if (finishReason === 'abort') {
        return { status: 'aborted', partialText: full, stage: 'streaming' };
      }
    }

    if (signal?.aborted) {
      return { status: 'aborted', partialText: full, stage: 'streaming' };
    }

    return { status: 'completed', text: full, finishReason };
  } catch (err: any) {
    if (signal?.aborted) {
      return { status: 'aborted', partialText: full, stage: 'streaming' };
    }
    if (isWebGpuRecoverableFault(err)) {
      try { opts.onDeviceLost?.(); } catch {}
    }
    return {
      status: 'error',
      message: formatWebGpuError(err, 'exec'),
      partialText: full,
    };
  } finally {
    if (signal) {
      signal.removeEventListener('abort', triggerInterrupt);
    }
  }
}

export type WebLlmUiAction =
  | { action: 'discard_stale_chat'; shouldFallbackToServer: false }
  | { action: 'clear_only'; shouldFallbackToServer: false }
  | { action: 'append_interrupted'; content: string; shouldFallbackToServer: false }
  | { action: 'append_completed'; content: string; shouldFallbackToServer: false }
  | { action: 'append_error'; message: string; shouldFallbackToServer: false }
  | { action: 'fallback_server'; shouldFallbackToServer: true };

export function resolveWebLlmUiAction(params: {
  outcome: WebLlmStreamOutcome;
  isSameConversation: boolean;
  isHybrid: boolean;
  serverOnline: boolean;
}): WebLlmUiAction {
  const { outcome, isSameConversation, isHybrid, serverOnline } = params;

  if (!isSameConversation) {
    return { action: 'discard_stale_chat', shouldFallbackToServer: false };
  }

  // Stop / annullamento gestito SEMPRE prima di qualsiasi fallback ibrido.
  if (outcome.status === 'aborted') {
    const partial = outcome.partialText.trimEnd();
    if (partial) {
      return {
        action: 'append_interrupted',
        content: `${partial}\n\n*(Interrotta)*`,
        shouldFallbackToServer: false,
      };
    }
    return { action: 'clear_only', shouldFallbackToServer: false };
  }

  if (outcome.status === 'completed') {
    return {
      action: 'append_completed',
      content: outcome.text || (typeof localStorage !== 'undefined' && localStorage.getItem('omnilocal-lang') === 'it' ? '⚠️ Nessun token generato on-device.' : '⚠️ No tokens generated on-device.'),
      shouldFallbackToServer: false,
    };
  }

  // Solo un vero errore (non uno stop) puo' attivare il fallback ibrido verso il PC.
  if (isHybrid && serverOnline) {
    return { action: 'fallback_server', shouldFallbackToServer: true };
  }

  return {
    action: 'append_error',
    message: outcome.message,
    shouldFallbackToServer: false,
  };
}
