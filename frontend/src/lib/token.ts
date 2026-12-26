/**
 * Token API per OmniLocal.
 *
 * Il token è una stringa segreta scelta dall'utente (es. generata con
 * [guid]::NewGuid().ToString('N') su PowerShell) e configurata sul server
 * tramite OMNILOCAL_API_TOKEN o il campo "api_token" di config.json.
 *
 * Qui viene salvato in localStorage (solo sul dispositivo) e allegato
 * automaticamente a ogni richiesta /api/ tramite il wrapper fetch globale
 * installato all'avvio dell'app (installApiTokenFetch). così la web UI — e
 * l'APK, che è un wrapper Capacitor della stessa UI — possono autenticarsi
 * verso un server protetto.
 */
const TOKEN_KEY = 'omnilocal_api_token';

export function getApiToken(): string {
  try {
    return localStorage.getItem(TOKEN_KEY) || '';
  } catch {
    return '';
  }
}

/** Allega ?token=... a URL di tag <img>/<iframe>/<a> verso /api/workspace/raw/ o /api/media/file/. */
export function appendApiTokenQuery(url: string): string {
  if (!url) return url;
  const tok = getApiToken();
  if (!tok) return url;
  if (!/\/api\/(workspace\/raw|media\/file)\//i.test(url)) return url;
  if (/[?&]token=/i.test(url)) return url;
  const sep = url.includes('?') ? '&' : '?';
  return `${url}${sep}token=${encodeURIComponent(tok)}`;
}

export const API_TOKEN_CHANGED_EVENT = 'omnilocal-api-token-changed';

export function setApiToken(token: string): void {
  try {
    const trimmed = token.trim();
    const previous = getApiToken();
    if (trimmed) {
      localStorage.setItem(TOKEN_KEY, trimmed);
    } else {
      localStorage.removeItem(TOKEN_KEY);
    }
    // Notifica l'app quando il token viene impostato/cambiato (es. da
    // Impostazioni o pairing QR) cosi' puo' rifare subito le richieste
    // autenticate fallite al primo avvio (es. cronologia chat vuota).
    if (previous !== trimmed && typeof window !== 'undefined') {
      try {
        window.dispatchEvent(new Event(API_TOKEN_CHANGED_EVENT));
      } catch {
        // CustomEvent/Event non disponibile: ignora
      }
    }
  } catch {
    // storage non disponibile (es. modalità privata): il token non viene persistito
  }
}

let installed = false;

/**
 * Installa una sola volta un wrapper di window.fetch che aggiunge
 * l'header X-OmniLocal-Token a tutte le richieste verso percorsi /api/.
 * Senza token configurato le richieste restano identiche (compatibilità
 * con server non protetti, incluso l'accesso locale quotidiano).
 */
export function installApiTokenFetch(): void {
  if (installed || typeof window === 'undefined') return;
  installed = true;
  const originalFetch = window.fetch.bind(window);
  window.fetch = (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    try {
      const token = getApiToken();
      if (!token) return originalFetch(input, init);
      const url =
        typeof input === 'string'
          ? input
          : input instanceof URL
            ? input.toString()
            : (input as Request).url;
      if (!url.includes('/api/')) return originalFetch(input, init);
      const headers = new Headers(
        init?.headers ?? (input instanceof Request ? input.headers : undefined),
      );
      if (!headers.has('X-OmniLocal-Token')) {
        headers.set('X-OmniLocal-Token', token);
      }
      return originalFetch(input, { ...init, headers });
    } catch {
      return originalFetch(input, init);
    }
  };
}