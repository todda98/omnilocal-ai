/**
 * Risoluzione base URL del server OmniLocal AI e wrapper API.
 * Estratti da App.tsx (Fase 1 refactor) — logica identica, zero cambi di comportamento.
 */

import { getApiToken } from './token';

export const DEFAULT_TAILSCALE_URL = 'http://100.122.252.89:8000';
// Ultimo IP LAN noto del PC (verificato da /api/status): il vecchio .13 era
// stale (DHCP) e rendeva irraggiungibile il fallback LAN senza Tailscale.
export const DEFAULT_LAN_URL = 'http://192.168.1.18:8000';
export const LAST_LAN_URL_KEY = 'omnilocal_last_lan_url';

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
    // 8000 = backend diretto (http/https), 8443 = Tailscale Serve HTTPS,
    // 443/'' = Funnel o proxy HTTPS. Su 8443 senza questo ramo le API
    // finivano in http:// (contenuto misto bloccato: STT/microfono rotti).
    (window.location.port === '8000' || window.location.port === '8443' || window.location.port === '443' || window.location.port === '')
  ) {
    return path;
  }
  return `${serverUrl.replace(/\/+$/, '')}${path}`;
};

/**
 * Cache dei ticket HMAC per i file multimediali (spec Fase 1.4): i tag
 * <img>/<a> non possono inviare header, quindi invece di esporre il token API
 * a lungo termine nella query string si preferiscono ticket brevi firmati
 * HMAC, popolati dalla galleria (/api/media/gallery).
 */
const mediaTickets = new Map<string, { ticket: string; expiresAt: number }>();

export const rememberMediaTicket = (filename: string, ticket: string, expiresAt: number): void => {
  if (filename && ticket) mediaTickets.set(filename, { ticket, expiresAt });
};

/**
 * Allega al miglior accessorio disponibile per le risorse multimediali:
 * ticket HMAC breve se presente in cache, altrimenti token API come query
 * parameter (`?token=`, fallback di compatibilita).
 */
export const withApiToken = (url: string): string => {
  const m = url.match(/\/api\/media\/file\/([^?#]+)/);
  if (m) {
    try {
      const name = decodeURIComponent(m[1]);
      const cached = mediaTickets.get(name);
      if (cached && cached.expiresAt * 1000 > Date.now() + 15_000) {
        return `${url}${url.includes('?') ? '&' : '?'}ticket=${encodeURIComponent(cached.ticket)}`;
      }
    } catch {
      // filename non decodificabile: si usa il fallback token
    }
  }
  const token = getApiToken();
  if (!token) return url;
  return `${url}${url.includes('?') ? '&' : '?'}token=${encodeURIComponent(token)}`;
};
