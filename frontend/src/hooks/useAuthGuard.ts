import { useEffect, useState } from 'react';
import type { ApiUrlResolver } from '../lib/api';

/**
 * Rileva il caso "server raggiungibile ma token API mancante/non valido".
 *
 * /api/status è esentato dall'autenticazione, quindi il solo `serverOnline`
 * non basta: con token configurato e client senza token tutte le altre API
 * rispondono 401. Si sonde un endpoint protetto e leggero
 * (/api/voice/status) e si segnala authFailed quando risponde 401.
 * Gli errori di rete (server offline) sono gestiti da OfflineBanner.
 */
export function useAuthGuard(getApi: ApiUrlResolver): boolean {
  const [authFailed, setAuthFailed] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const check = async () => {
      try {
        const res = await fetch(getApi('/api/voice/status'), { cache: 'no-store' });
        if (!cancelled) setAuthFailed(res.status === 401);
      } catch {
        // server irraggiungibile: se ne Occupa OfflineBanner (serverOnline)
      }
    };
    check();
    const id = window.setInterval(check, 10000);
    return () => {
      cancelled = true;
      window.clearInterval(id);
    };
  }, [getApi]);

  return authFailed;
}