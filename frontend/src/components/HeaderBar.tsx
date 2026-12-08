import { ChevronDown, Menu, Settings } from 'lucide-react';
import type { GlobalSettings, ImageModel, ModelItem, ServerStatus } from '../types';
import { GeminiSparkle } from './GeminiSparkle';

interface HeaderBarProps {
  activeTab: 'chat' | 'media' | 'projects' | 'settings';
  setActiveTab: (tab: 'chat' | 'media' | 'projects' | 'settings') => void;
  setSidebarOpen: (open: boolean) => void;
  setSettingsOpen: (open: boolean) => void;
  settings: GlobalSettings;
  status: ServerStatus | null;
  strataInstances: NonNullable<ServerStatus['strata_instances']>;
  selectedImageModel: string;
  setSelectedImageModel: (id: string) => void;
  imageModels: ImageModel[];
  setMediaSteps: (n: number) => void;
  setMediaGuidance: (n: number) => void;
  selectedModel: string;
  setSelectedModel: (id: string) => void;
  models: ModelItem[];
  deviceModels: ModelItem[];
  deviceTarget: 'server' | 'device' | 'hybrid';
  isLoadingModel: boolean;
  modelLoadingMessage: string;
  activeModelInfo: any;
  gpuTelemetry: any;
  onActivateProvider: (prov: 'local' | 'strata' | 'api', opts?: { model_id?: string; unload_gpu?: boolean }) => Promise<void>;
  onLoadModelToGpu: (modelId: string, modelPath?: string) => Promise<void>;
  onUnloadGpuAll: () => Promise<void>;
}

export function HeaderBar({
  activeTab,
  setActiveTab,
  setSidebarOpen,
  setSettingsOpen,
  settings,
  status,
  strataInstances,
  selectedImageModel,
  setSelectedImageModel,
  imageModels,
  setMediaSteps,
  setMediaGuidance,
  selectedModel,
  setSelectedModel,
  models,
  deviceModels,
  deviceTarget,
  isLoadingModel,
  modelLoadingMessage,
  activeModelInfo,
  gpuTelemetry,
  onActivateProvider,
  onLoadModelToGpu,
  onUnloadGpuAll,
}: HeaderBarProps) {
  return (
    <header className="safe-top-padding shrink-0 flex flex-col justify-end px-2.5 sm:px-5 pb-1.5 sm:pb-2 bg-[#131314]/95 backdrop-blur-md z-10 border-b border-white/[0.05]">
      <div className="flex items-center justify-between w-full h-11 gap-1.5 sm:gap-2">
        <div className="flex items-center gap-1.5 sm:gap-2 min-w-0">
          <button
            onClick={() => setSidebarOpen(true)}
            className="p-2 rounded-full text-[#c4c7c5] hover:text-[#e3e3e3] hover:bg-[#282a2c] active:scale-95 transition-all md:hidden shrink-0"
            title="Apri menu"
          >
            <Menu className="h-5 w-5" />
          </button>
          <div className="flex items-center gap-2 min-w-0">
            <GeminiSparkle size="sm" />
            <span
              className={`text-base font-medium text-[#e3e3e3] tracking-tight truncate ${
                activeTab === 'chat' ? 'hidden sm:inline' : ''
              }`}
            >
              {activeTab === 'chat' && 'OmniLocal'}
              {activeTab === 'media' && 'Media Studio'}
              {activeTab === 'projects' && 'Workspace'}
              {activeTab === 'settings' && 'Impostazioni'}
            </span>
          </div>

          {/* MODEL & PROVIDER SWITCHER PILL ACCANTO AL TITOLO */}
          <div className="hidden sm:flex items-center gap-1.5 ml-1">
            {activeTab === 'media' ? (
              <div className="relative">
                <select
                  value={selectedImageModel}
                  onChange={e => {
                    const newId = e.target.value;
                    setSelectedImageModel(newId);
                    const found = imageModels.find(m => m.id === newId);
                    if (found) {
                      setMediaSteps(found.default_steps);
                      setMediaGuidance(found.default_guidance);
                    }
                  }}
                  className="appearance-none bg-[#1e1f20] hover:bg-[#282a2c] border border-white/[0.07] rounded-full px-3 py-1 pr-7 text-xs font-medium text-[#c4c7c5] focus:outline-none transition-colors cursor-pointer max-w-[190px] truncate"
                >
                  {imageModels.map(m => (
                    <option key={m.id} value={m.id}>
                      {m.name} {m.is_cached ? '⚡' : ''}
                    </option>
                  ))}
                </select>
                <ChevronDown className="absolute right-2.5 top-2 h-3.5 w-3.5 pointer-events-none text-[#9aa0a6]" />
              </div>
            ) : (
              <>
                <div className="inline-flex rounded-full bg-[#1e1f20] border border-white/[0.08] p-0.5 text-[11px]">
                  <button
                    type="button"
                    onClick={() => onActivateProvider('local', { unload_gpu: false })}
                    className={`px-2 py-0.5 rounded-full transition-colors cursor-pointer ${
                      (settings.llm_provider || 'local') === 'local'
                        ? 'bg-purple-500/25 text-purple-200 font-semibold'
                        : 'text-[#8e918f] hover:text-white'
                    }`}
                    title="Modelli GGUF locali su GPU (caricati solo su richiesta)"
                  >
                    GPU
                  </button>
                  <button
                    type="button"
                    onClick={() => onActivateProvider('strata', { unload_gpu: true })}
                    className={`px-2 py-0.5 rounded-full transition-colors cursor-pointer ${
                      settings.llm_provider === 'strata'
                        ? 'bg-emerald-500/25 text-emerald-200 font-semibold'
                        : 'text-[#8e918f] hover:text-white'
                    }`}
                    title={strataInstances.length ? `Strata rilevato (${strataInstances[0].model_id})` : 'Usa server API Strata locale'}
                  >
                    Strata{strataInstances.length ? ' ●' : ''}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      if (settings.api_model) {
                        onActivateProvider('api', { unload_gpu: true });
                      } else {
                        setActiveTab('settings');
                      }
                    }}
                    className={`px-2 py-0.5 rounded-full transition-colors cursor-pointer ${
                      settings.llm_provider === 'api'
                        ? 'bg-sky-500/25 text-sky-200 font-semibold'
                        : 'text-[#8e918f] hover:text-white'
                    }`}
                    title="Usa OpenRouter / OpenAI / Groq / API Custom"
                  >
                    API
                  </button>
                </div>

                {(settings.llm_provider || 'local') === 'local' ? (
                  <div className="flex items-center gap-1">
                    <div className="relative">
                      <select
                        value={selectedModel}
                        onChange={e => {
                          const val = e.target.value;
                          setSelectedModel(val);
                          if (deviceTarget === 'server') {
                            onLoadModelToGpu(val);
                          }
                        }}
                        disabled={isLoadingModel}
                        className="appearance-none bg-[#1e1f20] hover:bg-[#282a2c] border border-white/[0.07] rounded-full px-3 py-1 pr-7 text-xs font-medium text-[#c4c7c5] focus:outline-none transition-colors cursor-pointer disabled:opacity-50 max-w-[180px] truncate"
                      >
                        {(deviceTarget === 'device'
                          ? deviceModels
                          : models.length > 0
                            ? models
                            : [
                                {
                                  id: 'LFM2.5-24B-A2B-UD-Q4_K_XL.gguf',
                                  name: 'LFM2.5 24B',
                                  active: false,
                                  vram_mb: 17000,
                                  context_tokens: 51200,
                                  type: 'GPU',
                                },
                              ]
                        ).map(m => (
                          <option key={m.id} value={m.id}>
                            {m.name.split('(')[0].trim()} {m.active ? '●' : ''}
                          </option>
                        ))}
                      </select>
                      <ChevronDown className="absolute right-2.5 top-2 h-3.5 w-3.5 pointer-events-none text-[#9aa0a6]" />
                    </div>
                    {status?.engine_online && (
                      <button
                        type="button"
                        onClick={onUnloadGpuAll}
                        className="px-2 py-1 rounded-full bg-[#1e1f20] hover:bg-red-950/60 border border-white/[0.08] text-[10px] text-red-300 cursor-pointer"
                        title="Scarica subito tutti i modelli dalla VRAM della GPU"
                      >
                        Scarica GPU
                      </button>
                    )}
                  </div>
                ) : (
                  <button
                    type="button"
                    onClick={() => setActiveTab('settings')}
                    className="px-2.5 py-1 rounded-full bg-[#1e1f20] hover:bg-[#282a2c] border border-white/[0.08] text-xs font-medium text-[#c4c7c5] cursor-pointer max-w-[200px] truncate"
                    title="Configura provider e modello nelle Impostazioni"
                  >
                    {status?.active_model ||
                      (settings.llm_provider === 'strata' ? 'Strata · Qwen4' : settings.api_model || 'Configura API')}
                  </button>
                )}
              </>
            )}
          </div>
        </div>

        {/* CONTROLLI DESTRA HEADER */}
        <div className="flex items-center gap-1 sm:gap-1.5 min-w-0 shrink-0">
          {/* Mobile model & provider picker compact */}
          <div className="relative sm:hidden min-w-0">
            {activeTab === 'media' ? (
              <select
                value={selectedImageModel}
                onChange={e => setSelectedImageModel(e.target.value)}
                disabled={isLoadingModel}
                className="appearance-none bg-[#1e1f20] border border-white/[0.08] rounded-full px-2.5 py-1 pr-6 text-[11px] font-medium text-[#e3e3e3] focus:outline-none max-w-[44vw] truncate"
              >
                {imageModels.map(m => (
                  <option key={m.id} value={m.id}>
                    {m.name.split('(')[0].trim()}
                  </option>
                ))}
              </select>
            ) : (
              <select
                value={
                  settings.llm_provider === 'strata'
                    ? '__provider__:strata'
                    : settings.llm_provider === 'api'
                      ? '__provider__:api'
                      : selectedModel
                }
                onChange={async e => {
                  const val = e.target.value;
                  if (val === '__provider__:strata') {
                    await onActivateProvider('strata', { unload_gpu: true });
                  } else if (val === '__provider__:api') {
                    if (settings.api_model) {
                      await onActivateProvider('api', { unload_gpu: true });
                    } else {
                      setActiveTab('settings');
                    }
                  } else {
                    if ((settings.llm_provider || 'local') !== 'local') {
                      await onActivateProvider('local', { unload_gpu: false });
                    }
                    setSelectedModel(val);
                    if (deviceTarget === 'server') onLoadModelToGpu(val);
                  }
                }}
                disabled={isLoadingModel}
                className={`appearance-none border rounded-full px-2.5 py-1 pr-6 text-[11px] font-medium focus:outline-none max-w-[42vw] truncate ${
                  settings.llm_provider === 'strata'
                    ? 'bg-emerald-500/15 border-emerald-500/35 text-emerald-200'
                    : settings.llm_provider === 'api'
                      ? 'bg-sky-500/15 border-sky-500/35 text-sky-200'
                      : 'bg-[#1e1f20] border-white/[0.08] text-[#e3e3e3]'
                }`}
              >
                <optgroup label="Provider / API">
                  <option value="__provider__:strata">
                    Strata{strataInstances.length ? ' ●' : ''} ·{' '}
                    {strataInstances[0]?.model_id || settings.strata_model || 'qwen4-35b-a3b-balanced'}
                  </option>
                  <option value="__provider__:api">
                    {settings.api_model
                      ? `${(settings.api_provider_preset || 'API').replace(/^./, c => c.toUpperCase())} · ${settings.api_model}`
                      : 'Configura API esterna...'}
                  </option>
                </optgroup>
                <optgroup label="GPU / Dispositivo Locale">
                  {(deviceTarget === 'device' ? deviceModels : models).map(m => (
                    <option key={m.id} value={m.id}>
                      {m.name.split('(')[0].trim()} {m.active ? '●' : ''}
                    </option>
                  ))}
                </optgroup>
              </select>
            )}
            <ChevronDown className="absolute right-2 top-2 h-3 w-3 pointer-events-none text-[#9aa0a6]" />
          </div>

          {/* PILL STATO CONTESTO & HARDWARE */}
          <button
            type="button"
            onClick={() => setSettingsOpen(true)}
            className="flex items-center gap-1 sm:gap-1.5 px-2 sm:px-2.5 py-1 rounded-full bg-[#1e1f20] hover:bg-[#282a2c] border border-white/[0.07] text-[10px] sm:text-[11px] text-[#c4c7c5] transition-colors cursor-pointer shrink-0"
            title="Configura finestra di contesto, temperatura e modello"
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                isLoadingModel
                  ? 'bg-amber-400 animate-ping'
                  : activeModelInfo?.status === 'ready' || deviceTarget === 'device'
                    ? 'bg-emerald-400'
                    : 'bg-zinc-500'
              }`}
            />
            <span className="font-mono">
              {status?.context_size ? `${Math.round(status.context_size / 1024)}K` : `${Math.round((settings.context_window || 51200) / 1024)}K`}
            </span>
            {isLoadingModel ? (
              <span className="hidden sm:inline text-amber-300 font-mono truncate max-w-[120px]">
                • {modelLoadingMessage || 'Caricamento...'}
              </span>
            ) : gpuTelemetry?.vram_used_mb && deviceTarget !== 'device' ? (
              <span className="hidden sm:inline text-[#8e918f] font-mono">
                • {(gpuTelemetry.vram_used_mb / 1024).toFixed(1)}G
              </span>
            ) : null}
          </button>

          <button
            type="button"
            onClick={() => setActiveTab(activeTab === 'settings' ? 'chat' : 'settings')}
            className={`p-2 rounded-full transition-colors cursor-pointer ${
              activeTab === 'settings'
                ? 'bg-[#004a77]/65 text-[#c2e7ff]'
                : 'text-[#c4c7c5] hover:text-[#e3e3e3] hover:bg-[#282a2c]'
            }`}
            title="Impostazioni"
          >
            <Settings className="h-4 w-4" />
          </button>
        </div>
      </div>
    </header>
  );
}
