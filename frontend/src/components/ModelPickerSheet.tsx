import { Check, Cpu, Globe, X, Zap } from 'lucide-react';
import type { GlobalSettings, ImageModel, ModelItem, ServerStatus } from '../types';

interface Props {
  open: boolean;
  onClose: () => void;
  activeTab: 'chat' | 'media' | 'projects' | 'agents' | 'settings';
  settings: GlobalSettings;
  strataInstances: NonNullable<ServerStatus['strata_instances']>;
  isLoadingModel: boolean;
  selectedModel: string;
  models: ModelItem[];
  deviceModels: ModelItem[];
  deviceTarget: 'server' | 'device' | 'hybrid';
  selectedImageModel: string;
  imageModels: ImageModel[];
  onSelectModel: (id: string) => void;
  onActivateProvider: (
    prov: 'local' | 'strata' | 'api',
    opts?: { model_id?: string; unload_gpu?: boolean },
  ) => Promise<void>;
  onSelectImageModel: (id: string) => void;
  onOpenSettings: () => void;
}

/**
 * Fase 4: bottom sheet mobile per scegliere modello/provider.
 * Sostituisce il <select> nativo su schermi piccoli con una UI a sfondo
 * scorrevole, piu' usabile col pollice.
 */
export function ModelPickerSheet({
  open,
  onClose,
  activeTab,
  settings,
  strataInstances,
  isLoadingModel,
  selectedModel,
  models,
  deviceModels,
  deviceTarget,
  selectedImageModel,
  imageModels,
  onSelectModel,
  onActivateProvider,
  onSelectImageModel,
  onOpenSettings,
}: Props) {
  if (!open) return null;

  const provider = settings.llm_provider || 'local';
  const localModels = deviceTarget === 'device' ? deviceModels : models;

  const close = () => onClose();

  return (
    <div className="fixed inset-0 z-50 sm:hidden" role="dialog" aria-modal="true">
      {/* backdrop */}
      <div
        className="absolute inset-0 bg-black/40 backdrop-blur-[2px]"
        onClick={close}
        aria-hidden="true"
      />
      {/* sheet */}
      <div className="ol-sheet absolute inset-x-0 bottom-0 max-h-[72vh] flex flex-col rounded-t-2xl bg-[#FFFFFF] border-t border-[#ECE9E2] shadow-2xl">
        <div className="flex items-center justify-between px-4 pt-3 pb-2 border-b border-[#F3F1EA]">
          <div className="flex items-center gap-2">
            <span className="h-1 w-8 rounded-full bg-[#E3E0D6]" aria-hidden="true" />
          </div>
          <span className="text-xs font-semibold text-zinc-700">
            {activeTab === 'media' ? 'Modello immagine' : 'Modello & provider'}
          </span>
          <button
            type="button"
            onClick={close}
            className="p-1.5 rounded-full text-zinc-500 hover:bg-[#F3F1EA] cursor-pointer"
            aria-label="Chiudi"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="overflow-y-auto px-2 py-2 space-y-1" style={{ paddingBottom: 'max(env(safe-area-inset-bottom, 0px), 12px)' }}>
          {activeTab === 'media' ? (
            imageModels.map(m => {
              const active = m.id === selectedImageModel;
              return (
                <button
                  key={m.id}
                  type="button"
                  disabled={isLoadingModel}
                  onClick={() => {
                    onSelectImageModel(m.id);
                    close();
                  }}
                  className={`w-full flex items-center justify-between gap-2 px-3 py-2.5 rounded-xl text-left text-sm transition-colors cursor-pointer disabled:opacity-50 ${
                    active
                      ? 'bg-emerald-600/10 text-emerald-800 font-semibold'
                      : 'text-zinc-800 hover:bg-[#F3F1EA]'
                  }`}
                >
                  <span className="truncate">
                    {m.name} {m.is_cached ? '⚡' : ''}
                  </span>
                  {active && <Check className="h-4 w-4 shrink-0" />}
                </button>
              );
            })
          ) : (
            <>
              <p className="px-3 pt-1 pb-1 text-[10px] font-semibold uppercase tracking-wider text-zinc-500">
                Provider
              </p>
              <button
                type="button"
                onClick={async () => {
                  await onActivateProvider('local', { unload_gpu: false });
                  close();
                }}
                className={`w-full flex items-center justify-between gap-2 px-3 py-2.5 rounded-xl text-left text-sm cursor-pointer transition-colors ${
                  provider === 'local'
                    ? 'bg-violet-600/10 text-violet-800 font-semibold'
                    : 'text-zinc-800 hover:bg-[#F3F1EA]'
                }`}
              >
                <span className="flex items-center gap-2 truncate">
                  <Cpu className="h-4 w-4 shrink-0" /> GPU locale (GGUF)
                </span>
                {provider === 'local' && <Check className="h-4 w-4 shrink-0" />}
              </button>
              <button
                type="button"
                onClick={async () => {
                  await onActivateProvider('strata', { unload_gpu: true });
                  close();
                }}
                className={`w-full flex items-center justify-between gap-2 px-3 py-2.5 rounded-xl text-left text-sm cursor-pointer transition-colors ${
                  provider === 'strata'
                    ? 'bg-emerald-600/10 text-emerald-800 font-semibold'
                    : 'text-zinc-800 hover:bg-[#F3F1EA]'
                }`}
              >
                <span className="flex items-center gap-2 truncate">
                  <Zap className="h-4 w-4 shrink-0" />
                  Strata{strataInstances.length ? ' ●' : ''} ·{' '}
                  {strataInstances[0]?.model_id || settings.strata_model || 'qwen4-35b-a3b-balanced'}
                </span>
                {provider === 'strata' && <Check className="h-4 w-4 shrink-0" />}
              </button>
              <button
                type="button"
                onClick={() => {
                  if (settings.api_model) {
                    void onActivateProvider('api', { unload_gpu: true }).then(close);
                  } else {
                    onOpenSettings();
                    close();
                  }
                }}
                className={`w-full flex items-center justify-between gap-2 px-3 py-2.5 rounded-xl text-left text-sm cursor-pointer transition-colors ${
                  provider === 'api'
                    ? 'bg-blue-600/10 text-blue-800 font-semibold'
                    : 'text-zinc-800 hover:bg-[#F3F1EA]'
                }`}
              >
                <span className="flex items-center gap-2 truncate">
                  <Globe className="h-4 w-4 shrink-0" />
                  {settings.api_model
                    ? `${(settings.api_provider_preset || 'API').replace(/^./, c => c.toUpperCase())} · ${settings.api_model}`
                    : 'Configura API esterna...'}
                </span>
                {provider === 'api' && <Check className="h-4 w-4 shrink-0" />}
              </button>

              {provider === 'local' && (
                <>
                  <p className="px-3 pt-3 pb-1 text-[10px] font-semibold uppercase tracking-wider text-zinc-500">
                    {deviceTarget === 'device' ? 'Modelli dispositivo' : 'Modelli GPU'}
                  </p>
                  {localModels.map(m => {
                    const active = m.id === selectedModel;
                    return (
                      <button
                        key={m.id}
                        type="button"
                        disabled={isLoadingModel}
                        onClick={() => {
                          onSelectModel(m.id);
                          close();
                        }}
                        className={`w-full flex items-center justify-between gap-2 px-3 py-2.5 rounded-xl text-left text-sm transition-colors cursor-pointer disabled:opacity-50 ${
                          active
                            ? 'bg-violet-600/10 text-violet-800 font-semibold'
                            : 'text-zinc-800 hover:bg-[#F3F1EA]'
                        }`}
                      >
                        <span className="truncate">
                          {m.name.split('(')[0].trim()} {m.active ? '●' : ''}
                        </span>
                        {active && <Check className="h-4 w-4 shrink-0" />}
                      </button>
                    );
                  })}
                </>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}