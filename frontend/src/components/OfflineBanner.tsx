import { Globe, RefreshCw, Server } from 'lucide-react';
import { getRememberedServerUrls } from '../lib/server';
import { useI18n } from '../lib/i18n';
import type { ServerStatus } from '../types';

interface OfflineBannerProps {
  serverOnline: boolean;
  serverUrl: string;
  status: ServerStatus | null;
  onAutoDetect: (manualTarget?: string) => void;
  authFailed?: boolean;
  onOpenSettings?: () => void;
}

export function OfflineBanner({ serverOnline, serverUrl, status, onAutoDetect, authFailed, onOpenSettings }: OfflineBannerProps) {
  const { t } = useI18n();
  if (!serverOnline) {
    // Indirizzi scoperti in precedenza (mai IP personali hardcodati: vale per
    // qualunque utente/installazione). I pulsanti compaiono solo se noti;
    // la scansione rete parte comunque dal pulsante di retry.
    const remembered = getRememberedServerUrls();
    const tsUrl = status?.tailscale_ip ? `http://${status.tailscale_ip}:8000` : remembered.tailscale;
    const tsLabel = tsUrl.replace(/^https?:\/\//, '').replace(/:8000$/, '');
    const lanUrl = status?.lan_ip ? `http://${status.lan_ip}:8000` : remembered.lan;
    const lanLabel = lanUrl.replace(/^https?:\/\//, '').replace(/:8000$/, '');

    return (
      <div
        role="status"
        className="mx-3 mt-2 shrink-0 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2 px-3.5 py-2 rounded-2xl bg-amber-50 dark:bg-amber-950/70 border border-amber-300 dark:border-amber-500/40 shadow-2xs text-xs text-amber-950 dark:text-amber-100 transition-all"
      >
        <div className="flex items-center gap-2">
          <span className="relative flex h-2.5 w-2.5 shrink-0">
            <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-amber-500 opacity-75"></span>
            <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-amber-600"></span>
          </span>
          <span className="font-medium text-[11px] sm:text-xs">
            {t('serverOffline')} <span className="text-zinc-500">({serverUrl.replace('http://', '')})</span>
          </span>
        </div>

        <div className="flex items-center gap-1.5 flex-wrap justify-end">
          {tsUrl && (
            <button
              type="button"
              onClick={() => onAutoDetect(tsUrl)}
              className="px-2.5 py-1 rounded-xl bg-blue-600/10 hover:bg-blue-600/20 text-blue-700 border border-blue-600/25 text-[10px] font-semibold transition-all cursor-pointer flex items-center gap-1"
            >
              <Globe className="h-3 w-3 text-blue-600" />
              <span>Tailscale ({tsLabel})</span>
            </button>
          )}
          {lanUrl && (
            <button
              type="button"
              onClick={() => onAutoDetect(lanUrl)}
              className="px-2.5 py-1 rounded-xl bg-[#F3F1EA] hover:bg-[#ECE9E2] text-zinc-700 border border-[#E3E0D6] text-[10px] font-semibold transition-all cursor-pointer flex items-center gap-1"
            >
              <Server className="h-3 w-3 text-zinc-600" />
              <span>LAN ({lanLabel})</span>
            </button>
          )}
          <button
            type="button"
            onClick={() => onAutoDetect()}
            className="p-1 rounded-xl bg-amber-500/15 hover:bg-amber-500/25 text-amber-800 text-[10px] font-semibold transition-all cursor-pointer"
            title={t('retryDetect')}
          >
            <RefreshCw className="h-3 w-3" />
          </button>
        </div>
      </div>
    );
  }

  if (authFailed) {
    return (
      <div
        role="alert"
        className="mx-3 mt-2 shrink-0 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-2 px-3.5 py-2 rounded-2xl bg-red-50 dark:bg-red-950/70 border border-red-300 dark:border-red-500/40 shadow-2xs text-xs text-red-950 dark:text-red-100 transition-all"
      >
        <div className="flex items-center gap-2">
          <span className="relative flex h-2.5 w-2.5 shrink-0" aria-hidden="true">
            <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-red-500 opacity-75"></span>
            <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-red-600"></span>
          </span>
          <span className="font-medium text-[11px] sm:text-xs">
            Token API mancante o non valido <span className="opacity-80">— il server risponde 401</span>
          </span>
        </div>
        {onOpenSettings && (
          <button
            type="button"
            onClick={onOpenSettings}
            className="px-2.5 py-1 rounded-xl bg-red-700 hover:bg-red-800 text-white text-[11px] font-semibold transition-all cursor-pointer shrink-0"
          >
            {t('authFix')}
          </button>
        )}
      </div>
    );
  }

  return null;
}