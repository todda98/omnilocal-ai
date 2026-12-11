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
    <div className="p-3.5 rounded-xl border border-[#E2DDD4] bg-[#F7F5F0] space-y-3">
      <div className="flex items-center justify-between gap-2">
        <div className="space-y-0.5 pr-2">
          <div className="flex items-center gap-2 text-xs font-semibold text-zinc-900 flex-wrap">
            <Terminal className="h-4 w-4 text-emerald-600" />
            <span>Agente Sistema & PC Universale</span>
            {hostCaps && (
              <span className="px-1.5 py-0.5 rounded bg-[#EFECE6] border border-[#E2DDD4] text-[10px] font-mono text-zinc-700">
                {hostCaps.os} • {hostCaps.shell}
              </span>
            )}
          </div>
          <p className="text-[11px] text-zinc-600">
            Compatibile con Windows, macOS e Linux: file, shell, rete, dispositivi ADB e strumenti di sistema.
          </p>
        </div>
        <button
          type="button"
          onClick={() => setSettings({ ...settings, agent_mode: settings.agent_mode !== 'off' ? 'off' : 'on' })}
          className={`w-12 h-6 rounded-full transition-colors relative p-0.5 cursor-pointer shrink-0 ${
            settings.agent_mode !== 'off' ? 'bg-emerald-600' : 'bg-[#D6D0C4]'
          }`}
        >
          <div
            className={`w-5 h-5 rounded-full bg-white shadow-xs transition-transform ${
              settings.agent_mode !== 'off' ? 'translate-x-6' : 'translate-x-0'
            }`}
          />
        </button>
      </div>

      {settings.agent_mode !== 'off' && (
        <div className="grid grid-cols-3 gap-2 pt-1 border-t border-[#E2DDD4]">
          <button
            type="button"
            onClick={() => setSettings({ ...settings, agent_access_level: 'sandbox' })}
            className={`p-2 rounded-lg border text-left transition-all cursor-pointer ${
              (settings.agent_access_level ?? 'sandbox') === 'sandbox'
                ? 'border-sky-600/40 bg-sky-600/10 text-sky-800'
                : 'border-[#E2DDD4] bg-white text-zinc-600 hover:text-zinc-900'
            }`}
          >
            <div className="text-[11px] font-semibold">Sandbox</div>
            <div className="text-[10px] opacity-80">Solo root progetto, con approvazione</div>
          </button>
          <button
            type="button"
            onClick={() => setSettings({ ...settings, agent_access_level: 'standard' })}
            className={`p-2 rounded-lg border text-left transition-all cursor-pointer ${
              settings.agent_access_level === 'standard'
                ? 'border-emerald-600/40 bg-emerald-600/10 text-emerald-800'
                : 'border-[#E2DDD4] bg-white text-zinc-600 hover:text-zinc-900'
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
                ? 'border-amber-600/45 bg-amber-600/10 text-amber-900'
                : 'border-[#E2DDD4] bg-white text-zinc-600 hover:text-zinc-900'
            }`}
          >
            <div className="text-[11px] font-semibold">Accesso Totale</div>
            <div className="text-[10px] opacity-80">Sistema completo (distruzione dischi sempre bloccata)</div>
          </button>
        </div>
      )}

      {hasNativeBridge && (
        <div className="pt-2 border-t border-[#E2DDD4] flex items-center justify-between gap-2">
          <div className="text-[10px] text-zinc-600">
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
