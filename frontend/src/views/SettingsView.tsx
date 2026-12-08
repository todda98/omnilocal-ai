import React from 'react';
import {
  Check,
  CheckCircle2,
  Copy,
  Cpu,
  Download,
  FolderGit2,
  Globe,
  HardDrive,
  Image as ImageIcon,
  Layers,
  Plus,
  RefreshCw,
  Search,
  Server,
  Settings,
  Smartphone,
  Sparkles,
  Trash2,
  Upload,
  Volume2,
  Zap,
} from 'lucide-react';
import type {
  ConversationSummaryItem,
  GlobalSettings,
  ImageModel,
  MemoryItem,
  ModelItem,
  ServerStatus,
} from '../types';
import type { ClientHardwareInfo } from '../lib/webllm';
import type { ApiUrlResolver } from '../lib/api';
import { AgentPermissionControls } from '../components/AgentPermissionControls';
import { MeshPanel } from '../MeshPanel';
import { ModelDiscoverBar } from '../ModelDiscoverBar';

interface SettingsViewProps {
  getApi: ApiUrlResolver;
  serverUrl: string;
  setServerUrl: (url: string) => void;
  serverOnline: boolean;
  status: ServerStatus | null;
  settings: GlobalSettings;
  setSettings: React.Dispatch<React.SetStateAction<GlobalSettings>>;
  savingSettings: boolean;
  onSaveGlobalSettings: (s: GlobalSettings) => void;
  onQuickToggleSetting: (patch: Partial<GlobalSettings>) => void;
  onDownloadApk: () => void;
  copiedId: string | null;
  onCopy: (text: string, id: string) => void;
  clientDevice: ClientHardwareInfo;
  serverGpuName: string;
  serverGpuVram: string;
  deviceTarget: 'server' | 'device' | 'hybrid';
  setDeviceTarget: (t: 'server' | 'device' | 'hybrid') => void;
  phoneRam: { modelName: string; modelGb: string; totalUsedGb: string; totalRamGb: number; pct: number };
  gpuTelemetry: any;
  activeModelInfo: any;
  models: ModelItem[];
  selectedModel: string;
  setSelectedModel: (id: string) => void;
  isLoadingModel: boolean;
  deviceModels: ModelItem[];
  localModelFileInputRef: React.RefObject<HTMLInputElement | null>;
  onSelectLocalModelFile: (e: React.ChangeEvent<HTMLInputElement>) => void;
  pickBestServerModelId: (list: ModelItem[]) => string;
  onFetchModels: () => void;
  onFetchStatus: () => void;
  onAutoDetectServer: (manualTarget?: string) => void;
  onLoadModelToGpu: (modelId: string, modelPath?: string) => void;
  imageModels: ImageModel[];
  selectedImageModel: string;
  setSelectedImageModel: (id: string) => void;
  setMediaSteps: (n: number) => void;
  setMediaGuidance: (n: number) => void;
  scannedModels: any;
  scanningModels: boolean;
  onScanSystemModels: () => void;
  installingLlama: boolean;
  setInstallingLlama: (v: boolean) => void;
  installingMedia: boolean;
  setInstallingMedia: (v: boolean) => void;
  ggufCatalog: any[];
  ggufDownload: any;
  setGgufDownload: (d: any) => void;
  onFetchGgufCatalog: () => void;
  hostCaps: {
    os: string;
    arch: string;
    shell: string;
    workspace_root: string;
    worker_blocked: boolean;
  } | null;
  phoneFullAccess: boolean;
  setPhoneFullAccess: (v: boolean) => void;
  strataInstances: NonNullable<ServerStatus['strata_instances']>;
  providerPresets: Array<{ id: string; name: string; base_url: string; sample_model: string }>;
  apiKeyDraft: string;
  setApiKeyDraft: (v: string) => void;
  apiShowKey: boolean;
  setApiShowKey: React.Dispatch<React.SetStateAction<boolean>>;
  providerModelsList: Array<{ id: string; name: string; context_length?: number }>;
  testingProvider: boolean;
  providerTestMsg: string | null;
  setProviderTestMsg: (msg: string | null) => void;
  onFetchProvidersStatus: () => void;
  onTestProvider: (prov: 'strata' | 'api') => void;
  onActivateProvider: (prov: 'local' | 'strata' | 'api', opts?: { model_id?: string; unload_gpu?: boolean }) => void;
  onUnloadGpuAll: () => void;
  availableVoices: Array<{ id: string; name: string; label: string; gender?: string; lang?: string; engine?: string; quality?: string; downloaded?: boolean }>;
  availableLanguages: Array<{ code: string; name: string; native: string; flag: string }>;
  onSpeakText: (msgId: string, text: string) => void;
  memories: MemoryItem[];
  memorySummaries: ConversationSummaryItem[];
  memoryFilter: string;
  setMemoryFilter: (v: string) => void;
  newMemoryText: string;
  setNewMemoryText: (v: string) => void;
  loadingMemories: boolean;
  vectorStatus: { neural_ready: boolean; neural_model: string; dim: number } | null;
  reindexingProjects: boolean;
  onFetchMemories: () => void;
  onReindexProjectsMemory: () => void;
  onAddMemory: () => void;
  onDeleteMemory: (id: string) => void;
  onClearMemories: () => void;
}

export function SettingsView(props: SettingsViewProps) {
  const {
    getApi,
    serverUrl,
    setServerUrl,
    serverOnline,
    status,
    settings,
    setSettings,
    savingSettings,
    onSaveGlobalSettings,
    onQuickToggleSetting,
    onDownloadApk,
    copiedId,
    onCopy,
    clientDevice,
    serverGpuName,
    serverGpuVram,
    deviceTarget,
    setDeviceTarget,
    phoneRam,
    gpuTelemetry,
    activeModelInfo,
    models,
    selectedModel,
    setSelectedModel,
    isLoadingModel,
    deviceModels,
    localModelFileInputRef,
    onSelectLocalModelFile,
    pickBestServerModelId,
    onFetchModels,
    onFetchStatus,
    onAutoDetectServer,
    onLoadModelToGpu,
    imageModels,
    selectedImageModel,
    setSelectedImageModel,
    setMediaSteps,
    setMediaGuidance,
    scannedModels,
    scanningModels,
    onScanSystemModels,
    installingLlama,
    setInstallingLlama,
    installingMedia,
    setInstallingMedia,
    ggufCatalog,
    ggufDownload,
    setGgufDownload,
    onFetchGgufCatalog,
    hostCaps,
    phoneFullAccess,
    setPhoneFullAccess,
    strataInstances,
    providerPresets,
    apiKeyDraft,
    setApiKeyDraft,
    apiShowKey,
    setApiShowKey,
    providerModelsList,
    testingProvider,
    providerTestMsg,
    setProviderTestMsg,
    onFetchProvidersStatus,
    onTestProvider,
    onActivateProvider,
    onUnloadGpuAll,
    availableVoices,
    availableLanguages,
    onSpeakText,
    memories,
    memorySummaries,
    memoryFilter,
    setMemoryFilter,
    newMemoryText,
    setNewMemoryText,
    loadingMemories,
    vectorStatus,
    reindexingProjects,
    onFetchMemories,
    onReindexProjectsMemory,
    onAddMemory,
    onDeleteMemory,
    onClearMemories,
  } = props;

  return (
    <div className="flex-1 p-4 sm:p-6 pb-28 safe-bottom-padding overflow-y-auto max-w-4xl mx-auto w-full space-y-6">
      <div className="rounded-2xl border border-zinc-800 bg-zinc-900/80 p-6 space-y-5 shadow-lg backdrop-blur-sm">
        <div className="flex items-center justify-between border-b border-zinc-800 pb-4">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-purple-600/20 text-purple-400 border border-purple-500/30">
              <Settings className="h-5 w-5" />
            </div>
            <div>
              <h2 className="text-lg font-bold text-zinc-100 flex items-center gap-2">
                Impostazioni & Modelli Predefiniti
              </h2>
              <p className="text-xs text-zinc-400 mt-0.5">
                Configura i modelli predefiniti, la selezione manuale e l&apos;architettura ibrida {clientDevice.short} / {serverGpuName}.
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onDownloadApk}
              className="flex items-center gap-1.5 px-3 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 active:scale-95 text-white text-xs font-semibold shadow-md transition-all cursor-pointer"
              title="Scarica e installa l'ultimo APK direttamente dal server"
            >
              <Download className="h-4 w-4" />
              <span className="hidden sm:inline">Aggiorna APK</span>
              <span className="sm:hidden">APK</span>
            </button>
            <button
              type="button"
              onClick={() => onSaveGlobalSettings(settings)}
              disabled={savingSettings}
              className="flex items-center gap-2 px-4 py-2 rounded-xl bg-purple-600 hover:bg-purple-500 active:scale-95 text-white text-xs font-semibold shadow-md transition-all disabled:opacity-50 cursor-pointer"
            >
              <Check className="h-4 w-4" />
              <span>{savingSettings ? 'Salvataggio...' : 'Salva Modifiche'}</span>
            </button>
          </div>
        </div>

        {/* BANNER DIRETTO AGGIORNAMENTO APK */}
        <div className="rounded-xl bg-blue-950/40 border border-blue-500/30 p-3 flex flex-col sm:flex-row sm:items-center justify-between gap-2.5 text-xs">
          <div className="space-y-0.5">
            <span className="font-semibold text-blue-300 flex items-center gap-1.5">
              <Download className="h-4 w-4 text-blue-400" />
              Link Diretto Download APK Server
            </span>
            <p className="text-[11px] text-zinc-400">
              Se il download non si avvia, tocca &quot;Apri nel Browser&quot; o incolla l&apos;indirizzo nel browser del tuo dispositivo:
            </p>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={onDownloadApk}
              className="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 active:scale-95 text-white font-medium text-xs shadow-sm transition-colors cursor-pointer"
            >
              Apri nel Browser
            </button>
            <button
              type="button"
              onClick={() => onCopy(getApi('/omnilocal-ai.apk'), 'apk-link')}
              className="px-2.5 py-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700 active:scale-95 text-zinc-300 font-mono text-xs flex items-center gap-1 transition-colors cursor-pointer"
              title="Copia link download"
            >
              {copiedId === 'apk-link' ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
              <span>Copia Link</span>
            </button>
          </div>
        </div>

        {/* APPLE STUDIO HARDWARE & NEURAL ENGINE MONITOR */}
        <div className="rounded-2xl border border-white/[0.08] bg-gradient-to-br from-zinc-900/90 via-zinc-950/90 to-black p-5 space-y-4 shadow-xl backdrop-blur-xl">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/[0.06] pb-3">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-purple-500/10 text-purple-400 border border-purple-500/20 shadow-inner">
                {deviceTarget === 'device' ? <Smartphone className="h-5 w-5 text-blue-400" /> : <Cpu className="h-5 w-5" />}
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <h3 className="text-sm font-semibold text-zinc-100">
                    {deviceTarget === 'device' ? `Acceleratore On-Device • ${clientDevice.name}` : 'Acceleratore Neurale & Compute Engine'}
                  </h3>
                  <span
                    className={`px-2 py-0.5 rounded-full text-[10px] font-mono font-medium border flex items-center gap-1 ${
                      deviceTarget === 'device'
                        ? 'bg-blue-500/10 text-blue-400 border-blue-500/20'
                        : 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                    }`}
                  >
                    <span className={`h-1.5 w-1.5 rounded-full ${deviceTarget === 'device' ? 'bg-blue-400' : 'bg-emerald-400'} animate-pulse`} />
                    {deviceTarget === 'device' ? clientDevice.tag : 'Accelerazione Server'}
                  </span>
                </div>
                <p className="text-[11px] text-zinc-400">
                  {deviceTarget === 'device'
                    ? `${clientDevice.name} • ${clientDevice.npu} • ~${phoneRam.totalRamGb} GB RAM Totale`
                    : `${serverGpuName} • ${serverGpuVram}`}
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <div className="flex items-center gap-1 bg-zinc-950 p-1 rounded-xl border border-zinc-800">
                <button
                  type="button"
                  onClick={() => {
                    setDeviceTarget('device');
                    if (deviceModels.length > 0) setSelectedModel(deviceModels[0].id);
                  }}
                  className={`px-2.5 py-1 rounded-lg text-xs font-semibold transition-all cursor-pointer ${
                    deviceTarget === 'device' ? 'bg-blue-600 text-white shadow-sm' : 'text-zinc-400 hover:text-zinc-200'
                  }`}
                >
                  📱 {clientDevice.short}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setDeviceTarget('server');
                    const best = pickBestServerModelId(models);
                    if (best) setSelectedModel(best);
                  }}
                  className={`px-2.5 py-1 rounded-lg text-xs font-semibold transition-all cursor-pointer ${
                    deviceTarget === 'server' ? 'bg-purple-600 text-white shadow-sm' : 'text-zinc-400 hover:text-zinc-200'
                  }`}
                >
                  🖥️ {serverGpuName}
                </button>
              </div>

              <button
                type="button"
                onClick={onFetchModels}
                className="px-2.5 py-1.5 rounded-lg bg-zinc-800/80 hover:bg-zinc-700 text-zinc-300 text-xs font-medium flex items-center gap-1.5 transition-colors"
                title="Aggiorna telemetria hardware"
              >
                <RefreshCw className="h-3 w-3" />
                <span>Aggiorna</span>
              </button>
              {deviceTarget !== 'device' && activeModelInfo?.status === 'ready' && (
                <button
                  type="button"
                  onClick={async () => {
                    await fetch(getApi('/api/models/unload'), { method: 'POST' });
                    onFetchModels();
                  }}
                  className="px-2.5 py-1.5 rounded-lg bg-red-950/40 hover:bg-red-900/60 border border-red-500/30 text-red-300 text-xs font-medium transition-colors"
                  title="Scarica il modello dalla VRAM per liberare tutta la memoria"
                >
                  Libera VRAM
                </button>
              )}
            </div>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.05] space-y-1.5">
              <div className="flex items-center justify-between text-[11px] text-zinc-400">
                <span>{deviceTarget === 'device' ? 'RAM Dispositivo' : 'VRAM Allocata'}</span>
                <span className={`font-mono font-semibold ${deviceTarget === 'device' ? 'text-blue-300' : 'text-purple-300'}`}>
                  {deviceTarget === 'device'
                    ? `${phoneRam.totalUsedGb} / ${phoneRam.totalRamGb} GB`
                    : `${gpuTelemetry?.vram_used_mb ? (gpuTelemetry.vram_used_mb / 1024).toFixed(1) : '0'} / ${status?.gpu?.memory_total_mb ? (status.gpu.memory_total_mb / 1024).toFixed(0) : '32'} GB`}
                </span>
              </div>
              <div className="h-2 w-full bg-zinc-800 rounded-full overflow-hidden">
                <div
                  className={`h-full rounded-full transition-all duration-500 ${
                    deviceTarget === 'device'
                      ? 'bg-gradient-to-r from-blue-500 to-cyan-400'
                      : 'bg-gradient-to-r from-purple-500 to-indigo-400'
                  }`}
                  style={{
                    width: `${deviceTarget === 'device' ? phoneRam.pct : Math.min(100, Math.max(5, ((gpuTelemetry?.vram_used_mb || 0) / (status?.gpu?.memory_total_mb || 32768)) * 100))}%`,
                  }}
                />
              </div>
              <span className="text-[10px] text-zinc-400 block text-right font-mono">
                {deviceTarget === 'device'
                  ? `Modello: ~${phoneRam.modelGb} GB (${phoneRam.pct}%)`
                  : `${Math.round(((gpuTelemetry?.vram_used_mb || 0) / (status?.gpu?.memory_total_mb || 32768)) * 100)}% Utilizzato`}
              </span>
            </div>

            <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.05] space-y-1">
              <span className="text-[11px] text-zinc-400 block">
                {deviceTarget === 'device' ? 'Temperatura Dispositivo' : 'Temperatura GPU'}
              </span>
              <div className="flex items-baseline gap-1.5">
                <span className="text-lg font-bold text-zinc-100 font-mono">
                  {deviceTarget === 'device' ? '33°C' : `${gpuTelemetry?.temperature_c || 29}°C`}
                </span>
                <span className="text-[10px] text-emerald-400 font-medium">Ottimale</span>
              </div>
              <span className="text-[10px] text-zinc-400 block">
                {deviceTarget === 'device' ? 'Operativo' : 'Raffreddamento attivo'}
              </span>
            </div>

            <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.05] space-y-1">
              <span className="text-[11px] text-zinc-400 block">
                {deviceTarget === 'device' ? 'Assorbimento Batteria' : 'Assorbimento TDP'}
              </span>
              <div className="flex items-baseline gap-1.5">
                <span className="text-lg font-bold text-zinc-100 font-mono">
                  {deviceTarget === 'device' ? '~3.5W' : `${gpuTelemetry?.power_w || 25}W`}
                </span>
                <span className="text-[10px] text-zinc-400 font-mono">
                  {deviceTarget === 'device' ? '/ Batteria' : '/ 250W'}
                </span>
              </div>
              <span className="text-[10px] text-emerald-400 block">
                {deviceTarget === 'device' ? 'Basso consumo' : 'Efficienza massima'}
              </span>
            </div>

            <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.05] space-y-1">
              <span className="text-[11px] text-zinc-400 block">
                {deviceTarget === 'device' ? 'Modello in RAM' : 'Modello in VRAM'}
              </span>
              <span
                className="text-xs font-semibold text-zinc-200 block truncate"
                title={deviceTarget === 'device' ? selectedModel || 'Gemma 2 4B' : activeModelInfo?.current_model || 'Qwen 3.8 27B Vision'}
              >
                {deviceTarget === 'device' ? selectedModel || 'Gemma 2 4B' : activeModelInfo?.current_model || 'Qwen 3.8 27B Vision'}
              </span>
              <span
                className={`text-[10px] font-medium flex items-center gap-1 ${
                  deviceTarget === 'device' || activeModelInfo?.status === 'ready' ? 'text-emerald-400' : 'text-amber-400'
                }`}
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    deviceTarget === 'device' || activeModelInfo?.status === 'ready' ? 'bg-emerald-400' : 'bg-amber-400 animate-pulse'
                  }`}
                />
                {deviceTarget === 'device' ? '100% In-Memory' : activeModelInfo?.status_message || 'Pronto su GPU'}
              </span>
            </div>
          </div>
        </div>

        {/* CARD 1: SELEZIONE MODELLI & CARICAMENTO ISTANTANEO */}
        <div className="space-y-4 p-5 rounded-2xl bg-zinc-900/80 border border-white/[0.06] shadow-lg backdrop-blur-xl">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-800 pb-3">
            <div>
              <h3 className="text-sm font-bold text-zinc-100 flex items-center gap-2">
                <Zap className="h-4 w-4 text-purple-400" />
                Catalogo Modelli & Switch Istantaneo su {serverGpuName}
              </h3>
              <p className="text-xs text-zinc-400 mt-0.5">
                Tocca &quot;Carica su GPU&quot; per trasferire qualsiasi modello nella memoria della GPU ({serverGpuName}) in tempo reale.
              </p>
            </div>
            <span className="text-xs text-purple-300 font-medium bg-purple-950/60 border border-purple-500/30 px-2.5 py-1 rounded-full">
              {models.length} Modelli Disponibili
            </span>
          </div>

          {models.length === 0 ? (
            <div className="p-4 rounded-xl border border-zinc-800 bg-zinc-950/80 text-center space-y-3">
              <div className="text-zinc-400 text-xs">
                {serverOnline
                  ? 'Nessun modello LLM trovato o scansione in corso...'
                  : 'Server PC non connesso. Connettiti via Tailscale o usa i modelli locali del dispositivo:'}
              </div>
              <div className="flex flex-wrap items-center justify-center gap-2">
                <button
                  type="button"
                  onClick={() => onAutoDetectServer()}
                  className="px-3 py-1.5 rounded-xl bg-purple-600/30 hover:bg-purple-600/50 border border-purple-500/40 text-purple-200 text-xs font-semibold cursor-pointer"
                >
                  ⚡ Rileva Server GPU
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setDeviceTarget('device');
                    if (deviceModels.length > 0) setSelectedModel(deviceModels[0].id);
                  }}
                  className="px-3 py-1.5 rounded-xl bg-emerald-600/30 hover:bg-emerald-600/50 border border-emerald-500/40 text-emerald-200 text-xs font-semibold cursor-pointer"
                >
                  📱 Usa {clientDevice.short} Locale (Gemma 4B)
                </button>
              </div>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
              {models.map(m => {
                const isFlagship = m.recommended || m.id.includes('Qwen3.8');
                const isActive = m.active;
                const isCurrentlyLoadingThis = isLoadingModel && selectedModel === m.id;
                const isDefault = m.id === (settings.default_chat_model || selectedModel);

                return (
                  <div
                    key={m.id}
                    className={`p-4 rounded-xl border transition-all flex flex-col justify-between space-y-3 ${
                      isActive
                        ? 'bg-gradient-to-br from-purple-950/30 via-zinc-900 to-zinc-950 border-purple-500/60 shadow-md ring-1 ring-purple-500/30'
                        : isFlagship
                          ? 'bg-zinc-900/90 border-zinc-700/80 hover:border-zinc-500'
                          : 'bg-zinc-950/80 border-zinc-800/80 hover:border-zinc-700'
                    }`}
                  >
                    <div className="space-y-2">
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <div className="flex items-center gap-1.5 flex-wrap">
                            <span className="text-xs font-bold text-zinc-100">{m.name.split('(')[0]}</span>
                            {isDefault && (
                              <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-amber-500/10 border border-amber-500/30 text-amber-300 font-medium">
                                ⭐ Predefinito
                              </span>
                            )}
                          </div>
                          <span className="text-[11px] text-zinc-400 block mt-0.5">
                            {isFlagship
                              ? 'Ammiraglio: Multimodale Vision, Chat, Codice & Ragionamento'
                              : m.type === 'llm_mobile'
                                ? `Ottimizzato per inferenza on-device (${clientDevice.type})`
                                : 'Modello locale GGUF scansionato sul disco'}
                          </span>
                        </div>

                        {isActive ? (
                          <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-500/15 text-emerald-400 border border-emerald-500/30 flex items-center gap-1 shrink-0">
                            <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse" />
                            ATTIVO SU GPU
                          </span>
                        ) : (
                          <span className="text-[10px] text-zinc-400 font-mono shrink-0">~{Math.round(m.vram_mb / 1024)} GB VRAM</span>
                        )}
                      </div>

                      <div className="flex items-center gap-2 text-[10px] text-zinc-400 font-mono">
                        <span className="px-1.5 py-0.5 rounded bg-zinc-800/80 text-zinc-300">
                          {isFlagship ? 'Q5_K_M (18.2 GB)' : m.type.toUpperCase()}
                        </span>
                        <span>•</span>
                        <span>Ctx: {m.context_tokens || 8192} token</span>
                      </div>
                    </div>

                    <div className="flex items-center gap-2 pt-1 border-t border-zinc-800/60">
                      {isActive ? (
                        <div className="flex-1 text-center py-1.5 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 text-xs font-semibold flex items-center justify-center gap-1.5">
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          <span>In Esecuzione su GPU</span>
                        </div>
                      ) : (
                        <button
                          type="button"
                          onClick={() => onLoadModelToGpu(m.id, m.id)}
                          disabled={isLoadingModel}
                          className="flex-1 py-1.5 px-3 rounded-lg bg-purple-600 hover:bg-purple-500 active:scale-95 text-white text-xs font-semibold shadow-xs flex items-center justify-center gap-1.5 transition-all disabled:opacity-50 cursor-pointer"
                        >
                          {isCurrentlyLoadingThis ? (
                            <>
                              <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                              <span>Caricamento VRAM...</span>
                            </>
                          ) : (
                            <>
                              <Zap className="h-3.5 w-3.5" />
                              <span>Carica su GPU</span>
                            </>
                          )}
                        </button>
                      )}

                      <button
                        type="button"
                        onClick={() => {
                          setSettings({ ...settings, default_chat_model: m.id });
                          onSaveGlobalSettings({ ...settings, default_chat_model: m.id });
                        }}
                        className={`py-1.5 px-2.5 rounded-lg border text-xs font-medium transition-all cursor-pointer ${
                          isDefault
                            ? 'bg-amber-500/15 border-amber-500/40 text-amber-300'
                            : 'bg-zinc-800/60 hover:bg-zinc-800 border-zinc-700/60 text-zinc-300'
                        }`}
                        title="Imposta come modello predefinito per tutte le nuove chat"
                      >
                        ⭐
                      </button>
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          <div className="pt-3 border-t border-zinc-800 space-y-2">
            <div className="flex items-center justify-between">
              <label className="text-xs font-semibold text-zinc-300 flex items-center gap-2">
                <ImageIcon className="h-3.5 w-3.5 text-purple-400" />
                Modello Immagini & Diffusione Predefinito (Studio Media):
              </label>
              <span className="text-[10px] text-purple-300">{imageModels.length} disponibili</span>
            </div>
            <select
              value={settings.default_image_model || selectedImageModel}
              onChange={e => {
                const val = e.target.value;
                setSettings({ ...settings, default_image_model: val });
                setSelectedImageModel(val);
                const found = imageModels.find(m => m.id === val);
                if (found) {
                  setMediaSteps(found.default_steps);
                  setMediaGuidance(found.default_guidance);
                }
              }}
              className="w-full bg-zinc-950 border border-zinc-700/80 rounded-xl px-3 py-2.5 text-xs text-purple-200 font-medium focus:outline-none focus:border-purple-500 cursor-pointer"
            >
              {imageModels.map(m => (
                <option key={m.id} value={m.id}>
                  {m.name} ({m.badge}) {m.id === (settings.default_image_model || selectedImageModel) ? '⭐ (Predefinito)' : ''}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* CARD 2: TARGET ARCHITETTURA IBRIDA */}
        <div className="space-y-2 p-4 rounded-xl bg-zinc-950 border border-zinc-800">
          <label className="text-xs font-semibold text-zinc-300 flex items-center gap-1.5">
            <Smartphone className="h-4 w-4 text-purple-400" />
            Target Architettura Ibrida (Edge vs Server):
          </label>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div
              onClick={() => {
                setDeviceTarget('server');
                setSettings({ ...settings, default_device_target: 'server' });
              }}
              className={`p-3 rounded-xl border cursor-pointer transition-all flex flex-col justify-between ${
                deviceTarget === 'server' ? 'bg-purple-600/20 border-purple-500 text-white shadow-xs' : 'bg-zinc-900 border-zinc-800 text-zinc-400 hover:text-zinc-200'
              }`}
            >
              <div className="flex items-center gap-2 mb-1">
                <Server className="h-4 w-4 text-purple-400" />
                <span className="text-xs font-semibold">🖥️ Server GPU</span>
              </div>
              <span className="text-[11px] text-zinc-400">{serverGpuName} ({serverGpuVram}) per modelli pesanti</span>
            </div>

            <div
              onClick={() => {
                setDeviceTarget('device');
                setSettings({ ...settings, default_device_target: 'device' });
              }}
              className={`p-3 rounded-xl border cursor-pointer transition-all flex flex-col justify-between ${
                deviceTarget === 'device' ? 'bg-emerald-600/20 border-emerald-500 text-white shadow-xs' : 'bg-zinc-900 border-zinc-800 text-zinc-400 hover:text-zinc-200'
              }`}
            >
              <div className="flex items-center gap-2 mb-1">
                <Smartphone className="h-4 w-4 text-emerald-400" />
                <span className="text-xs font-semibold">📱 {clientDevice.short} Locale</span>
              </div>
              <span className="text-[11px] text-zinc-400">100% Offline in RAM (Gemma 4B, Qwen 3B, SDXS compatti)</span>
            </div>

            <div
              onClick={() => {
                setDeviceTarget('hybrid');
                setSettings({ ...settings, default_device_target: 'hybrid' });
              }}
              className={`p-3 rounded-xl border cursor-pointer transition-all flex flex-col justify-between ${
                deviceTarget === 'hybrid' ? 'bg-cyan-600/20 border-cyan-500 text-white shadow-xs' : 'bg-zinc-900 border-zinc-800 text-zinc-400 hover:text-zinc-200'
              }`}
            >
              <div className="flex items-center gap-2 mb-1">
                <Sparkles className="h-4 w-4 text-cyan-400" />
                <span className="text-xs font-semibold">⚡ Ibrido Intelligente</span>
              </div>
              <span className="text-[11px] text-zinc-400">Prompt sul dispositivo, elaborazione pesante su server</span>
            </div>
          </div>
        </div>

        {/* CARD DEDICATA: MODELLI LOCALI ON-DEVICE */}
        <div className="space-y-4 p-5 rounded-2xl bg-zinc-900/90 border border-emerald-500/30 shadow-xl backdrop-blur-xl">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-800 pb-3">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-500/10 text-emerald-400 border border-emerald-500/20">
                <Smartphone className="h-5 w-5" />
              </div>
              <div>
                <h3 className="text-sm font-bold text-zinc-100 flex items-center gap-2">
                  Modelli sul {clientDevice.name} ({clientDevice.type})
                </h3>
                <p className="text-xs text-zinc-400 mt-0.5">
                  Esecuzione 100% offline in memoria locale per Gemma 4B e modelli GGUF memorizzati sul dispositivo.
                </p>
              </div>
            </div>
            <span className="text-xs text-emerald-300 font-medium bg-emerald-950/60 border border-emerald-500/30 px-2.5 py-1 rounded-full">
              {deviceModels.length} Modelli sul Dispositivo
            </span>
          </div>

          <input
            type="file"
            ref={localModelFileInputRef}
            onChange={onSelectLocalModelFile}
            accept=".gguf,.bin,.task,.litertlm,.tflite,.safetensors,*"
            className="hidden"
          />
          <div
            onClick={() => localModelFileInputRef.current?.click()}
            className="p-4 rounded-xl border border-dashed border-emerald-500/40 bg-emerald-950/20 hover:bg-emerald-950/30 transition-all cursor-pointer flex flex-col sm:flex-row items-center justify-between gap-3 text-center sm:text-left"
          >
            <div className="flex items-center gap-3">
              <div className="p-2.5 rounded-xl bg-emerald-500/20 text-emerald-300">
                <Upload className="h-5 w-5" />
              </div>
              <div>
                <span className="text-xs font-bold text-emerald-200 block">
                  📂 Seleziona file Modello (.gguf / .bin) dal Dispositivo
                </span>
                <span className="text-[11px] text-zinc-400 block mt-0.5">
                  Tocca per sfogliare la cartella Download o l&apos;archivio interno del tuo dispositivo.
                </span>
              </div>
            </div>
            <span className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold shrink-0">
              Sfoglia File
            </span>
          </div>

          <div className="p-3.5 rounded-xl bg-zinc-950/80 border border-zinc-800 text-xs space-y-2">
            <div className="flex items-center gap-2 text-zinc-300 font-semibold">
              <span className="text-amber-400">💡</span>
              <span>Perché Edge Gallery non mostra il file nelle altre app?</span>
            </div>
            <p className="text-[11px] text-zinc-400 leading-relaxed">
              L&apos;app <strong>AI Edge Gallery</strong> salva i modelli nella sua sandbox privata protetta (<code className="text-zinc-300">/data/data/com.google.ai.edge.gallery/files/</code>) in formato proprietario LiteRT (<code className="text-zinc-300">.litertlm</code>). Per motivi di sicurezza, Android impedisce alle altre app di leggere direttamente quella cartella privata.
            </p>
            <div className="flex flex-wrap items-center gap-2 pt-1">
              <a
                href="https://huggingface.co/bartowski/gemma-2-2b-it-GGUF/resolve/main/gemma-2-2b-it-Q4_K_M.gguf"
                target="_blank"
                rel="noreferrer"
                className="px-2.5 py-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-zinc-200 text-[11px] font-medium flex items-center gap-1.5 transition-colors border border-zinc-700"
              >
                <Download className="h-3.5 w-3.5 text-emerald-400" />
                <span>Scarica Gemma 2 2B GGUF nei Download (1.6 GB)</span>
              </a>
              <a
                href="https://huggingface.co/bartowski/gemma-2-9b-it-GGUF/resolve/main/gemma-2-9b-it-IQ3_M.gguf"
                target="_blank"
                rel="noreferrer"
                className="px-2.5 py-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-zinc-200 text-[11px] font-medium flex items-center gap-1.5 transition-colors border border-zinc-700"
              >
                <Download className="h-3.5 w-3.5 text-purple-400" />
                <span>Scarica Gemma 2 4B/9B GGUF (Download)</span>
              </a>
            </div>
            <p className="text-[10px] text-zinc-500">
              I file scaricati tramite browser finiscono nella cartella <strong>Download</strong> del dispositivo e possono essere selezionati all&apos;istante con il tasto &quot;Sfoglia File&quot;!
            </p>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {deviceModels.map(dm => {
              const isSelected = selectedModel === dm.id && deviceTarget === 'device';
              return (
                <div
                  key={dm.id}
                  className={`p-3.5 rounded-xl border transition-all flex flex-col justify-between space-y-2.5 ${
                    isSelected ? 'bg-emerald-950/30 border-emerald-500/60 shadow-md ring-1 ring-emerald-500/30' : 'bg-zinc-950 border-zinc-800/80 hover:border-zinc-700'
                  }`}
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-zinc-100 truncate">{dm.name}</span>
                      {isSelected && (
                        <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 font-semibold border border-emerald-500/30 shrink-0">
                          ATTIVO
                        </span>
                      )}
                    </div>
                    <span className="text-[11px] text-zinc-400 block mt-1">
                      {dm.type} • RAM: ~{Math.round(dm.vram_mb / 1024)} GB
                    </span>
                  </div>

                  <div className="flex items-center gap-2 pt-1 border-t border-zinc-800/60">
                    <button
                      type="button"
                      onClick={() => {
                        setSelectedModel(dm.id);
                        setDeviceTarget('device');
                      }}
                      className={`flex-1 py-1.5 px-3 rounded-lg text-xs font-semibold transition-all cursor-pointer ${
                        isSelected ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40' : 'bg-zinc-800 hover:bg-zinc-700 text-zinc-200'
                      }`}
                    >
                      {isSelected ? '✓ Modello Attivo' : `Attiva su ${clientDevice.short}`}
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        </div>

        {/* CARD 3: AUTO-DISCOVERY & SCANSIONE DISCHI */}
        <div className="space-y-3 p-4 rounded-xl bg-zinc-950 border border-zinc-800">
          <div className="flex items-center justify-between">
            <label className="text-xs font-semibold text-zinc-200 flex items-center gap-2">
              <HardDrive className="h-4 w-4 text-indigo-400" />
              Auto-Discovery & Cartelle Modelli Rilevate
            </label>
            <button
              type="button"
              onClick={onScanSystemModels}
              disabled={scanningModels}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-zinc-200 text-xs font-semibold transition-colors disabled:opacity-50 cursor-pointer"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${scanningModels ? 'animate-spin text-purple-400' : ''}`} />
              <span>{scanningModels ? 'Scansione in corso...' : 'Scansiona Dischi'}</span>
            </button>
          </div>

          <p className="text-xs text-zinc-400">
            Il sistema individua automaticamente i modelli presenti su Hugging Face Hub, <code className="text-purple-300">MODELS_DIR</code> e nella cartella locale <code className="text-purple-300">./models</code>.
          </p>

          {scannedModels && (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2">
              <div className="p-3 rounded-lg bg-zinc-900 border border-zinc-800">
                <div className="text-[11px] text-zinc-400">Modelli Diffusione:</div>
                <div className="text-sm font-bold text-purple-300 mt-0.5">{scannedModels.diffusion_models?.length || 0} trovati</div>
              </div>
              <div className="p-3 rounded-lg bg-zinc-900 border border-zinc-800">
                <div className="text-[11px] text-zinc-400">Modelli LLM GGUF:</div>
                <div className="text-sm font-bold text-indigo-300 mt-0.5">{scannedModels.llm_models?.length || 0} trovati</div>
              </div>
              <div className="p-3 rounded-lg bg-zinc-900 border border-zinc-800">
                <div className="text-[11px] text-zinc-400">VAE & Text Encoders:</div>
                <div className="text-sm font-bold text-zinc-200 mt-0.5">{(scannedModels.vae_models?.length || 0) + (scannedModels.text_encoders?.length || 0)} pronti</div>
              </div>
            </div>
          )}
        </div>

        {/* CARD 4: CONNESSIONE SERVER */}
        <div className="space-y-3 p-4 rounded-xl bg-zinc-950 border border-zinc-800">
          <div className="flex items-center justify-between">
            <label className="text-xs font-semibold text-zinc-200 flex items-center gap-2">
              <Server className="h-4 w-4 text-emerald-400" />
              Indirizzo Endpoint Server PC (Tailscale VPN / Wi-Fi)
            </label>
            <span
              className={`text-[10px] px-2 py-0.5 rounded-full font-semibold ${
                serverOnline ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20' : 'bg-red-500/10 text-red-400 border border-red-500/20'
              }`}
            >
              {serverOnline ? '● Connesso' : '○ Disconnesso'}
            </span>
          </div>

          <div className="flex gap-2">
            <input
              type="text"
              value={serverUrl}
              onChange={e => setServerUrl(e.target.value)}
              placeholder="http://127.0.0.1:8000"
              className="flex-1 bg-zinc-900 border border-zinc-700/80 rounded-xl px-3 py-2 text-xs text-zinc-200 font-mono outline-none focus:border-purple-500"
            />
            <button
              type="button"
              onClick={() => onAutoDetectServer(serverUrl)}
              className="px-3 py-2 rounded-xl bg-purple-600 hover:bg-purple-500 text-xs text-white font-semibold cursor-pointer shrink-0"
            >
              Testa
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2 pt-1">
            {status?.tailscale_ip && (
              <button
                type="button"
                onClick={() => onAutoDetectServer(`http://${status.tailscale_ip}:8000`)}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-purple-950/40 hover:bg-purple-900/50 border border-purple-500/30 text-purple-200 text-xs font-medium transition-colors cursor-pointer"
              >
                <Globe className="h-3.5 w-3.5 text-purple-400" />
                <span>🌐 Usa Tailscale ({status.tailscale_ip})</span>
              </button>
            )}
            {status?.lan_ip && (
              <button
                type="button"
                onClick={() => onAutoDetectServer(`http://${status.lan_ip}:8000`)}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-zinc-900 hover:bg-zinc-800 border border-zinc-700 text-zinc-300 text-xs font-medium transition-colors cursor-pointer"
              >
                <Server className="h-3.5 w-3.5 text-zinc-400" />
                <span>🏠 Usa LAN ({status.lan_ip})</span>
              </button>
            )}
            <button
              type="button"
              onClick={() => onAutoDetectServer()}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-zinc-900 hover:bg-zinc-800 border border-zinc-700 text-zinc-300 text-xs font-medium transition-colors cursor-pointer"
            >
              <RefreshCw className="h-3.5 w-3.5 text-amber-400" />
              <span>⚡ Auto-Detect</span>
            </button>
          </div>
        </div>

        {/* CARD MOTORE LLAMA.CPP BOOTSTRAPPER */}
        <div className="space-y-3 p-4 rounded-xl bg-zinc-950 border border-zinc-800">
          <div className="flex items-center justify-between border-b border-zinc-800 pb-2">
            <div className="flex items-center gap-2">
              <Cpu className="h-4 w-4 text-emerald-400" />
              <span className="text-xs font-semibold text-zinc-200">Motore Inferenza Locale (llama.cpp)</span>
            </div>
            <span
              className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${
                status?.llama_engine?.installed ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30' : 'bg-amber-500/15 text-amber-300 border border-amber-500/30'
              }`}
            >
              {status?.llama_engine?.installed ? 'Installato' : 'Da scaricare'}
            </span>
          </div>
          <p className="text-[11px] text-zinc-400">
            {status?.llama_engine?.message || 'Al primo avvio di un modello LLM, OmniLocal AI scarica automaticamente i binari ufficiali llama-server nella cartella ./bin/.'}
          </p>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={installingLlama || status?.llama_engine?.status === 'downloading' || status?.llama_engine?.status === 'extracting'}
              onClick={async () => {
                setInstallingLlama(true);
                try {
                  await fetch(getApi(`/api/engines/llama/install?force=${status?.llama_engine?.installed ? 'true' : 'false'}`), { method: 'POST' });
                  setTimeout(onFetchStatus, 1200);
                } catch (e) {
                  console.error(e);
                } finally {
                  setInstallingLlama(false);
                }
              }}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600/20 hover:bg-emerald-600/30 border border-emerald-500/40 text-emerald-200 text-xs font-medium transition-colors cursor-pointer disabled:opacity-50"
            >
              <Download className="h-3.5 w-3.5" />
              <span>{status?.llama_engine?.installed ? 'Aggiorna llama.cpp' : 'Scarica llama.cpp ora'}</span>
            </button>
            {status?.llama_engine?.status === 'downloading' && (
              <span className="text-[11px] text-amber-300 font-mono">{status.llama_engine.progress_pct}%</span>
            )}
          </div>

          {ggufCatalog.length > 0 && (
            <div className="pt-2 border-t border-zinc-800/70 space-y-2">
              <div className="flex items-center justify-between text-[11px] text-zinc-300 font-medium">
                <span>Modelli Chat GGUF (Download automatico):</span>
                <button type="button" onClick={onFetchGgufCatalog} className="text-[10px] text-emerald-400 hover:underline">
                  Aggiorna
                </button>
              </div>
              {ggufDownload?.status === 'downloading' && (
                <div className="p-2 rounded-lg bg-emerald-950/30 border border-emerald-500/30 text-[11px] text-emerald-200 font-mono">
                  {ggufDownload.message || `Download in corso: ${ggufDownload.progress_pct}%`}
                </div>
              )}
              <div className="space-y-1.5">
                {ggufCatalog.map(item => (
                  <div key={item.id} className="flex items-center justify-between gap-2 p-2 rounded-lg bg-zinc-900/70 border border-zinc-800 text-[11px]">
                    <div className="min-w-0">
                      <div className="font-medium text-zinc-200 truncate">{item.name}</div>
                      <div className="text-[10px] text-zinc-500">{item.badge} • {item.size_gb} GB</div>
                    </div>
                    {item.is_downloaded ? (
                      <span className="px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 text-[10px] shrink-0">
                        ✓ Pronto
                      </span>
                    ) : (
                      <button
                        type="button"
                        disabled={ggufDownload?.status === 'downloading'}
                        onClick={async () => {
                          try {
                            await fetch(getApi('/api/models/download'), {
                              method: 'POST',
                              headers: { 'Content-Type': 'application/json' },
                              body: JSON.stringify({ model_id: item.id }),
                            });
                            const poll = setInterval(async () => {
                              const r = await fetch(getApi('/api/models/download/status'));
                              if (r.ok) {
                                const st = await r.json();
                                setGgufDownload(st);
                                if (st.status !== 'downloading') {
                                  clearInterval(poll);
                                  onFetchGgufCatalog();
                                  onFetchModels();
                                }
                              }
                            }, 1500);
                          } catch (e) {
                            console.error(e);
                          }
                        }}
                        className="px-2.5 py-1 rounded bg-emerald-600/20 hover:bg-emerald-600/30 border border-emerald-500/40 text-emerald-200 text-[10px] shrink-0 disabled:opacity-40"
                      >
                        Scarica
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="pt-2 border-t border-zinc-800/70">
            <ModelDiscoverBar
              kind="llm"
              getApi={getApi}
              hwLabel={serverGpuName}
              onLlmDownloaded={() => {
                onFetchGgufCatalog();
                onFetchModels();
                onScanSystemModels();
              }}
            />
          </div>

          <div className="pt-2 border-t border-zinc-800/70 space-y-1 text-[11px] text-zinc-400">
            <div>
              📱 Dispositivo rilevato: <strong className="text-zinc-200">{clientDevice.name}</strong> ({clientDevice.ramGb} GB RAM •{' '}
              {clientDevice.webgpuSupported ? 'WebGPU attivo' : 'WebGPU richiede HTTPS'})
            </div>
            {status?.tailscale_dns && !status?.https_configured && (
              <div className="text-[10px] text-amber-300/90">
                🔒 Per sbloccare WebGPU + modello esatto su smartphone via Tailscale: avvia con HTTPS (`python backend/run_server.py --https`).
              </div>
            )}
          </div>
        </div>

        {/* CARD MOTORE MEDIA DIFFUSERS + PYTORCH CUDA */}
        <div className="space-y-3 p-4 rounded-xl bg-zinc-950 border border-zinc-800">
          <div className="flex items-center justify-between border-b border-zinc-800 pb-2">
            <div className="flex items-center gap-2">
              <ImageIcon className="h-4 w-4 text-purple-400" />
              <span className="text-xs font-semibold text-zinc-200">Motore Immagini Standalone (PyTorch CUDA + Diffusers)</span>
            </div>
            <span
              className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${
                status?.media_engine?.installed ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30' : 'bg-amber-500/15 text-amber-300 border border-amber-500/30'
              }`}
            >
              {status?.media_engine?.installed ? 'Installato' : 'Da installare'}
            </span>
          </div>
          <p className="text-[11px] text-zinc-400">
            {status?.media_engine?.message || 'Al primo avvio di Media Studio, OmniLocal AI scarica automaticamente PyTorch CUDA e Hugging Face Diffusers in ./engines/media_venv/ (zero ComfyUI).'}
          </p>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={installingMedia || ['checking', 'creating_env', 'installing_torch', 'installing_diffusers', 'verifying'].includes(status?.media_engine?.status || '')}
              onClick={async () => {
                setInstallingMedia(true);
                try {
                  await fetch(getApi(`/api/engines/media/install?force=${status?.media_engine?.installed ? 'true' : 'false'}`), { method: 'POST' });
                  setTimeout(onFetchStatus, 1500);
                } catch (e) {
                  console.error(e);
                } finally {
                  setInstallingMedia(false);
                }
              }}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-purple-600/20 hover:bg-purple-600/30 border border-purple-500/40 text-purple-200 text-xs font-medium transition-colors cursor-pointer disabled:opacity-50"
            >
              <Download className="h-3.5 w-3.5" />
              <span>{status?.media_engine?.installed ? 'Reinstalla PyTorch CUDA' : 'Scarica PyTorch CUDA + Diffusers'}</span>
            </button>
            {['checking', 'creating_env', 'installing_torch', 'installing_diffusers', 'verifying'].includes(status?.media_engine?.status || '') && (
              <span className="text-[11px] text-purple-300 font-mono">{status?.media_engine?.progress_pct || 0}%</span>
            )}
          </div>
        </div>

        {/* CARD COMMUNITY GPU MESH */}
        <MeshPanel getApi={getApi} />

        {/* CARD 5: PARAMETRI DI INFERENZA, PROVIDER, VOCE & MEMORIA */}
        <div className="space-y-4 p-4 rounded-xl bg-zinc-950 border border-zinc-800">
          <div className="flex justify-between items-center text-xs font-semibold text-zinc-200 border-b border-zinc-800 pb-2">
            <span>Parametri di Inferenza & Creatività</span>
            <span className="text-purple-400 font-mono">T° {settings.temperature}</span>
          </div>

          <div className="space-y-2">
            <input
              type="range"
              min="0.0"
              max="1.5"
              step="0.05"
              value={settings.temperature}
              onChange={e => setSettings({ ...settings, temperature: parseFloat(e.target.value) })}
              className="w-full accent-purple-500 cursor-pointer"
            />
            <div className="flex justify-between text-[10px] text-zinc-500">
              <span>0.0 (Deterministico / Codice)</span>
              <span>0.7 (Bilanciato)</span>
              <span>1.5 (Creativo)</span>
            </div>
          </div>

          <div className="space-y-1.5 pt-2 border-t border-zinc-800/60">
            <label className="text-xs font-medium text-zinc-300 flex items-center gap-1.5">
              <Sparkles className="h-3.5 w-3.5 text-purple-400" />
              Processo di Pensiero (Thinking Effort)
            </label>
            <div className="grid grid-cols-4 gap-2">
              {(['off', 'low', 'medium', 'high'] as const).map(effort => (
                <button
                  key={effort}
                  type="button"
                  onClick={() => setSettings({ ...settings, reasoning_effort: effort })}
                  className={`px-3 py-2 rounded-xl text-xs font-semibold border transition-colors cursor-pointer ${
                    settings.reasoning_effort === effort
                      ? 'bg-purple-600/20 text-purple-300 border-purple-500'
                      : 'bg-zinc-900 border-zinc-800 text-zinc-400 hover:text-zinc-200'
                  }`}
                >
                  {effort === 'off' && 'Spento'}
                  {effort === 'low' && 'Basso'}
                  {effort === 'medium' && 'Medio'}
                  {effort === 'high' && 'Profondo'}
                </button>
              ))}
            </div>
          </div>

          <div className="space-y-1.5 pt-2 border-t border-white/[0.06]">
            <label className="text-xs font-semibold text-zinc-200 flex items-center justify-between">
              <span>Finestra di Contesto (Context Window)</span>
              <span className="font-mono text-blue-300">{Math.round((settings.context_window || 51200) / 1024)}K token</span>
            </label>
            <select
              value={settings.context_window || 51200}
              onChange={e => setSettings({ ...settings, context_window: parseInt(e.target.value) })}
              className="w-full bg-[#131314] border border-white/10 rounded-xl px-3 py-2 text-xs text-zinc-200 focus:outline-none focus:border-blue-400"
            >
              <option value={16384}>16.384 token (~16K)</option>
              <option value={32768}>32.768 token (~32K)</option>
              <option value={51200}>51.200 token (~50K • Consigliato)</option>
              <option value={65536}>65.536 token (~64K)</option>
              <option value={98304}>98.304 token (~96K)</option>
              <option value={131072}>131.072 token (~128K)</option>
            </select>
          </div>

          <div className="flex items-center justify-between pt-2 border-t border-zinc-800/60">
            <div className="space-y-0.5">
              <div className="flex items-center gap-2 text-xs font-semibold text-zinc-200">
                <Globe className="h-4 w-4 text-blue-400" />
                Ricerca Web in tempo reale
              </div>
              <p className="text-[11px] text-zinc-400">Cerca informazioni web recenti prima di rispondere.</p>
            </div>
            <button
              type="button"
              onClick={() => setSettings({ ...settings, web_search: settings.web_search === 'on' ? 'off' : 'on' })}
              className={`w-12 h-6 rounded-full transition-colors relative p-0.5 cursor-pointer ${
                settings.web_search === 'on' ? 'bg-blue-600' : 'bg-zinc-800'
              }`}
            >
              <div className={`w-5 h-5 rounded-full bg-white transition-transform ${settings.web_search === 'on' ? 'translate-x-6' : 'translate-x-0'}`} />
            </button>
          </div>

          <AgentPermissionControls
            settings={settings}
            setSettings={setSettings}
            hostCaps={hostCaps}
            phoneFullAccess={phoneFullAccess}
            setPhoneFullAccess={setPhoneFullAccess}
          />

          {/* MOTORE LLM, GPU A RIPOSO & PROVIDER API */}
          <div className="pt-3 border-t border-zinc-800/60 space-y-3">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <div className="flex items-center gap-2 text-xs font-semibold text-zinc-200">
                <Server className="h-4 w-4 text-sky-400" />
                Motore Chat & Fornitori API (GPU / Strata / OpenRouter)
              </div>
              <button
                type="button"
                onClick={onUnloadGpuAll}
                className="text-[11px] px-2.5 py-1 rounded-lg bg-red-950/60 hover:bg-red-900/70 text-red-300 border border-red-500/20 cursor-pointer"
              >
                Scarica tutta la VRAM ora
              </button>
            </div>

            <div className="flex items-center justify-between gap-3 bg-[#131314] border border-white/[0.08] rounded-xl p-3">
              <div className="space-y-0.5">
                <div className="text-xs font-medium text-zinc-200">Pre-carica modello in GPU all&apos;avvio</div>
                <p className="text-[11px] text-zinc-400">
                  Consigliato <strong>Spento</strong>: all&apos;avvio OmniLocal lascia la GPU a riposo (`0 MB`) e carichi/usi solo ciò che decidi tu.
                </p>
              </div>
              <button
                type="button"
                onClick={() => onQuickToggleSetting({ autoload_on_startup: settings.autoload_on_startup === 'on' ? 'off' : 'on' })}
                className={`w-12 h-6 rounded-full transition-colors relative p-0.5 cursor-pointer shrink-0 ${
                  settings.autoload_on_startup === 'on' ? 'bg-purple-600' : 'bg-zinc-800'
                }`}
              >
                <div className={`w-5 h-5 rounded-full bg-white transition-transform ${settings.autoload_on_startup === 'on' ? 'translate-x-6' : 'translate-x-0'}`} />
              </button>
            </div>

            <div className="grid grid-cols-3 gap-2">
              {[
                { id: 'local' as const, label: 'Locale (GPU)', sub: 'GGUF su richiesta' },
                { id: 'strata' as const, label: 'Strata Locale', sub: strataInstances.length ? `${strataInstances.length} attiva` : 'Qwen4 / Custom' },
                { id: 'api' as const, label: 'API Esterna', sub: 'OpenRouter / Custom' },
              ].map(tab => (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => {
                    setSettings(prev => ({ ...prev, llm_provider: tab.id }));
                    setProviderTestMsg(null);
                  }}
                  className={`p-2.5 rounded-xl border text-left transition-all cursor-pointer ${
                    (settings.llm_provider || 'local') === tab.id ? 'bg-sky-500/15 border-sky-500/50 text-sky-200' : 'bg-[#131314] border-white/10 text-zinc-400 hover:text-zinc-200'
                  }`}
                >
                  <div className="text-xs font-semibold">{tab.label}</div>
                  <div className="text-[10px] opacity-75">{tab.sub}</div>
                </button>
              ))}
            </div>

            {(settings.llm_provider || 'local') === 'local' && (
              <div className="bg-[#131314] border border-white/[0.08] rounded-xl p-3 flex items-center justify-between gap-2 flex-wrap">
                <div className="text-xs text-zinc-300">
                  Stato GPU attuale: <strong className="text-zinc-100">{status?.active_model || 'Nessun modello carico'}</strong>
                </div>
                <button
                  type="button"
                  onClick={() => onActivateProvider('local', { unload_gpu: false })}
                  className="px-3 py-1.5 rounded-lg bg-purple-600/30 hover:bg-purple-600/50 text-purple-200 text-xs font-semibold cursor-pointer"
                >
                  Usa Locale GPU (su richiesta)
                </button>
              </div>
            )}

            {settings.llm_provider === 'strata' && (
              <div className="bg-[#131314] border border-emerald-500/25 rounded-xl p-3 space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-emerald-300">Istanze Strata rilevate automaticamente</span>
                  <button
                    type="button"
                    onClick={onFetchProvidersStatus}
                    className="text-[11px] px-2 py-1 rounded bg-zinc-800 hover:bg-zinc-700 text-zinc-300 cursor-pointer flex items-center gap-1"
                  >
                    <RefreshCw className="h-3 w-3" /> Rileva
                  </button>
                </div>
                {strataInstances.length > 0 ? (
                  <div className="space-y-1.5">
                    {strataInstances.map(inst => (
                      <div key={inst.api_url} className="flex items-center justify-between gap-2 rounded-lg bg-emerald-950/30 border border-emerald-500/25 px-3 py-2">
                        <div className="min-w-0">
                          <div className="text-xs font-semibold text-emerald-200 truncate">{inst.title} ({inst.model_id})</div>
                          <div className="text-[10px] font-mono text-zinc-400">{inst.api_url} • ctx {Math.round((inst.max_ctx || 65536) / 1024)}K</div>
                        </div>
                        <button
                          type="button"
                          onClick={() => onActivateProvider('strata', { model_id: inst.model_id, unload_gpu: true })}
                          className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold shrink-0 cursor-pointer"
                        >
                          Attiva Strata
                        </button>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-[11px] text-amber-300">
                    Nessuna istanza Strata attiva rilevata in automatico: avvia Strata oppure inserisci URL/Token qui sotto.
                  </p>
                )}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-1">
                  <input
                    type="text"
                    value={settings.strata_url || ''}
                    onChange={e => setSettings({ ...settings, strata_url: e.target.value })}
                    placeholder="URL Strata (vuoto = auto http://127.0.0.1:18500)"
                    className="bg-[#1e1f20] border border-white/10 rounded-lg px-2.5 py-1.5 text-xs text-zinc-200"
                  />
                  <input
                    type="text"
                    value={settings.strata_model || ''}
                    onChange={e => setSettings({ ...settings, strata_model: e.target.value })}
                    placeholder="Modello Strata (es. qwen4-35b-a3b-balanced)"
                    className="bg-[#1e1f20] border border-white/10 rounded-lg px-2.5 py-1.5 text-xs text-zinc-200"
                  />
                </div>
                <div className="flex gap-2 flex-wrap">
                  <button
                    type="button"
                    onClick={() => onTestProvider('strata')}
                    disabled={testingProvider}
                    className="px-3 py-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-xs text-zinc-200 cursor-pointer"
                  >
                    {testingProvider ? 'Test in corso...' : 'Testa Connessione Strata'}
                  </button>
                  <button
                    type="button"
                    onClick={() => onActivateProvider('strata', { model_id: settings.strata_model || undefined, unload_gpu: true })}
                    className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-xs font-semibold text-white cursor-pointer"
                  >
                    Salva e Usa Strata (libera VRAM OmniLocal)
                  </button>
                </div>
              </div>
            )}

            {settings.llm_provider === 'api' && (
              <div className="bg-[#131314] border border-sky-500/25 rounded-xl p-3 space-y-2.5">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  <select
                    value={settings.api_provider_preset || 'openrouter'}
                    onChange={e => {
                      const pid = e.target.value;
                      const found = providerPresets.find(p => p.id === pid);
                      setSettings(prev => ({
                        ...prev,
                        api_provider_preset: pid,
                        api_base_url: found?.base_url ?? prev.api_base_url,
                        api_model: prev.api_model || found?.sample_model || '',
                      }));
                    }}
                    className="bg-[#1e1f20] border border-white/10 rounded-lg px-2.5 py-1.5 text-xs text-zinc-200"
                  >
                    {providerPresets.map(p => (
                      <option key={p.id} value={p.id}>{p.name}</option>
                    ))}
                  </select>
                  <input
                    type="text"
                    value={settings.api_base_url || ''}
                    onChange={e => setSettings({ ...settings, api_base_url: e.target.value })}
                    placeholder="Base URL (es. https://openrouter.ai/api/v1)"
                    className="bg-[#1e1f20] border border-white/10 rounded-lg px-2.5 py-1.5 text-xs text-zinc-200 font-mono"
                  />
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  <div className="flex gap-1">
                    <input
                      type={apiShowKey ? 'text' : 'password'}
                      value={apiKeyDraft}
                      onChange={e => setApiKeyDraft(e.target.value)}
                      placeholder={settings.has_api_key === 'true' ? `Chiave salvata (${settings.api_key_masked || '••••'}) — digita per cambiare` : 'API Key (sk-or-v1-...)'}
                      className="flex-1 bg-[#1e1f20] border border-white/10 rounded-lg px-2.5 py-1.5 text-xs text-zinc-200 font-mono"
                    />
                    <button
                      type="button"
                      onClick={() => setApiShowKey(v => !v)}
                      className="px-2 py-1 rounded-lg bg-zinc-800 text-[11px] text-zinc-300 cursor-pointer"
                    >
                      {apiShowKey ? 'Nascondi' : 'Mostra'}
                    </button>
                  </div>
                  <input
                    type="text"
                    value={settings.api_model || ''}
                    onChange={e => setSettings({ ...settings, api_model: e.target.value })}
                    placeholder="ID Modello (es. qwen/qwen3-235b-a22b)"
                    className="bg-[#1e1f20] border border-white/10 rounded-lg px-2.5 py-1.5 text-xs text-zinc-200 font-mono"
                  />
                </div>

                {providerModelsList.length > 0 && (
                  <select
                    value={settings.api_model || ''}
                    onChange={e => setSettings({ ...settings, api_model: e.target.value })}
                    className="w-full bg-[#1e1f20] border border-sky-500/30 rounded-lg px-2.5 py-1.5 text-xs text-sky-200"
                  >
                    <option value="">-- Seleziona tra i {providerModelsList.length} modelli caricati --</option>
                    {providerModelsList.map(m => (
                      <option key={m.id} value={m.id}>{m.id}</option>
                    ))}
                  </select>
                )}

                <div className="flex gap-2 flex-wrap">
                  <button
                    type="button"
                    onClick={() => onTestProvider('api')}
                    disabled={testingProvider}
                    className="px-3 py-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-xs text-zinc-200 cursor-pointer"
                  >
                    {testingProvider ? 'Verifica...' : 'Testa & Carica Modelli'}
                  </button>
                  <button
                    type="button"
                    onClick={() => onActivateProvider('api', { model_id: settings.api_model, unload_gpu: true })}
                    className="px-3 py-1.5 rounded-lg bg-sky-600 hover:bg-sky-500 text-xs font-semibold text-white cursor-pointer"
                  >
                    Salva e Attiva Provider API (libera VRAM)
                  </button>
                </div>
              </div>
            )}

            {providerTestMsg && (
              <div className="text-xs px-3 py-1.5 rounded-lg bg-zinc-900 border border-white/10 text-zinc-200">{providerTestMsg}</div>
            )}
          </div>

          {/* LINGUA & VOCE AI MULTILINGUA */}
          <div className="pt-3 border-t border-zinc-800/60 space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs font-semibold text-zinc-200">
                <Volume2 className="h-4 w-4 text-purple-400" />
                Lingua & Voce AI (Edge Neural / Qwen3-TTS GPU)
              </div>
              <button
                type="button"
                onClick={() => {
                  const sampleMap: Record<string, string> = {
                    it: 'Ciao! Questa è la nuova voce neurale naturale su OmniLocal.',
                    en: 'Hello! This is the natural neural voice on OmniLocal.',
                    es: '¡Hola! Esta es la voz neuronal natural en OmniLocal.',
                    fr: 'Bonjour ! Voici la voix neuronale naturelle sur OmniLocal.',
                    de: 'Hallo! Dies ist die natürliche neuronale Stimme auf OmniLocal.',
                    pt: 'Olá! Esta é a voz neural natural no OmniLocal.',
                    zh: '你好！这是 OmniLocal 上的自然神经语音。',
                    ja: 'こんにちは！OmniLocal の自然な音声です。',
                    ko: '안녕하세요! OmniLocal의 자연스러운 음성입니다.',
                    ru: 'Привет! Это естественный нейронный голос в OmniLocal.',
                  };
                  const langCode = settings.voice_language || 'it';
                  onSpeakText('test-voice-preview', sampleMap[langCode] || sampleMap.it);
                }}
                className="text-[11px] px-2.5 py-1 rounded-lg bg-purple-600/25 hover:bg-purple-600/40 text-purple-200 cursor-pointer flex items-center gap-1"
              >
                <Volume2 className="h-3 w-3" />
                Prova voce
              </button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <select
                value={settings.voice_language || 'it'}
                onChange={e => {
                  const nextLang = e.target.value;
                  const matchingEdge = availableVoices.find(v => v.engine === 'edge' && v.lang === nextLang);
                  const keepQwen3 = (settings.tts_voice || '').startsWith('qwen3:');
                  const keepOmniQwen3 = (settings.omni_speaker || '').startsWith('qwen3:');
                  const nextVoice = keepQwen3 ? settings.tts_voice : matchingEdge?.id || settings.tts_voice;
                  const nextOmniSpk = keepOmniQwen3 ? settings.omni_speaker : matchingEdge?.id || settings.omni_speaker;
                  onQuickToggleSetting({
                    voice_language: nextLang,
                    ...(nextVoice ? { tts_voice: nextVoice } : {}),
                    ...(nextOmniSpk ? { omni_speaker: nextOmniSpk } : {}),
                  });
                }}
                className="w-full bg-[#131314] border border-white/10 rounded-xl px-3 py-2 text-xs text-zinc-200 focus:outline-none focus:border-purple-400"
              >
                {availableLanguages.map(l => (
                  <option key={l.code} value={l.code}>
                    {l.flag} {l.native} ({l.name})
                  </option>
                ))}
              </select>
              <select
                value={settings.tts_voice || 'edge:it-IT-IsabellaNeural'}
                onChange={e => {
                  const vid = e.target.value;
                  onQuickToggleSetting({ tts_voice: vid });
                  fetch(getApi(`/api/voice/warmup?voice=${encodeURIComponent(vid)}`), { method: 'POST' }).catch(() => {});
                }}
                className="w-full bg-[#131314] border border-white/10 rounded-xl px-3 py-2 text-xs text-zinc-200 focus:outline-none focus:border-purple-400"
              >
                {availableVoices
                  .filter(v => !v.lang || v.lang === 'all' || v.lang === (settings.voice_language || 'it'))
                  .map(v => (
                    <option key={v.id} value={v.id}>
                      {v.label}{v.engine === 'qwen3' ? (v.downloaded ? ' • Pronto' : ' • Scarica al 1° uso') : ''}
                    </option>
                  ))}
              </select>
            </div>
          </div>

          {/* MEMORIA PERSISTENTE GLOBALE */}
          <div className="pt-3 border-t border-zinc-800/60 space-y-3">
            <div className="flex items-center justify-between">
              <div className="space-y-0.5">
                <div className="flex items-center gap-2 text-xs font-semibold text-zinc-200">
                  <Layers className="h-4 w-4 text-purple-400" />
                  Memoria Persistente Cross-Chat & Progetti
                </div>
                <p className="text-[11px] text-zinc-400">
                  Ricorda automaticamente fatti, identità, preferenze e decisioni tra tutte le chat e tutti i progetti.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSettings({ ...settings, memory_enabled: settings.memory_enabled === 'off' ? 'on' : 'off' })}
                className={`w-12 h-6 rounded-full transition-colors relative p-0.5 cursor-pointer shrink-0 ${
                  settings.memory_enabled !== 'off' ? 'bg-purple-600' : 'bg-zinc-800'
                }`}
              >
                <div className={`w-5 h-5 rounded-full bg-white transition-transform ${settings.memory_enabled !== 'off' ? 'translate-x-6' : 'translate-x-0'}`} />
              </button>
            </div>

            <div className="bg-[#131314] border border-white/[0.08] rounded-xl p-3 space-y-2.5">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="text-[11px] font-medium text-zinc-300">
                    {loadingMemories ? 'Caricamento memoria...' : `${memories.length} ricordi • ${memorySummaries.length} sessioni`}
                  </span>
                  <span className={`text-[10px] px-1.5 py-0.5 rounded font-mono ${vectorStatus?.neural_ready ? 'bg-emerald-500/15 text-emerald-300' : 'bg-blue-500/15 text-blue-300'}`}>
                    {vectorStatus?.neural_ready ? `Vettori: ${vectorStatus.neural_model} (384d)` : 'Vettori: Ibrido Multilingua'}
                  </span>
                </div>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={onReindexProjectsMemory}
                    disabled={reindexingProjects}
                    className="text-[11px] px-2 py-1 rounded-lg bg-purple-900/50 hover:bg-purple-800/60 text-purple-200 cursor-pointer flex items-center gap-1 disabled:opacity-50"
                  >
                    <FolderGit2 className="h-3 w-3" />
                    {reindexingProjects ? 'Indicizzo...' : 'Indicizza Progetti'}
                  </button>
                  <button
                    type="button"
                    onClick={onFetchMemories}
                    className="text-[11px] px-2 py-1 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-zinc-300 cursor-pointer flex items-center gap-1"
                  >
                    <RefreshCw className="h-3 w-3" />
                    Aggiorna
                  </button>
                  {memories.length > 0 && (
                    <button
                      type="button"
                      onClick={onClearMemories}
                      className="text-[11px] px-2 py-1 rounded-lg bg-red-950/60 hover:bg-red-900/70 text-red-300 cursor-pointer flex items-center gap-1"
                    >
                      <Trash2 className="h-3 w-3" />
                      Svuota
                    </button>
                  )}
                </div>
              </div>

              <div className="flex gap-2">
                <input
                  type="text"
                  value={newMemoryText}
                  onChange={e => setNewMemoryText(e.target.value)}
                  onKeyDown={e => {
                    if (e.key === 'Enter') {
                      e.preventDefault();
                      onAddMemory();
                    }
                  }}
                  placeholder="Aggiungi un ricordo permanente (es. Mi chiamo Matteo, usa porte alte...)"
                  className="flex-1 bg-[#1e1f20] border border-white/10 rounded-lg px-2.5 py-1.5 text-xs text-zinc-200 placeholder-zinc-500 focus:outline-none focus:border-purple-400"
                />
                <button
                  type="button"
                  onClick={onAddMemory}
                  disabled={!newMemoryText.trim()}
                  className="px-3 py-1.5 rounded-lg bg-purple-600 hover:bg-purple-500 disabled:opacity-40 text-xs font-medium text-white cursor-pointer flex items-center gap-1"
                >
                  <Plus className="h-3.5 w-3.5" />
                  Salva
                </button>
              </div>

              {memories.length > 0 && (
                <div className="relative">
                  <Search className="h-3.5 w-3.5 text-zinc-500 absolute left-2.5 top-1/2 -translate-y-1/2" />
                  <input
                    type="text"
                    value={memoryFilter}
                    onChange={e => setMemoryFilter(e.target.value)}
                    placeholder="Filtra ricordi..."
                    className="w-full bg-[#1e1f20] border border-white/10 rounded-lg pl-8 pr-2.5 py-1 text-[11px] text-zinc-200 placeholder-zinc-500 focus:outline-none focus:border-purple-400"
                  />
                </div>
              )}

              <div className="max-h-48 overflow-y-auto space-y-1.5 pr-1">
                {memories
                  .filter(m => !memoryFilter.trim() || m.content.toLowerCase().includes(memoryFilter.toLowerCase()) || (m.project_name || '').toLowerCase().includes(memoryFilter.toLowerCase()))
                  .map(m => (
                    <div key={m.id} className="flex items-start justify-between gap-2 bg-[#1e1f20] border border-white/[0.06] rounded-lg px-2.5 py-1.5">
                      <div className="space-y-0.5 min-w-0">
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <span className="text-[10px] uppercase tracking-wider px-1.5 py-0.5 rounded bg-purple-500/15 text-purple-300 font-medium">{m.category}</span>
                          <span className="text-[10px] px-1.5 py-0.5 rounded bg-zinc-800 text-zinc-400">{m.project_name ? `Progetto: ${m.project_name}` : 'Globale'}</span>
                        </div>
                        <p className="text-xs text-zinc-200 break-words">{m.content}</p>
                      </div>
                      <button type="button" onClick={() => onDeleteMemory(m.id)} title="Elimina ricordo" className="p-1 text-zinc-500 hover:text-red-400 cursor-pointer shrink-0">
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  ))}
                {memories.length === 0 && (
                  <p className="text-[11px] text-zinc-500 italic py-1">
                    Nessun ricordo ancora salvato. OmniLocal memorizzerà automaticamente nomi, preferenze e decisioni dalle tue chat.
                  </p>
                )}
              </div>
            </div>
          </div>
        </div>

        {/* PULSANTE GRANDE SALVA IN BASSO */}
        <div className="pt-2">
          <button
            type="button"
            onClick={() => onSaveGlobalSettings(settings)}
            disabled={savingSettings}
            className="w-full py-3 rounded-xl bg-purple-600 hover:bg-purple-500 active:scale-98 text-white font-semibold text-sm shadow-lg transition-all flex items-center justify-center gap-2 cursor-pointer disabled:opacity-50"
          >
            <Check className="h-4 w-4" />
            <span>{savingSettings ? 'Salvataggio in corso...' : 'Salva Tutte le Impostazioni'}</span>
          </button>
        </div>
      </div>
    </div>
  );
}
