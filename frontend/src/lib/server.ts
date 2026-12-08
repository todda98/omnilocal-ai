/**
 * Risoluzione base URL del server OmniLocal AI e wrapper API.
 * Estratti da App.tsx (Fase 1 refactor) — logica identica, zero cambi di comportamento.
 */

/**
 * Base URL del backend: origine corrente se servito dal server (LAN/Tailscale),
 * altrimenti localStorage salvato, con fallback su 127.0.0.1:8000 (dev).
 */
export const getServerBaseUrl = (): string => {
  if (typeof window !== 'undefined') {
    if (
      window.location.protocol.startsWith('http') &&
      window.location.port !== '5173' &&
      window.location.port !== '4173'
    ) {
      return window.location.origin;
    }
    const saved = localStorage.getItem('omnilocal_server_url') || localStorage.getItem('unsloth_server_url');
    if (saved) return saved.replace(/\/+$/, '');
  }
  return 'http://127.0.0.1:8000';
};

/**
 * Costruisce l'URL completo di un endpoint API rispetto alla base configurata.
 * Nota: `serverUrl` e' lo stato reattivo dell'app (potrebbe differire da
 * getServerBaseUrl() se l'utente ha modify il server dalle impostazioni).
 */
export const makeGetApi = (serverUrl: string) => (path: string): string => {
  if (
    typeof window !== 'undefined' &&
    window.location.hostname !== 'localhost' &&
    window.location.hostname !== '127.0.0.1' &&
    (window.location.port === '8000' || window.location.port === '')
  ) {
    return path;
  }
  return `${serverUrl.replace(/\/+$/, '')}${path}`;
};
