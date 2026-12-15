/**
 * Risoluzione base URL del server OmniLocal AI e wrapper API.
 * Estratti da App.tsx (Fase 1 refactor) — logica identica, zero cambi di comportamento.
 */

import { getApiToken } from './token';

// NOTA: nessun IP personale hardcodato — OmniLocal deve funzionare per
// chiunque lo installi. Gli indirizzi del server vengono scoperti (stato
// salvato, /api/status, scansione rete locale) e ricordati in localStorage.
export const LAST_LAN_URL_KEY = 'omnilocal_last_lan_url';
export const LAST_SERVER_URLS_KEY = 'omnilocal_last_server_urls';

export interface RememberedServerUrls {
  lan: string;
  tailscale: string;
}

/** Indirizzi server scoperti in sessioni precedenti (da salvare/provare per primi). */
export const getRememberedServerUrls = (): RememberedServerUrls => {
  const out: RememberedServerUrls = { lan: '', tailscale: '' };
  try {
    const raw = localStorage.getItem(LAST_SERVER_URLS_KEY) || '';
    if (raw) {
      const parsed = JSON.parse(raw);
      if (parsed && typeof parsed === 'object') {
        if (typeof parsed.lan === 'string') out.lan = parsed.lan;
        if (typeof parsed.tailscale === 'string') out.tailscale = parsed.tailscale;
      }
    }
    if (!out.lan) out.lan = localStorage.getItem(LAST_LAN_URL_KEY) || '';
  } catch {}
  return out;
};

/** Ricorda LAN/Tailscale del server da ogni /api/status riuscito: la prossima
 *  volta (anche a freddo, anche con Tailscale spento) sono i primi candidati. */
export const rememberServerAddresses = (data: any): void => {
  if (!data || typeof window === 'undefined') return;
  const cur = getRememberedServerUrls();
  let changed = false;
  if (data.lan_ip) {
    const url = `http://${data.lan_ip}:8000`;
    if (cur.lan !== url) { cur.lan = url; changed = true; }
  }
  if (data.tailscale_ip) {
    const url = `http://${data.tailscale_ip}:8000`;
    if (cur.tailscale !== url) { cur.tailscale = url; changed = true; }
  }
  if (!changed) return;
  try {
    localStorage.setItem(LAST_SERVER_URLS_KEY, JSON.stringify(cur));
    if (cur.lan) localStorage.setItem(LAST_LAN_URL_KEY, cur.lan);
  } catch {}
};

/**
 * Scansione di ultima istanza della rete locale (solo app nativa, quando ogni
 * indirizzo noto ha fallito): prova /api/status sugli host delle sottoreti
 * private piu' comuni, a batch, con timeout breve ed uscita anticipata.
 * Nessun IP personale e' codificato: funziona su qualunque WiFi domestico.
 */
export const scanLocalNetworkForServer = async (
  preferredLanUrl: string = '',
): Promise<{ url: string; data: any } | null> => {
  const prefixes: string[] = [];
  const addPrefix = (p: string) => { if (p && !prefixes.includes(p)) prefixes.push(p); };
  const m = (preferredLanUrl || '').match(/https?:\/\/(\d{1,3}\.\d{1,3}\.\d{1,3})\.\d{1,3}/);
  if (m) addPrefix(m[1]);
  ['192.168.1', '192.168.0', '192.168.2', '10.0.0'].forEach(addPrefix);

  const probe = async (url: string): Promise<{ url: string; data: any }> => {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 650);
    try {
      const res = await fetch(`${url}/api/status`, { signal: controller.signal });
      clearTimeout(timer);
      if (!res.ok) throw new Error('bad status');
      const data = await res.json();
      if (data && (data.engine_online !== undefined || data.status)) return { url, data };
      throw new Error('not omnilocal');
    } catch (e) {
      clearTimeout(timer);
      throw e;
    }
  };

  const BATCH = 32;
  for (const prefix of prefixes) {
    const hosts: string[] = [];
    for (let i = 1; i <= 254; i++) hosts.push(`http://${prefix}.${i}:8000`);
    for (let s = 0; s < hosts.length; s += BATCH) {
      try {
        return await Promise.any(hosts.slice(s, s + BATCH).map(probe));
      } catch {
        // batch intero irraggiungibile: continua col successivo
      }
    }
  }
  return null;
};

export const isCapacitorNative = (): boolean => {
  if (typeof window === 'undefined') return false;
  return Boolean(
    (window as any).Capacitor?.isNativePlatform?.() ||
      (window.location.hostname === 'localhost' && window.location.port === ''),
  );
};

/**
 * Base URL del backend: origine corrente se servito dal server (LAN/Tailscale),
 * altrimenti localStorage salvato / ultimo indirizzo scoperto (APK), o
 * 127.0.0.1:8000 in dev. Nessun indirizzo personale hardcodato (open per tutti).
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
      // Nessun IP personale di default: riusa l'ultimo indirizzo funzionante
      // scoperto (Tailscale poi LAN). Se non c'e' nulla, stringa vuota:
      // sara' autoDetectServer (con scansione di rete) a trovare il server.
      const remembered = getRememberedServerUrls();
      return remembered.tailscale || remembered.lan || '';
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
