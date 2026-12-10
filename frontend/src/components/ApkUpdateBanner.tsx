import { useCallback, useEffect, useState } from 'react';
import { Download, X } from 'lucide-react';
import {
  fetchApkVersion,
  isApkUpdateAvailable,
  isNativeApp,
  startApkDownload,
  type ApkVersionInfo,
} from '../lib/apkUpdate';

const DISMISS_KEY = 'omnilocal_apk_dismissed_mtime';

/**
 * Banner (solo client nativo) che rileva in automatico un APK più nuovo sul
 * server e permette di aggiornare con un tap, senza dover riscaricare
 * manualmente l'APK da una pagina web.
 */
export function ApkUpdateBanner() {
  const [info, setInfo] = useState<ApkVersionInfo | null>(null);
  const [dismissedMtime, setDismissedMtime] = useState<number>(() => {
    try {
      return Number(localStorage.getItem(DISMISS_KEY) || '0');
    } catch {
      return 0;
    }
  });

  const check = useCallback(() => {
    if (!isNativeApp()) return;
    fetchApkVersion().then(setInfo);
  }, []);

  useEffect(() => {
    check();
    const interval = setInterval(check, 30 * 60 * 1000);
    // Ricontrolla appena l'app torna in primo piano (apri/riapri l'app).
    const onVisible = () => {
      if (document.visibilityState === 'visible') check();
    };
    document.addEventListener('visibilitychange', onVisible);
    return () => {
      clearInterval(interval);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, [check]);

  if (!isNativeApp() || !isApkUpdateAvailable(info)) return null;
  if (info && info.apk_mtime <= dismissedMtime) return null;

  return (
    <div
      className="fixed left-3 right-3 z-50 flex items-center justify-between gap-2 p-2.5 rounded-2xl bg-white/95 border border-blue-500/40 shadow-lg backdrop-blur-xl text-xs text-blue-900 transition-all"
      style={{ top: 'max(env(safe-area-inset-top, 0px), 12px)' }}
    >
      <div className="flex items-center gap-2 min-w-0">
        <span className="relative flex h-2.5 w-2.5 shrink-0">
          <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-blue-500 opacity-75"></span>
          <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-blue-600"></span>
        </span>
        <span className="font-medium text-[11px] sm:text-xs truncate">
          Nuova versione dell'app disponibile sul server
        </span>
      </div>

      <div className="flex items-center gap-1.5 shrink-0">
        <button
          type="button"
          onClick={startApkDownload}
          className="px-2.5 py-1 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-[10px] font-semibold transition-all cursor-pointer flex items-center gap-1"
        >
          <Download className="h-3 w-3" />
          <span>Aggiorna ora</span>
        </button>
        <button
          type="button"
          onClick={() => {
            if (info) {
              setDismissedMtime(info.apk_mtime);
              try {
                localStorage.setItem(DISMISS_KEY, String(info.apk_mtime));
              } catch {
                // storage non disponibile: il banner resta finché l'APK cambia
              }
            }
          }}
          className="p-1 rounded-xl bg-blue-600/10 hover:bg-blue-600/20 text-blue-800 text-[10px] font-semibold transition-all cursor-pointer"
          title="Non avvisare di questa versione"
        >
          <X className="h-3 w-3" />
        </button>
      </div>
    </div>
  );
}