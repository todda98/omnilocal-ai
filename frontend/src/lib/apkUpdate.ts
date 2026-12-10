/**
 * Rilevamento aggiornamenti APK per il client nativo (Capacitor).
 *
 * Il bundle incorpora il timestamp del build (__APP_BUILD_TS__, iniettato da
 * vite.config.ts). Il server espone /api/version con l'mtime dell'APK che
 * serve: se l'APK del server è più nuovo del bundle incorporato oltre una
 * tolleranza (l'APK viene copiato sul server pochi minuti dopo la build del
 * frontend che ci finisce dentro), l'app mostra il banner "aggiorna".
 */
import { getServerBaseUrl, isCapacitorNative } from './server';

export const APP_BUILD_TS: number =
  typeof __APP_BUILD_TS__ !== 'undefined' ? __APP_BUILD_TS__ : 0;

/** L'APK viene pubblicato sul server poco dopo la build del frontend che
 *  incorpora; oltre questa soglia consideriamo l'APK davvero più nuovo.
 *  3 minuti: abbastanza da non mostrare il banner subito dopo aver
 *  installato l'ultima versione, abbastanza presto da avvisare al primo
 *  rilascio successivo (prima era 10 min e le rebuild ravvicinate non
 *  facevano mai comparire il banner). */
const SKEW_MS = 3 * 60 * 1000;

export interface ApkVersionInfo {
  apk_mtime: number;
  apk_size: number;
  server_time: number;
}

export async function fetchApkVersion(): Promise<ApkVersionInfo | null> {
  try {
    const base = getServerBaseUrl().replace(/\/+$/, '');
    const res = await fetch(`${base}/api/version`);
    if (!res.ok) return null;
    return (await res.json()) as ApkVersionInfo;
  } catch {
    return null;
  }
}

export function isApkUpdateAvailable(info: ApkVersionInfo | null): boolean {
  if (!info || !info.apk_mtime || !APP_BUILD_TS) return false;
  return info.apk_mtime * 1000 - APP_BUILD_TS > SKEW_MS;
}

/**
 * Avvia il download dell'APK più recente. Nel WebView Capacitor il
 * DownloadListener nativo (MainActivity) gira la navigazione al browser /
 * installer di sistema, che mostra la schermata di installazione Android.
 */
export function startApkDownload(): void {
  const base = getServerBaseUrl().replace(/\/+$/, '');
  const a = document.createElement('a');
  a.href = `${base}/api/download-apk`;
  a.download = 'omnilocal-ai.apk';
  a.rel = 'noopener';
  document.body.appendChild(a);
  a.click();
  a.remove();
}

export const isNativeApp = (): boolean => isCapacitorNative();