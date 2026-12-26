/**
 * Coordinatore centralizzato "Indietro" per OmniLocal AI:
 * unifica gesture swipe dai bordi, tasto/gesture Android Back (MainActivity)
 * e navigazione dentro iframe di app di default (WorldFin, Expense Tracker, ecc.)
 * e di tutte le app future generate da App Factory.
 */

export type BackHandler = () => boolean;

interface BackEntry {
  id: number;
  priority: number;
  handler: BackHandler;
}

let nextId = 1;
const entries: BackEntry[] = [];

/**
 * Registra un handler Indietro con priorita' (piu' alta = valutato prima).
 * Priorita' suggerite:
 *  - 100: iframe WebApp / App Factory / WorldFin a schermo intero
 *  - 80: modali / dialog / search palette / voice live / model sheet
 *  - 60: drawer laterale (sidebar)
 *  - 20: navigazione tab principale (App.tsx)
 */
export function registerBackHandler(priority: number, handler: BackHandler): () => void {
  const id = nextId++;
  entries.push({ id, priority, handler });
  entries.sort((a, b) => b.priority - a.priority || b.id - a.id);
  return () => {
    const idx = entries.findIndex(e => e.id === id);
    if (idx !== -1) entries.splice(idx, 1);
  };
}

/** Esegue il primo handler che gestisce Indietro. Restituisce true se gestito. */
export function triggerAppBack(): boolean {
  for (const entry of [...entries]) {
    try {
      if (entry.handler()) return true;
    } catch {
      // ignora errori isolati dell'handler
    }
  }
  return false;
}

/**
 * Collega un iframe (WorldFin, Expense Tracker, Allenamento Pro o qualsiasi
 * app futura creata da App Factory) alla gesture Indietro di OmniLocal:
 *  - se lo shim nell'iframe invia `omnilocal-gesture-back`, chiude l'app;
 *  - se arriva un Back da Android o OmniLocal, chiede prima all'iframe se puo'
 *    tornare indietro internamente (`omnilocal-request-back`), altrimenti chiude l'iframe.
 */
export function attachIframeBackBridge(
  getIframe: () => HTMLIFrameElement | null,
  onClose: () => void,
): () => void {
  let pendingTimer: number | null = null;
  let pendingReqId: string | null = null;

  const clearPending = () => {
    if (pendingTimer !== null) {
      window.clearTimeout(pendingTimer);
      pendingTimer = null;
    }
    pendingReqId = null;
  };

  const onMessage = (ev: MessageEvent) => {
    const iframe = getIframe();
    if (!iframe || ev.source !== iframe.contentWindow) return;
    const data = ev.data;
    if (!data || typeof data !== 'object') return;
    if (data.type === 'omnilocal-gesture-back') {
      clearPending();
      onClose();
      return;
    }
    if (data.type === 'omnilocal-back-handled' && pendingReqId && data.reqId === pendingReqId) {
      clearPending();
      if (!data.handled) {
        onClose();
      }
    }
  };

  window.addEventListener('message', onMessage);

  const unregister = registerBackHandler(100, () => {
    const iframe = getIframe();
    const win = iframe?.contentWindow;
    if (!win) {
      onClose();
      return true;
    }
    clearPending();
    const reqId = `bk-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
    pendingReqId = reqId;
    try {
      win.postMessage({ type: 'omnilocal-request-back', reqId }, '*');
    } catch {
      clearPending();
      onClose();
      return true;
    }
    // Se l'iframe non ha lo shim (es. pagina esterna) o non risponde entro 150ms, chiude l'overlay.
    pendingTimer = window.setTimeout(() => {
      if (pendingReqId === reqId) {
        clearPending();
        onClose();
      }
    }, 150);
    return true;
  });

  return () => {
    clearPending();
    window.removeEventListener('message', onMessage);
    unregister();
  };
}
