/**
 * Permesso microfono sull'APK Android: la WebView può aprire getUserMedia
 * solo se Android ha concesso RECORD_AUDIO a livello di sistema. Senza questo
 * controllo il tasto microfono "non fa niente" (getUserMedia fallisce in silenzio).
 * Nel browser (Chrome/desktop) ritorna true: nessun permesso richiesto.
 */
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