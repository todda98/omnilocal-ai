import { useState } from 'react';
import { Bot, ChevronDown, Menu, Moon, Settings, Sun } from 'lucide-react';
import type { AppTab, GlobalSettings, ImageModel, ModelItem, ServerStatus } from '../types';
import { useI18n } from '../lib/i18n';
import { getTheme, toggleTheme } from '../lib/theme';
import { OmniLogo } from './OmniLogo';
import { ModelPickerSheet } from './ModelPickerSheet';

interface HeaderBarProps {
  activeTab: AppTab;
  setActiveTab: (tab: AppTab) => void;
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
  getApi: (path: string) => string;
  onOpenConversation?: (id: string) => void | Promise<void>;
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
  getApi,
  onOpenConversation,
}: HeaderBarProps) {
  const { t } = useI18n();
  const [dark, setDark] = useState(() => getTheme() === 'dark');
  const [modelSheetOpen, setModelSheetOpen] = useState(false);
  const [widgetState, setWidgetState] = useState<'idle' | 'busy' | 'ok' | 'chat' | 'err'>('idle');

  const handleLaunchWidget = async () => {
    if (widgetState === 'busy') return;
    setWidgetState('busy');
    try {
      const res = await fetch(getApi('/api/agent/widget/launch'), { method: 'POST' });
      if (!res.ok) {
        setWidgetState('err');
      } else {
        const data = await res.json();
        if (data?.visible === false && data?.conv_id && onOpenConversation) {
          // Il widget desktop non e' visibile in questa sessione: apro la chat
          // dedicata all'Agente PC, cosi' cliccare il pulsante fa sempre qualcosa.
          await onOpenConversation(String(data.conv_id));
          setWidgetState('chat');
        } else {
          setWidgetState('ok');
        }
      }
    } catch {
      setWidgetState('err');
    }
    window.setTimeout(() => setWidgetState('idle'), 3500);
  };

  // Etichetta compatta del pill modello mobile
  const activeBaseLabel =
    activeTab === 'media'
      ? (imageModels.find(m => m.id === selectedImageModel)?.name.split('(')[0].trim() || 'Immagine')
      : settings.llm_provider === 'strata'
        ? 'Strata'
        : settings.llm_provider === 'api'
          ? ((settings.api_provider_preset || 'API').replace(/^./, c => c.toUpperCase()))
          : ((deviceTarget === 'device' ? deviceModels : models).find(m => m.id === selectedModel)
              ?.name.split('(')[0].trim() ||
            (status?.active_model ? status.active_model.split(/[/\\]/).pop()?.replace(/\.gguf$/i, '') : '') ||
            'Modello');
  const mobileModelLabel = activeBaseLabel.replace(/-00001-of-\d+$/i, '');

  return (
    <>
    <header className="safe-top-padding shrink-0 flex flex-col justify-end px-2.5 sm:px-5 pb-1.5 sm:pb-2 bg-white/95 backdrop-blur-md z-10 border-b border-[#ECE9E2]">
      <div className="flex items-center justify-between w-full h-11 gap-1.5 sm:gap-2">
        <div className="flex items-center gap-1.5 sm:gap-2 min-w-0">
          <button
            onClick={() => setSidebarOpen(true)}
            className="p-2 rounded-full text-zinc-600 hover:text-zinc-900 hover:bg-[#F3F1EA] active:scale-95 transition-all md:hidden shrink-0"
            title={t('openMenu')}
          >
            <Menu className="h-5 w-5" />
          </button>
          <div className="flex items-center gap-2 min-w-0">
            <OmniLogo size={22} />
            <span
              className={`text-base font-semibold text-[#18181B] tracking-tight truncate ${
                activeTab === 'chat' ? 'hidden sm:inline' : ''
              }`}
            >
              {activeTab === 'chat' && 'OmniLocal'}
              {activeTab === 'hub' && <><span className="sm:hidden">Hub</span><span className="hidden sm:inline">Hub dei modelli</span></>}
              {activeTab === 'media' && 'Media Studio'}
              {activeTab === 'projects' && 'Workspace'}
              {activeTab === 'agents' && t('navAgents')}
              {activeTab === 'settings' && t('navSettings')}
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
                  className="appearance-none bg-[#F3F1EA] hover:bg-[#ECE9E2] border border-[#E3E0D6] rounded-full px-3 py-1 pr-7 text-xs font-medium text-zinc-800 focus:outline-none transition-colors cursor-pointer max-w-[190px] truncate"
                >
                  {imageModels.map(m => (
                    <option key={m.id} value={m.id}>
                      {m.name} {m.is_cached ? '⚡' : ''}
                    </option>
                  ))}
                </select>
                <ChevronDown className="absolute right-2.5 top-2 h-3.5 w-3.5 pointer-events-none text-zinc-500" />
              </div>
            ) : (
              <>
                <div className="inline-flex rounded-full bg-[#F3F1EA] border border-[#ECE9E2] p-0.5 text-[11px]">
                  <button
                    type="button"
                    onClick={() => onActivateProvider('local', { unload_gpu: false })}
                    className={`px-2 py-0.5 rounded-full transition-colors cursor-pointer ${
                      (settings.llm_provider || 'local') === 'local'
                        ? 'bg-white text-violet-700 font-semibold shadow-2xs'
                        : 'text-zinc-600 hover:text-zinc-900'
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
                        ? 'bg-emerald-600/15 text-emerald-800 font-semibold'
                        : 'text-zinc-600 hover:text-zinc-900'
                    }`}
                    title={strataInstances.length ? `Strata rilevato (${strataInstances[0].model_id})${strataInstances[0].supports_vision ? ' · Vision nativa attiva' : ''}` : 'Usa server API Strata locale'}
                  >
                    Strata{strataInstances.length ? ' ●' : ''}{strataInstances[0]?.supports_vision ? ' 👁️' : ''}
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
                        ? 'bg-blue-600/15 text-blue-700 font-semibold'
                        : 'text-zinc-600 hover:text-zinc-900'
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
                        className="appearance-none bg-[#F3F1EA] hover:bg-[#ECE9E2] border border-[#E3E0D6] rounded-full px-3 py-1 pr-7 text-xs font-medium text-zinc-800 focus:outline-none transition-colors cursor-pointer disabled:opacity-50 max-w-[180px] truncate"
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
                      <ChevronDown className="absolute right-2.5 top-2 h-3.5 w-3.5 pointer-events-none text-zinc-500" />
                    </div>
                    {status?.engine_online && (
                      <button
                        type="button"
                        onClick={onUnloadGpuAll}
                        className="px-2 py-1 rounded-full bg-[#F3F1EA] hover:bg-red-50 border border-red-300 text-[10px] font-medium text-red-700 cursor-pointer"
                        title="Scarica subito tutti i modelli dalla VRAM della GPU"
                      >
                        {t('unloadGpu')}
                      </button>
                    )}
                  </div>
                ) : (
                  <button
                    type="button"
                    onClick={() => setActiveTab('settings')}
                    className="px-2.5 py-1 rounded-full bg-[#F3F1EA] hover:bg-[#ECE9E2] border border-[#E3E0D6] text-xs font-medium text-zinc-800 cursor-pointer max-w-[200px] truncate"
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
        <div className="flex items-center gap-1 sm:gap-1.5 min-w-0 flex-1 sm:flex-initial justify-end">
          {/* Mobile model & provider picker (Fase 4: pill + bottom sheet) */}
          <div className="relative sm:hidden min-w-0 flex-1 max-w-[195px]">
            <button
              type="button"
              onClick={() => setModelSheetOpen(true)}
              disabled={activeTab === 'projects' || activeTab === 'agents' || activeTab === 'settings'}
              className={`w-full flex items-center justify-between gap-1 border rounded-full px-2.5 py-1 text-[11px] font-semibold focus:outline-none cursor-pointer disabled:opacity-50 ${
                settings.llm_provider === 'strata'
                  ? 'bg-emerald-600/10 border-emerald-600/30 text-emerald-800'
                  : settings.llm_provider === 'api'
                    ? 'bg-blue-600/10 border-blue-600/30 text-blue-800'
                    : 'bg-[#F3F1EA] border-[#E3E0D6] text-zinc-900'
              }`}
              title="Scegli modello o provider"
            >
              <span className="truncate">{mobileModelLabel}</span>
              <ChevronDown className="h-3 w-3 shrink-0 text-zinc-500" />
            </button>
          </div>

          {/* PILL STATO CONTESTO & HARDWARE */}
          <button
            type="button"
            onClick={() => setSettingsOpen(true)}
            className="flex items-center gap-1 sm:gap-1.5 px-2 sm:px-2.5 py-1 rounded-full bg-[#F3F1EA] hover:bg-[#ECE9E2] border border-[#ECE9E2] text-[10px] sm:text-[11px] text-zinc-700 transition-colors cursor-pointer shrink-0"
            title="Configura finestra di contesto, temperatura e modello"
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                isLoadingModel
                  ? 'bg-amber-600 animate-ping'
                  : activeModelInfo?.status === 'ready' || deviceTarget === 'device'
                    ? 'bg-emerald-600'
                    : 'bg-blue-600'
              }`}
            />
            <span className="font-mono font-semibold">
              {status?.context_size ? `${Math.round(status.context_size / 1024)}K` : `${Math.round((settings.context_window || 51200) / 1024)}K`}
            </span>
            {isLoadingModel ? (
              <span className="hidden sm:inline text-amber-700 font-mono truncate max-w-[120px]">
                • {modelLoadingMessage || 'Caricamento...'}
              </span>
            ) : gpuTelemetry?.vram_used_mb && deviceTarget !== 'device' ? (
              <span className="hidden sm:inline text-zinc-500 font-mono">
                • {(gpuTelemetry.vram_used_mb / 1024).toFixed(1)}G
              </span>
            ) : null}
          </button>

          <button
            type="button"
            onClick={handleLaunchWidget}
            disabled={widgetState === 'busy'}
            className="flex items-center gap-1 px-2 sm:px-2.5 py-1.5 rounded-full bg-[#F3F1EA] hover:bg-[#ECE9E2] border border-[#ECE9E2] text-[11px] font-medium text-zinc-700 transition-colors cursor-pointer shrink-0 disabled:opacity-50"
            title="Apre il widget desktop dell'Agente PC oppure, se non disponibile, la chat dedicata Agente PC"
          >
            <Bot className="h-4 w-4" />
            <span className="hidden sm:inline">
              {widgetState === 'busy'
                ? 'Apro...'
                : widgetState === 'ok'
                  ? 'Widget attivo'
                  : widgetState === 'chat'
                    ? 'Chat Agente PC'
                    : widgetState === 'err'
                      ? 'Errore widget'
                      : 'Agente PC'}
            </span>
          </button>

          <button
            type="button"
            onClick={() => setDark(toggleTheme() === 'dark')}
            className="p-2 rounded-full text-zinc-600 hover:text-zinc-900 hover:bg-[#F3F1EA] transition-colors cursor-pointer shrink-0"
            title={dark ? 'Passa al tema chiaro' : 'Passa al tema scuro'}
            aria-label={dark ? 'Passa al tema chiaro' : 'Passa al tema scuro'}
          >
            {dark ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
          </button>

          <button
            type="button"
            onClick={() => setActiveTab(activeTab === 'settings' ? 'chat' : 'settings')}
            className={`p-2 rounded-full transition-colors cursor-pointer ${
              activeTab === 'settings'
                ? 'bg-blue-600/15 text-blue-700'
                : 'text-zinc-600 hover:text-zinc-900 hover:bg-[#F3F1EA]'
            }`}
            title="Impostazioni"
          >
            <Settings className="h-4 w-4" />
          </button>
        </div>
      </div>
    </header>

    <ModelPickerSheet
      open={modelSheetOpen && (activeTab === 'chat' || activeTab === 'media' || activeTab === 'hub')}
      onClose={() => setModelSheetOpen(false)}
      activeTab={activeTab}
      settings={settings}
      strataInstances={strataInstances}
      isLoadingModel={isLoadingModel}
      selectedModel={selectedModel}
      models={models}
      deviceModels={deviceModels}
      deviceTarget={deviceTarget}
      selectedImageModel={selectedImageModel}
      imageModels={imageModels}
      onSelectModel={async val => {
        if ((settings.llm_provider || 'local') !== 'local') {
          await onActivateProvider('local', { unload_gpu: false });
        }
        setSelectedModel(val);
        if (deviceTarget === 'server') onLoadModelToGpu(val);
      }}
      onActivateProvider={onActivateProvider}
      onSelectImageModel={id => {
        setSelectedImageModel(id);
        const found = imageModels.find(m => m.id === id);
        if (found) {
          setMediaSteps(found.default_steps);
          setMediaGuidance(found.default_guidance);
        }
      }}
      onOpenSettings={() => setActiveTab('settings')}
    />
    </>
  );
}
