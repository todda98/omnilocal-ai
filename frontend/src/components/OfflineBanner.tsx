import { Globe, RefreshCw, Server } from 'lucide-react';
import type { ServerStatus } from '../types';

interface OfflineBannerProps {
  serverOnline: boolean;
  serverUrl: string;
  status: ServerStatus | null;
  onAutoDetect: (manualTarget?: string) => void;
}

export function OfflineBanner({ serverOnline, serverUrl, status, onAutoDetect }: OfflineBannerProps) {
  if (serverOnline) return null;

  return (
    <div
      className="fixed left-3 right-3 z-50 flex flex-col sm:flex-row items-center justify-between gap-2 p-2.5 rounded-2xl bg-zinc-900/95 border border-amber-500/40 shadow-2xl backdrop-blur-2xl text-xs text-amber-200 transition-all"
      style={{ top: 'max(env(safe-area-inset-top, 0px), 38px)' }}
    >
      <div className="flex items-center gap-2">
        <span className="relative flex h-2.5 w-2.5 shrink-0">
          <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-amber-400 opacity-75"></span>
          <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-amber-500"></span>
        </span>
        <span className="font-medium text-[11px] sm:text-xs">
          Server non connesso <span className="text-zinc-400">({serverUrl.replace('http://', '')})</span>
        </span>
      </div>

      <div className="flex items-center gap-1.5 flex-wrap justify-end">
        {status?.tailscale_ip && (
          <button
            type="button"
            onClick={() => onAutoDetect(`http://${status.tailscale_ip}:8000`)}
            className="px-2.5 py-1 rounded-xl bg-purple-600/30 hover:bg-purple-600/50 text-purple-200 border border-purple-500/40 text-[10px] font-semibold transition-all cursor-pointer flex items-center gap-1"
          >
            <Globe className="h-3 w-3 text-purple-300" />
            <span>Tailscale ({status.tailscale_ip})</span>
          </button>
        )}
        {status?.lan_ip && (
          <button
            type="button"
            onClick={() => onAutoDetect(`http://${status.lan_ip}:8000`)}
            className="px-2.5 py-1 rounded-xl bg-zinc-800 hover:bg-zinc-700 text-zinc-300 border border-zinc-700 text-[10px] font-semibold transition-all cursor-pointer flex items-center gap-1"
          >
            <Server className="h-3 w-3 text-zinc-400" />
            <span>LAN ({status.lan_ip})</span>
          </button>
        )}
        <button
          type="button"
          onClick={() => onAutoDetect()}
          className="p-1 rounded-xl bg-amber-500/20 hover:bg-amber-500/30 text-amber-100 text-[10px] font-semibold transition-all cursor-pointer"
          title="Riprova auto-detect"
        >
          <RefreshCw className="h-3 w-3" />
        </button>
      </div>
    </div>
  );
}
