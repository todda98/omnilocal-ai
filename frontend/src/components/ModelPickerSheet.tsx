import { useEffect } from 'react';
import { createPortal } from 'react-dom';
import { Check, Cpu, Globe, X, Zap } from 'lucide-react';
import type { AppTab, GlobalSettings, ImageModel, ModelItem, ServerStatus } from '../types';

interface Props {
  open: boolean;
  onClose: () => void;
  activeTab: AppTab;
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
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;

  const provider = settings.llm_provider || 'local';
  const localModels = deviceTarget === 'device' ? deviceModels : models;

  const close = () => onClose();

  const content = (
    <div className="fixed inset-0 z-[100]" role="dialog" aria-modal="true" aria-label={activeTab === 'media' ? 'Modello immagine' : 'Modello e provider'}>
      {/* backdrop */}
      <div
        className="absolute inset-0 bg-black/45 backdrop-blur-[2px]"
        onClick={close}
        aria-hidden="true"
      />
      {/* sheet mobile / dialog centrata desktop */}
      <div className="ol-sheet absolute inset-x-0 bottom-0 sm:inset-auto sm:left-1/2 sm:top-1/2 sm:-translate-x-1/2 sm:-translate-y-1/2 sm:w-full sm:max-w-lg max-h-[80dvh] flex flex-col rounded-t-3xl sm:rounded-3xl bg-white border-t sm:border border-[#ECE9E2] shadow-2xl">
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
                In locale (PC / GPU)
              </p>
              <button
                type="button"
                onClick={async () => {
                  await onActivateProvider('local', { unload_gpu: false });
                  close();
                }}
                className={`w-full flex items-center justify-between gap-2 px-3 py-2.5 rounded-xl text-left text-sm cursor-pointer transition-colors ${
                  provider === 'local'
                    ? 'ol-nav-active'
                    : 'text-zinc-800 hover:bg-[#F3F1EA]'
                }`}
              >
                <span className="flex items-center gap-2 truncate">
                  <Cpu className="h-4 w-4 shrink-0" /> GPU locale (llama.cpp GGUF)
                </span>
                {provider === 'local' && <Check className="h-4 w-4 shrink-0" />}
              </button>
              <button
                type="button"
                onClick={async () => {
                  await onActivateProvider('strata', {
                    unload_gpu: true,
                    ...(strataInstances.length > 0 ? { strata_url: '', model_id: strataInstances[0].model_id } : {}),
                  });
                  close();
                }}
                className={`w-full flex items-center justify-between gap-2 px-3 py-2.5 rounded-xl text-left text-sm cursor-pointer transition-colors ${
                  provider === 'strata'
                    ? 'ol-nav-active'
                    : 'text-zinc-800 hover:bg-[#F3F1EA]'
                }`}
              >
                <span className="flex items-center gap-2 truncate">
                  <Zap className="h-4 w-4 shrink-0" />
                  <span className="truncate">
                    Strata{strataInstances.length ? ' ●' : ''} (Locale via API) ·{' '}
                    {strataInstances[0]?.model_id || settings.strata_model || 'qwen4-35b-a3b-balanced'}
                  </span>
                </span>
                {provider === 'strata' && <Check className="h-4 w-4 shrink-0" />}
              </button>

              <p className="px-3 pt-2.5 pb-1 text-[10px] font-semibold uppercase tracking-wider text-zinc-500 border-t border-[#ECE9E2]">
                Tramite API (Cloud / Esterno)
              </p>
              <button
                type="button"
                onClick={() => {
                  const isLocalApi = /^https?:\/\/(127\.0\.0\.1|localhost|\[::1\])/i.test(settings.api_base_url || '');
                  const hasCloudKey =
                    settings.has_api_key === 'true' ||
                    Boolean(settings.api_key && settings.api_key !== '__KEEP__');
                  if (settings.api_model && (hasCloudKey || isLocalApi)) {
                    void onActivateProvider('api', { unload_gpu: true }).then(close);
                  } else {
                    onOpenSettings();
                    close();
                  }
                }}
                className={`w-full flex items-center justify-between gap-2 px-3 py-2.5 rounded-xl text-left text-sm cursor-pointer transition-colors ${
                  provider === 'api'
                    ? 'ol-nav-active'
                    : 'text-zinc-800 hover:bg-[#F3F1EA]'
                }`}
              >
                <span className="flex items-center gap-2 truncate">
                  <Globe className="h-4 w-4 shrink-0" />
                  {settings.api_model
                    ? `${(settings.api_provider_preset || 'API').replace(/^./, c => c.toUpperCase())} · ${settings.api_model}`
                    : 'Configura API esterna (OpenRouter, OpenAI...)'}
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
                    const cleanLabel = m.name.replace(/-00001-of-\d+/i, '');
                    return (
                      <button
                        key={m.id}
                        type="button"
                        disabled={isLoadingModel}
                        onClick={() => {
                          onSelectModel(m.id);
                          close();
                        }}
                        className={`w-full flex items-center justify-between gap-2.5 px-3 py-2.5 rounded-xl text-left text-[13px] transition-colors cursor-pointer disabled:opacity-50 ${
                          active
                            ? 'bg-violet-600/10 text-violet-800 font-semibold'
                            : 'text-zinc-800 hover:bg-[#F3F1EA]'
                        }`}
                      >
                        <div className="min-w-0 flex-1">
                          <div className="break-all leading-snug">{cleanLabel}</div>
                          <div className="text-[10px] text-zinc-500 flex items-center gap-1.5 mt-0.5">
                            {m.vram_mb ? <span>{(m.vram_mb / 1024).toFixed(1)} GB</span> : null}
                            {m.active && <span className="text-emerald-700 font-semibold">• Attivo su GPU</span>}
                          </div>
                        </div>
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

  return typeof document !== 'undefined' ? createPortal(content, document.body) : content;
}