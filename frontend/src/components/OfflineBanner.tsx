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
        className="fixed left-3 right-3 z-50 flex flex-col sm:flex-row items-center justify-between gap-2 p-2.5 rounded-2xl bg-white/95 border border-amber-500/40 shadow-lg backdrop-blur-xl text-xs text-amber-900 transition-all"
        style={{ top: 'max(env(safe-area-inset-top, 0px), 12px)' }}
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
              className="px-2.5 py-1 rounded-xl bg-[#EFECE6] hover:bg-[#E5E0D6] text-zinc-700 border border-[#D6D0C4] text-[10px] font-semibold transition-all cursor-pointer flex items-center gap-1"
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
        className="fixed left-3 right-3 z-50 flex flex-col sm:flex-row items-center justify-between gap-2 p-2.5 rounded-2xl bg-white/95 border border-red-500/40 shadow-lg backdrop-blur-xl text-xs text-red-900 transition-all"
        style={{ top: 'max(env(safe-area-inset-top, 0px), 12px)' }}
      >
        <div className="flex items-center gap-2">
          <span className="relative flex h-2.5 w-2.5 shrink-0">
            <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-red-500 opacity-75"></span>
            <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-red-600"></span>
          </span>
          <span className="font-medium text-[11px] sm:text-xs">
            Token API mancante o non valido <span className="text-red-700/70">— il server risponde 401</span>
          </span>
        </div>
        {onOpenSettings && (
          <button
            type="button"
            onClick={onOpenSettings}
            className="px-2.5 py-1 rounded-xl bg-red-600/10 hover:bg-red-600/20 text-red-700 border border-red-600/25 text-[10px] font-semibold transition-all cursor-pointer"
          >
            {t('authFix')}
          </button>
        )}
      </div>
    );
  }

  return null;
}