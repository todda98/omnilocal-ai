/**
 * Risoluzione base URL del server OmniLocal AI e wrapper API.
 * Estratti da App.tsx (Fase 1 refactor) — logica identica, zero cambi di comportamento.
 */

import { getApiToken } from './token';

export const DEFAULT_TAILSCALE_URL = 'http://100.122.252.89:8000';
export const DEFAULT_LAN_URL = 'http://192.168.1.13:8000';

export const isCapacitorNative = (): boolean => {
  if (typeof window === 'undefined') return false;
  return Boolean(
    (window as any).Capacitor?.isNativePlatform?.() ||
      (window.location.hostname === 'localhost' && window.location.port === ''),
  );
};

/**
 * Base URL del backend: origine corrente se servito dal server (LAN/Tailscale),
 * altrimenti localStorage salvato, con fallback su Tailscale (APK) o 127.0.0.1:8000 (dev).
 */
export const getServerBaseUrl = (): string => {
  if (typeof window !== 'undefined') {
    const nativeApp = isCapacitorNative();
    if (
      !nativeApp &&
      window.location.protocol.startsWith('http') &&
      window.location.port !== '5173' &&
      window.location.port !== '4173'
    ) {
      return window.location.origin;
    }
    const saved = (localStorage.getItem('omnilocal_server_url') || localStorage.getItem('unsloth_server_url') || '').replace(/\/+$/, '');
    if (saved && (!nativeApp || !/^https?:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/i.test(saved))) {
      return saved;
    }
    if (nativeApp) {
      return DEFAULT_TAILSCALE_URL;
    }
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
    !isCapacitorNative() &&
    window.location.hostname !== 'localhost' &&
    window.location.hostname !== '127.0.0.1' &&
    (window.location.port === '8000' || window.location.port === '')
  ) {
    return path;
  }
  return `${serverUrl.replace(/\/+$/, '')}${path}`;
};

/**
 * Allega il token API come query parameter (`?token=`): serve per le risorse
 * referenziate da tag <img>/<a> che non possono inviare l'header
 * X-OmniLocal-Token (es. /api/media/file/*). Il backend accetta il token via
 * query SOLO per le rotte di file multimediali; altrove viene ignorato.
 */
export const withApiToken = (url: string): string => {
  const token = getApiToken();
  if (!token) return url;
  return `${url}${url.includes('?') ? '&' : '?'}token=${encodeURIComponent(token)}`;
};
