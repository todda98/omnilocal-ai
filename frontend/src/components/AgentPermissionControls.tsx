import React from 'react';
import { Terminal } from 'lucide-react';
import type { GlobalSettings } from '../types';

interface AgentPermissionControlsProps {
  settings: GlobalSettings;
  setSettings: React.Dispatch<React.SetStateAction<GlobalSettings>>;
  hostCaps: {
    os: string;
    arch: string;
    shell: string;
    workspace_root: string;
    worker_blocked: boolean;
  } | null;
  phoneFullAccess: boolean;
  setPhoneFullAccess: (v: boolean) => void;
}

export function AgentPermissionControls({
  settings,
  setSettings,
  hostCaps,
  phoneFullAccess,
  setPhoneFullAccess,
}: AgentPermissionControlsProps) {
  const hasNativeBridge = typeof (window as any)?.OmniLocalDevice?.requestAllAccess === 'function';
  return (
    <div className="p-3.5 rounded-xl border border-zinc-800 bg-zinc-950/50 space-y-3">
      <div className="flex items-center justify-between gap-2">
        <div className="space-y-0.5 pr-2">
          <div className="flex items-center gap-2 text-xs font-semibold text-zinc-200 flex-wrap">
            <Terminal className="h-4 w-4 text-emerald-400" />
            <span>Agente Sistema & PC Universale</span>
            {hostCaps && (
              <span className="px-1.5 py-0.5 rounded bg-zinc-800 text-[10px] font-mono text-zinc-300">
                {hostCaps.os} • {hostCaps.shell}
              </span>
            )}
          </div>
          <p className="text-[11px] text-zinc-400">
            Compatibile con Windows, macOS e Linux: file, shell, rete, dispositivi ADB e strumenti di sistema.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setSettings({ ...settings, agent_mode: settings.agent_mode !== 'off' ? 'off' : 'on' })}
          className={`w-12 h-6 rounded-full transition-colors relative p-0.5 cursor-pointer shrink-0 ${
            settings.agent_mode !== 'off' ? 'bg-emerald-600' : 'bg-zinc-800'
          }`}
        >
          <div
            className={`w-5 h-5 rounded-full bg-white transition-transform ${
              settings.agent_mode !== 'off' ? 'translate-x-6' : 'translate-x-0'
            }`}
          />
        </button>
      </div>

      {settings.agent_mode !== 'off' && (
        <div className="grid grid-cols-2 gap-2 pt-1 border-t border-zinc-800/70">
          <button
            type="button"
            onClick={() => setSettings({ ...settings, agent_access_level: 'standard' })}
            className={`p-2 rounded-lg border text-left transition-all cursor-pointer ${
              settings.agent_access_level !== 'full'
                ? 'border-emerald-500/60 bg-emerald-950/30 text-emerald-200'
                : 'border-zinc-800 bg-zinc-900/50 text-zinc-400 hover:text-zinc-200'
            }`}
          >
            <div className="text-[11px] font-semibold">Standard</div>
            <div className="text-[10px] opacity-80">Tutti i file & shell utente</div>
          </button>
          <button
            type="button"
            onClick={() => setSettings({ ...settings, agent_access_level: 'full' })}
            className={`p-2 rounded-lg border text-left transition-all cursor-pointer ${
              settings.agent_access_level === 'full'
                ? 'border-amber-500/70 bg-amber-950/35 text-amber-200'
                : 'border-zinc-800 bg-zinc-900/50 text-zinc-400 hover:text-zinc-200'
            }`}
          >
            <div className="text-[11px] font-semibold">Accesso Totale</div>
            <div className="text-[10px] opacity-80">Nessun limite OS / Sistema</div>
          </button>
        </div>
      )}

      {hasNativeBridge && (
        <div className="pt-2 border-t border-zinc-800/70 flex items-center justify-between gap-2">
          <div className="text-[10px] text-zinc-400">
            {phoneFullAccess
              ? '✅ Permessi completi telefono attivi (file, audio, rete)'
              : 'Concedi ad OmniLocal i permessi Android su questo telefono'}
          </div>
          <button
            type="button"
            onClick={() => {
              try {
                (window as any).OmniLocalDevice.requestAllAccess();
                setTimeout(() => {
                  setPhoneFullAccess(Boolean((window as any).OmniLocalDevice?.hasFullStorageAccess?.()));
                }, 1200);
              } catch {
                // ignore
              }
            }}
            className="px-2.5 py-1.5 rounded-lg bg-purple-600/80 hover:bg-purple-500 text-white text-[10px] font-semibold shrink-0 cursor-pointer"
          >
            {phoneFullAccess ? 'Verifica Permessi' : 'Concedi Accesso'}
          </button>
        </div>
      )}
    </div>
  );
}
