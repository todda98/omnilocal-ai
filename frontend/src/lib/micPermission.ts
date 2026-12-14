/**
 * Permesso microfono sull'APK Android: la WebView può aprire getUserMedia
 * solo se Android ha concesso RECORD_AUDIO a livello di sistema. Senza questo
 * controllo il tasto microfono "non fa niente" (getUserMedia fallisce in silenzio).
 * Nel browser (Chrome/desktop) ritorna true: nessun permesso richiesto.
 */
/**
 * Se la pagina non e' in un contesto sicuro (http:// su IP LAN/Tailscale),
 * il browser blocca getUserMedia a prescindere dai permessi Android.
 * Ritorna il motivo con l'URL HTTPS giusto (da /api/voice/status), o null se ok.
 */
export async function micBlockReason(): Promise<string | null> {
  if (typeof window === 'undefined' || window.isSecureContext) return null;
  let httpsUrl = '';
  try {
    const res = await fetch('/api/voice/status');
    if (res.ok) {
      const st = await res.json();
      httpsUrl = String(st?.tailscale_https_url || '').trim();
    }
  } catch { /* rete: messaggio generico sotto */ }
  return (
    'Microfono bloccato: il browser richiede una connessione sicura (HTTPS) per il microfono. ' +
    (httpsUrl
      ? `Apri OmniLocal da ${httpsUrl} (stesso server, via Tailscale) invece che dall'indirizzo http:// attuale, poi riprova a dettare.`
      : 'Apri OmniLocal dall\'URL https:// (Tailscale, porta 8443) invece che dall\'IP http:// attuale, poi riprova.')
  );
}

export async function ensureMicPermission(): Promise<boolean> {
  const bridge = (window as any)?.OmniLocalDevice;
  if (!bridge || typeof bridge.hasMicPermission !== 'function') return true;
  try {
    if (bridge.hasMicPermission()) return true;
    if (typeof bridge.requestMicPermission === 'function') {
      bridge.requestMicPermission();
    }
    // Aspetta la risposta dell'utente al dialog di Android (fino a ~8s).
    for (let i = 0; i < 16; i++) {
      await new Promise(r => setTimeout(r, 500));
      if (bridge.hasMicPermission()) return true;
    }
    return false;
  } catch {
    return false;
  }
}