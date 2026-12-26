import React from 'react';
import {
  AlertTriangle,
  Camera,
  Check,
  CheckCircle2,
  Copy,
  Cpu,
  DatabaseBackup,
  Download,
  FolderGit2,
  Globe,
  HardDrive,
  Image as ImageIcon,
  KeyRound,
  Layers,
  Bot,
  Cloud,
  LayoutGrid,
  MessageSquare,
  Palette,
  Plus,
  Puzzle,
  QrCode,
  RefreshCw,
  Search,
  Server,
  ShieldAlert,
  ShieldCheck,
  Sliders,
  Smartphone,
  Sparkles,
  Trash2,
  Upload,
  Volume2,
  X,
  Zap,
} from 'lucide-react';
import type {
  ConversationSummaryItem,
  GlobalSettings,
  ImageModel,
  LocalEngineItem,
  MemoryItem,
  ModelItem,
  ServerStatus,
} from '../types';
import type { ClientHardwareInfo } from '../lib/webllm';
import type { ApiUrlResolver } from '../lib/api';
import { getApiToken, setApiToken } from '../lib/token';
import { AgentPermissionControls } from '../components/AgentPermissionControls';
import { PairingQr } from '../components/PairingQr';
import { PairingScan, type PairingPayload } from '../components/PairingScan';
import { VoiceManagerModal } from '../components/VoiceManagerModal';
import { ConnectionsSection } from '../components/ConnectionsSection';
import { ExtensionsPanel } from '../components/ExtensionsPanel';
import { HelpPopover } from '../components/HelpPopover';
import { useAppFactoryConsent } from '../hooks/useAppFactoryConsent';
import { useI18n } from '../lib/i18n';
import { SettingsAppearanceCard } from '../components/settings/SettingsAppearanceCard';
import { SettingsConnectionGroup } from '../components/settings/SettingsConnectionGroup';
import { SettingsModelsGroup } from '../components/settings/SettingsModelsGroup';
import { SECTION_CATEGORY, SETTINGS_GROUPS, searchSettingsSections } from '../lib/settingsRegistry';
import {
  APP_BUILD_TS,
  fetchApkVersion,
  isApkUpdateAvailable,
  isNativeApp,
  startApkDownload,
  type ApkVersionInfo,
} from '../lib/apkUpdate';
import { MeshPanel } from '../MeshPanel';
import { ModelDiscoverBar } from '../ModelDiscoverBar';
import { ProSettingsCard } from '../components/ProFeatureGate';

interface SettingsViewProps {
  initialCategory?: string;
  getApi: ApiUrlResolver;
  serverUrl: string;
  setServerUrl: (url: string) => void;
  serverOnline: boolean;
  status: ServerStatus | null;
  settings: GlobalSettings;
  setSettings: React.Dispatch<React.SetStateAction<GlobalSettings>>;
  hasUnsavedChanges?: boolean;
  saveError?: string | null;
  onDiscardUnsavedSettings?: () => void;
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
  onOpenModelHub?: () => void;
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
  localEngines: LocalEngineItem[];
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
  onActivateProvider: (
    prov: 'local' | 'strata' | 'api',
    opts?: {
      model_id?: string;
      unload_gpu?: boolean;
      api_provider_preset?: string;
      api_base_url?: string;
      strata_url?: string;
    },
  ) => void;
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

/** Registro canonico 6 gruppi + ricerca sinonimi importato da ../lib/settingsRegistry (OL-16). */

export function SettingsView(props: SettingsViewProps) {
  const {
    initialCategory,
    getApi,
    serverUrl,
    setServerUrl,
    serverOnline,
    status,
    settings,
    setSettings,
    hasUnsavedChanges = false,
    saveError = null,
    onDiscardUnsavedSettings,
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
    onOpenModelHub,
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
    localEngines,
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

  const [apiTokenDraft, setApiTokenDraft] = React.useState(getApiToken());
  const [apiTokenSaved, setApiTokenSaved] = React.useState(false);
  const [showLocalServerKey, setShowLocalServerKey] = React.useState(false);
  // Pannello provider visualizzato: cambiarlo NON cambia il provider attivo (serve solo a configurare le API in parallelo).
  const [providerPanel, setProviderPanel] = React.useState<'local' | 'strata' | 'api'>(() => ((settings.llm_provider as any) || 'local'));
  React.useEffect(() => {
    if (settings.llm_provider) setProviderPanel(settings.llm_provider as any);
  }, [settings.llm_provider]);

  // --- Sottomenu Impostazioni stile Unsloth (raggruppati per ambito, vista singola pulita) ---
  const { L } = useI18n();
  const hasPro = (mod: string) => (status?.pro ? Boolean(status.pro.modules?.[mod]) : true);
  const [allowAppFactory, setAllowAppFactory] = useAppFactoryConsent();
  type SettingsSubmenuId =
    | 'aspetto'
    | 'sistema'
    | 'chat'
    | 'voce'
    | 'api'
    | 'remoto'
    | 'integrazioni'
    | 'agenti'
    | 'estensioni'
    | 'modelli'
    | 'llama'
    | 'media'
    | 'memoria'
    | 'appfactory'
    | 'backup';

  interface SettingsSubmenuSpec {
    id: SettingsSubmenuId;
    group: 'Generali' | 'Connessioni' | 'Modelli e motori' | 'Dati e accesso';
    label: string;
    subtitle: string;
    icon: React.ComponentType<{ className?: string }>;
    sections: string[];
  }

  const SUBMENUS: SettingsSubmenuSpec[] = [
    { id: 'aspetto', group: 'Generali', label: L('Aspetto', 'Appearance'), subtitle: L('Tema chiaro/scuro, palette colori, sfondo Home e lingua.', 'Light/dark theme, color palettes, Home banner and language.'), icon: Palette, sections: ['sec-aspetto'] },
    { id: 'sistema', group: 'Generali', label: L('Sistema', 'System'), subtitle: L('Hardware GPU/CPU, architettura ibrida e aggiornamenti APK Android.', 'GPU/CPU hardware, hybrid architecture and Android APK updates.'), icon: Cpu, sections: ['sec-hardware', 'sec-ibrido', 'sec-apk'] },
    { id: 'chat', group: 'Generali', label: 'Chat', subtitle: L('Temperatura, lunghezza risposte, finestra di contesto e ricerca web.', 'Temperature, response length, context window and web search.'), icon: MessageSquare, sections: ['sec-inferenza'] },
    { id: 'voce', group: 'Generali', label: L('Voce', 'Voice'), subtitle: L('Microfono, dettatura, sintesi vocale TTS e gestione voci.', 'Microphone, dictation, local TTS synthesis and voice manager.'), icon: Volume2, sections: ['sec-voce'] },
    { id: 'api', group: 'Connessioni', label: L('API e Provider', 'API & Providers'), subtitle: L('Motore locale llama.cpp, server locali OpenAI-compatibili e API cloud.', 'Built-in llama.cpp engine, local OpenAI-compatible servers and cloud APIs.'), icon: Cloud, sections: ['sec-provider'] },
    { id: 'remoto', group: 'Connessioni', label: L('Remoto e LAN', 'Remote & LAN'), subtitle: L('Endpoint PC, Tailscale, LAN, Token API e QR pairing.', 'PC endpoint, Tailscale, LAN, API Token and QR pairing.'), icon: Globe, sections: ['sec-server'] },
    { id: 'integrazioni', group: 'Connessioni', label: L('Connessioni', 'Connections'), subtitle: L('Account e calendario, Email, Salute & Fitness, Server MCP e GPU Mesh.', 'Accounts & calendar, Email, Health & Fitness, MCP Servers and GPU Mesh.'), icon: Layers, sections: ['sec-connessioni', 'sec-mesh'] },
    { id: 'agenti', group: 'Connessioni', label: L('Agenti', 'Agents'), subtitle: L('Permessi agente PC, supervisione task autonomi e computer-use.', 'PC agent permissions, autonomous task supervision and computer-use.'), icon: Bot, sections: ['sec-agent'] },
    { id: 'estensioni', group: 'Connessioni', label: L('Plugin & Skills', 'Plugins & Skills'), subtitle: L('Plugin bundle, skill SKILL.md progressive, regole AGENTS.md e hooks.', 'Modular plugin bundles, progressive SKILL.md skills, AGENTS.md rules and hooks.'), icon: Puzzle, sections: ['sec-extensions'] },
    { id: 'modelli', group: 'Modelli e motori', label: L('Modelli locali', 'Local Models'), subtitle: L('Modelli chat e immagini predefiniti, WebGPU on-device e scansione dischi.', 'Default chat & image models, on-device WebGPU and disk scan.'), icon: HardDrive, sections: ['sec-modelli', 'sec-ondevice', 'sec-discovery'] },
    { id: 'llama', group: 'Modelli e motori', label: L('Motore llama.cpp', 'llama.cpp Engine'), subtitle: L('Bootstrapper binario, Flash Attention, KV cache e PLE/MTP.', 'Binary bootstrapper, Flash Attention, KV cache and PLE/MTP.'), icon: Zap, sections: ['sec-llama'] },
    { id: 'media', group: 'Modelli e motori', label: L('Motore Media', 'Media Engine'), subtitle: L('Runtime Diffusers e PyTorch CUDA per Studio Immagini.', 'Diffusers & PyTorch CUDA runtime for Image Studio.'), icon: ImageIcon, sections: ['sec-media'] },
    { id: 'memoria', group: 'Dati e accesso', label: L('Memoria', 'Memory'), subtitle: L('Memoria persistente globale, embeddings locali e indicizzazione progetti.', 'Persistent global memory, local embeddings and project indexing.'), icon: Sparkles, sections: ['sec-memoria'] },
    { id: 'appfactory', group: 'Dati e accesso', label: L('App Factory', 'App Factory'), subtitle: L('Consenso e confini di sicurezza delle app web generate.', 'Consent and security boundaries for generated web apps.'), icon: ShieldAlert, sections: ['sec-appfactory'] },
    { id: 'backup', group: 'Dati e accesso', label: L('Backup e archivio', 'Backup & Archive'), subtitle: L('Esportazione e ripristino archivio .zip di database e configurazione.', 'Export and restore .zip archive of database and configuration.'), icon: DatabaseBackup, sections: ['sec-backup'] },
  ];

  const mapInitialToSubmenu = (cat?: string): SettingsSubmenuId => {
    if (!cat || cat === 'tutto') return 'aspetto';
    if (cat === 'connessione') return 'remoto';
    if (cat === 'dati_permessi') return 'memoria';
    if (cat === 'avanzate') return 'sistema';
    if (SUBMENUS.some(m => m.id === cat)) return cat as SettingsSubmenuId;
    return 'aspetto';
  };

  const [settingsQuery, setSettingsQuery] = React.useState('');
  const matchedSections = React.useMemo(() => searchSettingsSections(settingsQuery), [settingsQuery]);
  const [activeSubmenu, setActiveSubmenu] = React.useState<SettingsSubmenuId>(() => mapInitialToSubmenu(initialCategory));
  React.useEffect(() => {
    if (initialCategory) setActiveSubmenu(mapInitialToSubmenu(initialCategory));
  }, [initialCategory]);

  const currentSubmenu = SUBMENUS.find(m => m.id === activeSubmenu) || SUBMENUS[0];
  const scrollToSettingsSection = React.useCallback((sectionId: string) => {
    const owner = SUBMENUS.find(m => m.sections.includes(sectionId));
    if (owner) setActiveSubmenu(owner.id);
    setSettingsQuery('');
    window.setTimeout(() => {
      document.getElementById(sectionId)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    }, 60);
  }, []);

  React.useEffect(() => {
    const w = window as any;
    const pending = w.__omniLocalPendingSettingsSection;
    if (typeof pending === 'string' && pending) {
      delete w.__omniLocalPendingSettingsSection;
      scrollToSettingsSection(pending);
    }
    const onJump = (ev: Event) => {
      const secId = (ev as CustomEvent)?.detail?.sectionId;
      if (typeof secId === 'string' && secId) {
        delete w.__omniLocalPendingSettingsSection;
        scrollToSettingsSection(secId);
      }
    };
    window.addEventListener('omnilocal-settings-section', onJump);
    return () => window.removeEventListener('omnilocal-settings-section', onJump);
  }, [scrollToSettingsSection]);
  const showSec = (secId: string) => currentSubmenu.sections.includes(secId);
  const groupedSubmenus: Array<{ group: SettingsSubmenuSpec['group']; items: SettingsSubmenuSpec[] }> = [
    { group: 'Generali', items: SUBMENUS.filter(m => m.group === 'Generali') },
    { group: 'Connessioni', items: SUBMENUS.filter(m => m.group === 'Connessioni') },
    { group: 'Modelli e motori', items: SUBMENUS.filter(m => m.group === 'Modelli e motori') },
    { group: 'Dati e accesso', items: SUBMENUS.filter(m => m.group === 'Dati e accesso') },
  ];
  void SETTINGS_GROUPS;
  void SECTION_CATEGORY;
  void LayoutGrid;
  void ShieldCheck;
  void Sliders;

  // --- pairing QR (mostra/scansiona) ---
  const [showPairingQr, setShowPairingQr] = React.useState(false);
  const [showPairingScan, setShowPairingScan] = React.useState(false);
  const [voiceManagerOpen, setVoiceManagerOpen] = React.useState(false);
  const [pairingMsg, setPairingMsg] = React.useState<string | null>(null);

  // --- backup & ripristino ---
  const [backupBusy, setBackupBusy] = React.useState<'idle' | 'exporting' | 'restoring'>('idle');
  const [backupMsg, setBackupMsg] = React.useState<{ kind: 'ok' | 'bad'; text: string } | null>(null);

  // Stato aggiornamento APK (banner automatico + card in questa sezione)
  const [apkInfo, setApkInfo] = React.useState<ApkVersionInfo | null>(null);
  const [apkChecking, setApkChecking] = React.useState(false);
  const checkApkVersion = React.useCallback(async () => {
    setApkChecking(true);
    const info = await fetchApkVersion();
    setApkInfo(info);
    setApkChecking(false);
  }, []);
  React.useEffect(() => {
    void checkApkVersion();
    const t = setInterval(checkApkVersion, 30 * 60 * 1000);
    return () => clearInterval(t);
  }, [checkApkVersion]);
  const backupFileInputRef = React.useRef<HTMLInputElement>(null);

  const handleExportBackup = async () => {
    setBackupBusy('exporting');
    setBackupMsg(null);
    try {
      const res = await fetch(getApi('/api/backup/export'));
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `omnilocal-backup-${new Date().toISOString().slice(0, 19).replace(/[:T]/g, '')}.zip`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      setBackupMsg({ kind: 'ok', text: '✓ Backup esportato.' });
    } catch (e) {
      setBackupMsg({ kind: 'bad', text: `✗ Export fallito: ${e instanceof Error ? e.message : String(e)}` });
    } finally {
      setBackupBusy('idle');
    }
  };

  const handleRestoreBackup = async (file: File) => {
    const ok = window.confirm(
      'Ripristinare il database da questo backup?\n\nLe conversazioni attuali verranno sostituite. Un backup di sicurezza (.bak) del database attuale viene creato automaticamente.'
    );
    if (!ok) return;
    setBackupBusy('restoring');
    setBackupMsg(null);
    try {
      const res = await fetch(getApi('/api/backup/restore'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/zip' },
        body: file,
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data?.detail || `HTTP ${res.status}`);
      setBackupMsg({
        kind: 'ok',
        text: data?.restored_config
          ? '✓ Ripristino completo. Configurazione ripristinata: aggiorna il token API se cambiato e ricarica la pagina.'
          : '✓ Ripristino completo.',
      });
    } catch (e) {
      setBackupMsg({ kind: 'bad', text: `✗ Ripristino fallito: ${e instanceof Error ? e.message : String(e)}` });
    } finally {
      setBackupBusy('idle');
    }
  };

  // --- test connessione server + token (sezione Token API) ---
  const [connTest, setConnTest] = React.useState<{
    state: 'idle' | 'testing' | 'ok' | 'bad-token' | 'unreachable';
    msg: string;
  }>({ state: 'idle', msg: '' });
  const runConnectionTest = async () => {
    setConnTest({ state: 'testing', msg: '' });
    const base = (serverUrl || '').replace(/\/+$/, '');
    if (!base) {
      setConnTest({ state: 'unreachable', msg: 'URL del server non configurato.' });
      return;
    }
    try {
      const st = await fetch(`${base}/api/status`, { cache: 'no-store' });
      if (!st.ok) {
        setConnTest({ state: 'unreachable', msg: `Il server ha risposto con stato inatteso (${st.status}).` });
        return;
      }
    } catch {
      setConnTest({ state: 'unreachable', msg: 'Server non raggiungibile: controlla URL, rete o che il server sia avviato.' });
      return;
    }
    // Il wrapper fetch allega il token salvato; qui testiamo esplicitamente il
    // draft (quello che l'utente sta per salvare) con fallback al token salvato.
    const tokenToTest = apiTokenDraft.trim() || getApiToken();
    if (!tokenToTest) {
      setConnTest({ state: 'ok', msg: 'Server raggiungibile e senza token: le API rispondono liberamente (valido solo in locale o LAN fidata).' });
      return;
    }
    try {
      const pr = await fetch(`${base}/api/conversations`, {
        cache: 'no-store',
        headers: { 'X-OmniLocal-Token': tokenToTest },
      });
      if (pr.status === 401) {
        setConnTest({ state: 'bad-token', msg: 'Server raggiungibile ma il token NON è valido (401). Verifica il campo "api_token" in backend/config.json del server.' });
        return;
      }
      if (!pr.ok) {
        setConnTest({ state: 'bad-token', msg: `Token inviato ma il server ha risposto ${pr.status}.` });
        return;
      }
      setConnTest({ state: 'ok', msg: 'Connessione OK: server raggiungibile e token valido.' });
    } catch {
      setConnTest({ state: 'unreachable', msg: 'Server raggiungibile ma la richiesta autenticata è fallita.' });
    }
  };


  return (
    <div className="ol-settings-root flex-1 min-h-0 flex flex-col md:flex-row overflow-hidden bg-[#FBFAF7]">
      {/* SIDEBAR SOTTOMENU IMPOSTAZIONI (STILE UNSLOTH) */}
      <aside className="hidden md:flex flex-col w-64 shrink-0 border-r border-[#ECE9E2] bg-[#F3F1EA] overflow-y-auto p-4 space-y-4">
        <div className="space-y-3">
          <h2 className="text-lg font-semibold tracking-tight text-zinc-900 px-1">{L('Impostazioni', 'Settings')}</h2>
          <div className="relative">
            <div className="flex items-center gap-2 rounded-full border border-[#ECE9E2] bg-white px-3 py-2">
              <Search className="h-3.5 w-3.5 text-zinc-500 shrink-0" />
              <input
                value={settingsQuery}
                onChange={e => setSettingsQuery(e.target.value)}
                placeholder={L('Cerca', 'Search')}
                aria-label={L('Cerca nelle impostazioni', 'Search settings')}
                className="w-full bg-transparent border-0 text-xs text-zinc-900 placeholder-zinc-400 outline-none"
              />
              {settingsQuery && (
                <button
                  type="button"
                  onClick={() => setSettingsQuery('')}
                  className="text-zinc-400 hover:text-zinc-700 cursor-pointer shrink-0"
                  aria-label="Svuota ricerca"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
            {settingsQuery.trim() && (
              <div className="absolute z-30 left-0 right-0 mt-1.5 rounded-xl border border-[#ECE9E2] bg-white shadow-xl overflow-hidden max-h-72 overflow-y-auto">
                {matchedSections.length === 0 ? (
                  <div className="px-3 py-2.5 text-xs text-zinc-500">Nessun risultato per &quot;{settingsQuery}&quot;</div>
                ) : (
                  matchedSections.map(sec => (
                    <button
                      key={sec.id}
                      type="button"
                      onClick={() => scrollToSettingsSection(sec.id)}
                      className="w-full text-left px-3 py-2 text-xs text-zinc-800 hover:bg-[#F3F1EA] cursor-pointer border-b border-[#F3F1EA] last:border-b-0"
                    >
                      {sec.label}
                    </button>
                  ))
                )}
              </div>
            )}
          </div>
        </div>

        <nav aria-label="Sottomenu impostazioni" className="space-y-4 pb-6">
          {groupedSubmenus.map(grp => (
            <div key={grp.group} className="space-y-0.5">
              <div className="px-2.5 pt-1.5 pb-1 text-[11px] font-medium text-zinc-500">
                {grp.group === 'Generali'
                  ? L('Generali', 'General')
                  : grp.group === 'Connessioni'
                    ? L('Connessioni', 'Connections')
                    : grp.group === 'Modelli e motori'
                      ? L('Modelli e motori', 'Models & Engines')
                      : L('Dati e accesso', 'Data & Access')}
              </div>
              {grp.items.map(item => {
                const Icon = item.icon;
                const active = activeSubmenu === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setActiveSubmenu(item.id)}
                    aria-current={active ? 'page' : undefined}
                    className={`w-full flex items-center gap-2.5 px-3 py-2 rounded-xl text-[13px] transition-colors cursor-pointer text-left ${
                      active
                        ? 'ol-nav-active'
                        : 'text-zinc-700 hover:text-zinc-900 hover:bg-[#ECE9E2]/60'
                    }`}
                  >
                    <Icon className="h-4 w-4 shrink-0" />
                    <span className="truncate">{item.label}</span>
                  </button>
                );
              })}
            </div>
          ))}
        </nav>
      </aside>

      {/* PANNELLO DESTRO PULITO (CONTENUTO DEL SOTTOMENU ATTIVO) */}
      <div className="flex-1 min-w-0 overflow-y-auto px-4 sm:px-8 py-5 pb-28 safe-bottom-padding">
        <div className="max-w-3xl mx-auto space-y-5">
          {/* Navigazione mobile compatta (< md) */}
          <div className="md:hidden space-y-2.5">
            <div className="flex items-center gap-2 rounded-full border border-[#ECE9E2] bg-white px-3.5 py-2">
              <Search className="h-4 w-4 text-zinc-500 shrink-0" />
              <input
                value={settingsQuery}
                onChange={e => setSettingsQuery(e.target.value)}
                placeholder="Cerca nelle impostazioni..."
                className="w-full bg-transparent border-0 text-xs text-zinc-900 placeholder-zinc-400 outline-none"
              />
              {settingsQuery && (
                <button type="button" onClick={() => setSettingsQuery('')} className="text-zinc-400 cursor-pointer">
                  <X className="h-4 w-4" />
                </button>
              )}
            </div>
            {settingsQuery.trim() && (
              <div className="rounded-xl border border-[#ECE9E2] bg-white shadow-lg overflow-hidden">
                {matchedSections.length === 0 ? (
                  <div className="px-3 py-2 text-xs text-zinc-500">Nessun risultato</div>
                ) : (
                  matchedSections.map(sec => (
                    <button
                      key={sec.id}
                      type="button"
                      onClick={() => scrollToSettingsSection(sec.id)}
                      className="w-full text-left px-3 py-2 text-xs text-zinc-800 hover:bg-[#F3F1EA] border-b border-[#F3F1EA] last:border-b-0"
                    >
                      {sec.label}
                    </button>
                  ))
                )}
              </div>
            )}
            <div className="flex gap-1.5 overflow-x-auto pb-1">
              {SUBMENUS.map(item => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setActiveSubmenu(item.id)}
                  className={`px-3 py-1.5 rounded-full text-xs whitespace-nowrap transition-colors cursor-pointer shrink-0 border ${
                    activeSubmenu === item.id
                      ? 'ol-nav-active border-[var(--ol-accent)]'
                      : 'bg-white border-[#ECE9E2] text-zinc-700'
                  }`}
                >
                  {item.label}
                </button>
              ))}
            </div>
          </div>

          {/* Intestazione della sotto-sezione attiva + Salva/Annulla */}
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[#ECE9E2] pb-4">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-xl sm:text-2xl font-semibold tracking-tight text-zinc-900">
                  {currentSubmenu.label}
                </h3>
                {hasUnsavedChanges && (
                  <span className="inline-flex items-center rounded-full bg-amber-100 dark:bg-amber-950/70 border border-amber-300 dark:border-amber-600/50 px-2.5 py-0.5 text-[11px] font-medium text-amber-900 dark:text-amber-100">
                    {L('Modifiche non salvate', 'Unsaved changes')}
                  </span>
                )}
              </div>
              <p className="text-xs sm:text-sm text-zinc-500 mt-1">{currentSubmenu.subtitle}</p>
            </div>
            <div className="flex items-center gap-2 shrink-0 flex-wrap">
              {hasUnsavedChanges && onDiscardUnsavedSettings && (
                <button
                  type="button"
                  onClick={onDiscardUnsavedSettings}
                  disabled={savingSettings}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-white dark:bg-amber-950/60 border border-amber-300 dark:border-amber-500/50 hover:bg-amber-50 dark:hover:bg-amber-900/50 text-amber-900 dark:text-amber-200 text-xs font-medium cursor-pointer disabled:opacity-50"
                >
                  <X className="h-3.5 w-3.5" /> {L('Annulla', 'Discard')}
                </button>
              )}
              <button
                type="button"
                onClick={() => onSaveGlobalSettings(settings)}
                disabled={savingSettings}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl ol-btn-primary text-xs font-semibold cursor-pointer disabled:opacity-50"
              >
                <Check className="h-4 w-4" />
                <span>{savingSettings ? L('Salvataggio...', 'Saving...') : L('Salva modifiche', 'Save changes')}</span>
              </button>
            </div>
          </div>

          {saveError && (
            <div role="alert" className="rounded-2xl border border-red-300 bg-red-50 dark:bg-red-950/70 px-3.5 py-2.5 text-xs text-red-900 dark:text-red-100 flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0 text-red-600" />
              <span>{saveError}</span>
            </div>
          )}

          {/* CONTENUTO MIRATO DEL SOTTOMENU */}
          {showSec('sec-aspetto') && <SettingsAppearanceCard />}

          {showSec('sec-server') && (
            <SettingsConnectionGroup>
        {/* CARD 4: CONNESSIONE SERVER */}
        <div id="sec-server" className="space-y-3 p-4 rounded-3xl bg-white border border-[#ECE9E2] shadow-[0_1px_2px_rgba(16,16,16,0.04)] scroll-mt-6">
          <div className="flex items-center justify-between">
            <label className="text-xs font-semibold text-zinc-800 flex items-center gap-2">
              <Server className="h-4 w-4 text-emerald-700" />
              Indirizzo Endpoint Server PC (Tailscale VPN / Wi-Fi)
            </label>
            <span
              className={`text-[10px] px-2 py-0.5 rounded-full font-semibold ${
                serverOnline ? 'bg-emerald-500/10 text-emerald-700 border border-emerald-500/20' : 'bg-red-500/10 text-red-700 border border-red-500/20'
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
              className="flex-1 bg-white border border-[#ECE9E2] rounded-xl px-3 py-2 text-xs text-zinc-800 font-mono outline-none focus:border-blue-600"
            />
            <button
              type="button"
              onClick={() => onAutoDetectServer(serverUrl)}
              className="px-3 py-2 rounded-xl bg-[#2563EB] hover:bg-blue-700 text-xs text-white font-semibold cursor-pointer shrink-0"
            >
              Testa
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2 pt-1">
            {status?.tailscale_ip && (
              <button
                type="button"
                onClick={() => onAutoDetectServer(`http://${status.tailscale_ip}:8000`)}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-50/80 dark:bg-blue-950/60 hover:bg-blue-100/80 dark:hover:bg-blue-900/60 border border-blue-600/30 dark:border-blue-400/40 text-blue-700 dark:text-blue-200 text-xs font-medium transition-colors cursor-pointer"
              >
                <Globe className="h-3.5 w-3.5 text-blue-700 dark:text-blue-300" />
                <span>🌐 Usa Tailscale ({status.tailscale_ip})</span>
              </button>
            )}
            {status?.lan_ip && (
              <button
                type="button"
                onClick={() => onAutoDetectServer(`http://${status.lan_ip}:8000`)}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white hover:bg-[#F3F1EA] border border-[#ECE9E2] text-zinc-700 text-xs font-medium transition-colors cursor-pointer"
              >
                <Server className="h-3.5 w-3.5 text-zinc-600" />
                <span>🏠 Usa LAN ({status.lan_ip})</span>
              </button>
            )}
            <button
              type="button"
              onClick={() => onAutoDetectServer()}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white hover:bg-[#F3F1EA] border border-[#ECE9E2] text-zinc-700 text-xs font-medium transition-colors cursor-pointer"
            >
              <RefreshCw className="h-3.5 w-3.5 text-amber-700" />
              <span>⚡ Auto-Detect</span>
            </button>
            <button
              type="button"
              onClick={() => setShowPairingQr(true)}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white hover:bg-[#F3F1EA] border border-[#ECE9E2] text-zinc-700 text-xs font-medium transition-colors cursor-pointer"
              title="Mostra un QR con indirizzo e token da scansionare con il telefono"
            >
              <QrCode className="h-3.5 w-3.5 text-blue-700" />
              <span>QR pairing</span>
            </button>
            <button
              type="button"
              onClick={() => setShowPairingScan(true)}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white hover:bg-[#F3F1EA] border border-[#ECE9E2] text-zinc-700 text-xs font-medium transition-colors cursor-pointer"
              title="Scansiona il QR mostrato sul PC per configurare questo dispositivo"
            >
              <Camera className="h-3.5 w-3.5 text-emerald-700" />
              <span>Scansiona QR</span>
            </button>
            {pairingMsg && (
              <span className="text-[11px] text-emerald-700 font-semibold">{pairingMsg}</span>
            )}
          </div>

          <div className="pt-3 border-t border-[#ECE9E2] space-y-1.5">
            <label className="text-[11px] font-semibold text-zinc-700 flex items-center gap-1.5">
              <KeyRound className="h-3.5 w-3.5 text-amber-700" />
              Token API (opzionale — richiesto se il server ha un token configurato)
            </label>
            <div className="flex flex-wrap gap-2">
              <input
                type="password"
                value={apiTokenDraft}
                onChange={e => { setApiTokenDraft(e.target.value); setApiTokenSaved(false); }}
                placeholder="Incolla qui il token del server PC"
                autoComplete="off"
                className="flex-1 min-w-[150px] bg-white border border-[#ECE9E2] rounded-xl px-3 py-2 text-xs text-zinc-800 font-mono outline-none focus:border-blue-600"
              />
              <button
                type="button"
                onClick={() => { setApiToken(apiTokenDraft); setApiTokenSaved(true); }}
                className="px-3 py-2 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-xs text-white font-semibold cursor-pointer shrink-0"
              >
                Salva
              </button>
              <button
                type="button"
                onClick={runConnectionTest}
                disabled={connTest.state === 'testing'}
                className="px-3 py-2 rounded-xl bg-white hover:bg-[#F3F1EA] border border-[#ECE9E2] text-xs text-zinc-700 font-semibold cursor-pointer shrink-0 disabled:opacity-50 flex items-center gap-1.5"
                title="Verifica che il server risponda e che il token (quello sopra, o quello salvato) sia accettato"
              >
                <Zap className="h-3.5 w-3.5 text-amber-700" />
                {connTest.state === 'testing' ? 'Test in corso...' : 'Test connessione'}
              </button>
            </div>
            {connTest.state !== 'idle' && connTest.state !== 'testing' && (
              <div
                className={`text-[11px] px-3 py-2 rounded-lg border ${
                  connTest.state === 'ok'
                    ? 'bg-emerald-50 border-emerald-500/30 text-emerald-800'
                    : connTest.state === 'bad-token'
                      ? 'bg-red-50 border-red-500/30 text-red-800'
                      : 'bg-amber-50 border-amber-500/30 text-amber-800'
                }`}
              >
                {connTest.msg}
              </div>
            )}
            <p className="text-[10px] text-zinc-500">
              {apiTokenSaved
                ? '✓ Token salvato su questo dispositivo: verrà inviato come header X-OmniLocal-Token alle API.'
                : 'Il token resta solo su questo dispositivo. Senza token il server deve essere esposto in locale (127.0.0.1) o su LAN fidata.'}
            </p>
          </div>
        </div>
            </SettingsConnectionGroup>
          )}

          {showSec('sec-connessioni') && (
            hasPro('integrations') ? (
            <div id="sec-connessioni" className="space-y-4 scroll-mt-6">
        {/* CONNESSIONI: EMAIL IMAP/SMTP, SAMSUNG HEALTH & SERVER MCP */}
        <ConnectionsSection getApi={getApi} />
        {/* IMPOSTAZIONE MCP LAZY SCHEMAS */}
        <div className="rounded-3xl border border-[#ECE9E2] bg-white p-4 flex flex-wrap items-center justify-between gap-3 shadow-[0_1px_2px_rgba(16,16,16,0.04)]">
          <div className="space-y-0.5 min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <div className="text-xs font-semibold text-zinc-900">Caricamento Lazy degli schemi MCP</div>
              <HelpPopover
                title="Cos'è il Caricamento Lazy MCP"
                summary="Se colleghi server MCP con molti strumenti (20–50 tool), inviare tutti gli schemi JSON ad ogni turno spreca migliaia di token sui modelli locali."
                steps={[
                  'In modalità Automatico (> 6 tool), OmniLocal manda al modello solo un elenco compatto di 1 riga per tool.',
                  'Quando il modello decide di usarne uno, legge lo schema esatto solo di quel tool (mcp_get_tool_schema) e poi lo esegue (mcp_call_tool).',
                  'Risultato: risposte più veloci, meno errori e molto più contesto libero.',
                ]}
              />
            </div>
            <p className="text-[11px] text-zinc-600">
              Con molti tool MCP, passa al modello solo un indice compatto + meta-tool on-demand per risparmiare migliaia di token di contesto.
            </p>
          </div>
          <select
            value={settings.mcp_lazy_tools || 'auto'}
            onChange={e => setSettings({ ...settings, mcp_lazy_tools: e.target.value as 'auto' | 'on' | 'off' })}
            aria-label="Modalità schemi MCP lazy"
            className="h-9 rounded-full border border-[#ECE9E2] bg-[#FBFAF7] px-3 text-xs font-medium text-zinc-800 outline-none cursor-pointer"
          >
            <option value="auto">Automatico (&gt; 6 tool MCP)</option>
            <option value="on">Sempre Lazy (massimo risparmio)</option>
            <option value="off">Schemi completi (legacy)</option>
          </select>
        </div>
        {/* CARD COMMUNITY GPU MESH */}
        <div id="sec-mesh" className="scroll-mt-6">
          <MeshPanel getApi={getApi} />
        </div>
            </div>
            ) : (
              <div className="space-y-4">
                <ProSettingsCard
                  id="sec-connessioni"
                  title={L('Hub Connessioni: Email, Google, Salute & MCP', 'Connections Hub: Email, Google, Health & MCP')}
                  description={L(
                    'Collega account IMAP/SMTP, Google Calendar/Gmail, Samsung Health / Health Connect e server MCP esterni.',
                    'Connect IMAP/SMTP email, Google Calendar/Gmail, Samsung Health / Health Connect and external MCP servers.',
                  )}
                />
                <ProSettingsCard
                  id="sec-mesh"
                  title={L('GPU Mesh & Worker Remoti', 'GPU Mesh & Remote Workers')}
                  description={L(
                    'Collega più nodi GPU sulla rete privata o community relay con bilancio risorse e identità Ed25519.',
                    'Connect multiple GPU nodes over private network or community relay with Ed25519 identity.',
                  )}
                />
              </div>
            )
          )}

          {showSec('sec-extensions') && (
            hasPro('extensions') ? (
              <ExtensionsPanel getApi={getApi} />
            ) : (
              <ProSettingsCard
                id="sec-extensions"
                title={L('Plugin, Skills (SKILL.md), Regole AGENTS.md e Hooks', 'Plugins, Skills (SKILL.md), AGENTS.md Rules & Hooks')}
                description={L(
                  'Gestisci plugin modulari, skill riutilizzabili, regole workspace e hook pre/post tool.',
                  'Manage modular plugins, reusable skills, workspace rules and pre/post tool hooks.',
                )}
              />
            )
          )}

          {showSec('sec-apk') && (
            <div className="space-y-4">
        {/* APPLE STUDIO HARDWARE & NEURAL ENGINE MONITOR */}
        <div id="sec-hardware" className="rounded-3xl border border-[#ECE9E2] bg-white p-5 space-y-4 shadow-[0_1px_2px_rgba(16,16,16,0.04)] scroll-mt-6">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#ECE9E2] pb-3">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-purple-500/10 text-blue-700 border border-blue-600/20 shadow-inner">
                {deviceTarget === 'device' ? <Smartphone className="h-5 w-5 text-blue-700" /> : <Cpu className="h-5 w-5" />}
              </div>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="text-sm font-semibold text-zinc-900">
                    {deviceTarget === 'device' ? `Acceleratore On-Device • ${clientDevice.name}` : 'Acceleratore Neurale & Compute Engine'}
                  </h3>
                  <span
                    className={`px-2 py-0.5 rounded-full text-[10px] font-mono font-medium border flex items-center gap-1 ${
                      deviceTarget === 'device'
                        ? 'bg-blue-500/10 text-blue-700 border-blue-500/20'
                        : 'bg-emerald-500/10 text-emerald-700 border-emerald-500/20'
                    }`}
                  >
                    <span className={`h-1.5 w-1.5 rounded-full ${deviceTarget === 'device' ? 'bg-blue-600' : 'bg-emerald-600'} animate-pulse`} />
                    {deviceTarget === 'device' ? clientDevice.tag : 'Accelerazione Server'}
                  </span>
                </div>
                <p className="text-[11px] text-zinc-600">
                  {deviceTarget === 'device'
                    ? `${clientDevice.name} • ${clientDevice.npu} • ~${phoneRam.totalRamGb} GB RAM Totale`
                    : `${serverGpuName} • ${serverGpuVram}`}
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="flex items-center gap-1 bg-[#FBFAF7] p-1 rounded-xl border border-[#ECE9E2]">
                <button
                  type="button"
                  onClick={() => {
                    setDeviceTarget('device');
                    if (deviceModels.length > 0) setSelectedModel(deviceModels[0].id);
                  }}
                  className={`px-2.5 py-1 rounded-lg text-xs font-semibold transition-all cursor-pointer ${
                    deviceTarget === 'device' ? 'bg-blue-600 text-white shadow-sm' : 'text-zinc-600 hover:text-zinc-800'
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
                    deviceTarget === 'server' ? 'bg-[#2563EB] text-white shadow-sm' : 'text-zinc-600 hover:text-zinc-800'
                  }`}
                >
                  🖥️ {serverGpuName}
                </button>
              </div>

              <button
                type="button"
                onClick={onFetchModels}
                className="px-2.5 py-1.5 rounded-lg bg-[#F3F1EA] hover:bg-[#ECE9E2] text-zinc-700 text-xs font-medium flex items-center gap-1.5 transition-colors"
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
                  className="px-2.5 py-1.5 rounded-lg bg-red-50/80 hover:bg-red-50/80 border border-red-500/30 text-red-700 text-xs font-medium transition-colors"
                  title="Scarica il modello dalla VRAM per liberare tutta la memoria"
                >
                  Libera VRAM
                </button>
              )}
            </div>
          </div>

          <div className="grid grid-cols-1 min-[480px]:grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.05] space-y-1.5">
              <div className="flex items-center justify-between text-[11px] text-zinc-600">
                <span>{deviceTarget === 'device' ? 'RAM Dispositivo' : 'VRAM Allocata'}</span>
                <span className={`font-mono font-semibold ${deviceTarget === 'device' ? 'text-blue-700' : 'text-blue-700'}`}>
                  {deviceTarget === 'device'
                    ? `${phoneRam.totalUsedGb} / ${phoneRam.totalRamGb} GB`
                    : `${gpuTelemetry?.vram_used_mb ? (gpuTelemetry.vram_used_mb / 1024).toFixed(1) : '0'} / ${status?.gpu?.memory_total_mb ? (status.gpu.memory_total_mb / 1024).toFixed(0) : '32'} GB`}
                </span>
              </div>
              <div className="h-2 w-full bg-[#F3F1EA] rounded-full overflow-hidden">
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
              <span className="text-[10px] text-zinc-600 block text-right font-mono">
                {deviceTarget === 'device'
                  ? `Modello: ~${phoneRam.modelGb} GB (${phoneRam.pct}%)`
                  : `${Math.round(((gpuTelemetry?.vram_used_mb || 0) / (status?.gpu?.memory_total_mb || 32768)) * 100)}% Utilizzato`}
              </span>
            </div>

            <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.05] space-y-1">
              <span className="text-[11px] text-zinc-600 block">
                {deviceTarget === 'device' ? 'Temperatura Dispositivo' : 'Temperatura GPU'}
              </span>
              <div className="flex items-baseline gap-1.5">
                <span className="text-lg font-bold text-zinc-900 font-mono">
                  {deviceTarget === 'device' ? '33°C' : `${gpuTelemetry?.temperature_c || 29}°C`}
                </span>
                <span className="text-[10px] text-emerald-700 font-medium">Ottimale</span>
              </div>
              <span className="text-[10px] text-zinc-600 block">
                {deviceTarget === 'device' ? 'Operativo' : 'Raffreddamento attivo'}
              </span>
            </div>

            <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.05] space-y-1">
              <span className="text-[11px] text-zinc-600 block">
                {deviceTarget === 'device' ? 'Assorbimento Batteria' : 'Assorbimento TDP'}
              </span>
              <div className="flex items-baseline gap-1.5">
                <span className="text-lg font-bold text-zinc-900 font-mono">
                  {deviceTarget === 'device' ? '~3.5W' : `${gpuTelemetry?.power_w || 25}W`}
                </span>
                <span className="text-[10px] text-zinc-600 font-mono">
                  {deviceTarget === 'device' ? '/ Batteria' : '/ 250W'}
                </span>
              </div>
              <span className="text-[10px] text-emerald-700 block">
                {deviceTarget === 'device' ? 'Basso consumo' : 'Efficienza massima'}
              </span>
            </div>

            <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.05] space-y-1">
              <span className="text-[11px] text-zinc-600 block">
                {deviceTarget === 'device' ? 'Modello in RAM' : 'Modello in VRAM'}
              </span>
              <span
                className="text-xs font-semibold text-zinc-800 block truncate"
                title={deviceTarget === 'device' ? selectedModel || 'Modello On-Device' : activeModelInfo?.current_model || 'Nessun modello in VRAM'}
              >
                {deviceTarget === 'device' ? selectedModel || 'Modello On-Device' : activeModelInfo?.current_model || 'Nessun modello in VRAM'}
              </span>
              <span
                className={`text-[10px] font-medium flex items-center gap-1 ${
                  deviceTarget === 'device' || activeModelInfo?.status === 'ready' ? 'text-emerald-700' : 'text-amber-700'
                }`}
              >
                <span
                  className={`h-1.5 w-1.5 rounded-full ${
                    deviceTarget === 'device' || activeModelInfo?.status === 'ready' ? 'bg-emerald-600' : 'bg-amber-600'
                  }`}
                />
                {deviceTarget === 'device' ? '100% In-Memory' : activeModelInfo?.status_message || 'Inattivo (GPU a riposo)'}
              </span>
            </div>
          </div>
        </div>
        {/* CARD 2: TARGET ARCHITETTURA IBRIDA */}
        <div id="sec-ibrido" className="space-y-2 p-4 rounded-3xl bg-white border border-[#ECE9E2] shadow-[0_1px_2px_rgba(16,16,16,0.04)] scroll-mt-6">
          <label className="text-xs font-semibold text-zinc-700 flex items-center gap-1.5">
            <Smartphone className="h-4 w-4 text-blue-700" />
            Target Architettura Ibrida (Edge vs Server):
          </label>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
            <div
              onClick={() => {
                setDeviceTarget('server');
                setSettings({ ...settings, default_device_target: 'server' });
              }}
              className={`p-3 rounded-xl border cursor-pointer transition-all flex flex-col justify-between ${
                deviceTarget === 'server' ? 'bg-blue-600/10 border-blue-600/40 text-zinc-900 shadow-xs' : 'bg-white border-[#ECE9E2] text-zinc-600 hover:text-zinc-800'
              }`}
            >
              <div className="flex items-center gap-2 mb-1">
                <Server className="h-4 w-4 text-blue-700" />
                <span className="text-xs font-semibold">🖥️ Server GPU</span>
              </div>
              <span className="text-[11px] text-zinc-600">{serverGpuName} ({serverGpuVram}) per modelli pesanti</span>
            </div>

            <div
              onClick={() => {
                setDeviceTarget('device');
                setSettings({ ...settings, default_device_target: 'device' });
              }}
              className={`p-3 rounded-xl border cursor-pointer transition-all flex flex-col justify-between ${
                deviceTarget === 'device' ? 'bg-emerald-600/10 border-emerald-600/40 text-zinc-900 shadow-xs' : 'bg-white border-[#ECE9E2] text-zinc-600 hover:text-zinc-800'
              }`}
            >
              <div className="flex items-center gap-2 mb-1">
                <Smartphone className="h-4 w-4 text-emerald-700" />
                <span className="text-xs font-semibold">📱 {clientDevice.short} Locale</span>
              </div>
              <span className="text-[11px] text-zinc-600">100% Offline in RAM (Gemma 4B, Qwen 3B, SDXS compatti)</span>
            </div>

            <div
              onClick={() => {
                setDeviceTarget('hybrid');
                setSettings({ ...settings, default_device_target: 'hybrid' });
              }}
              className={`p-3 rounded-xl border cursor-pointer transition-all flex flex-col justify-between ${
                deviceTarget === 'hybrid' ? 'bg-sky-600/10 border-sky-600/40 text-zinc-900 shadow-xs' : 'bg-white border-[#ECE9E2] text-zinc-600 hover:text-zinc-800'
              }`}
            >
              <div className="flex items-center gap-2 mb-1">
                <Sparkles className="h-4 w-4 text-sky-700" />
                <span className="text-xs font-semibold">⚡ Ibrido Intelligente</span>
              </div>
              <span className="text-[11px] text-zinc-600">Prompt sul dispositivo, elaborazione pesante su server</span>
            </div>
          </div>
        </div>
        {/* AGGIORNAMENTO APP (APK) */}
        {(() => {
          const updateAvailable = isApkUpdateAvailable(apkInfo);
          const native = isNativeApp();
          const fmt = (ms: number) =>
            new Date(ms).toLocaleString('it-IT', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });
          return (
            <div id="sec-apk" className="rounded-3xl bg-white border border-[#ECE9E2] shadow-[0_1px_2px_rgba(16,16,16,0.04)] p-4 space-y-2.5 text-xs scroll-mt-6">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-zinc-800 flex items-center gap-1.5">
                  <Download className="h-4 w-4 text-zinc-500" />
                  Aggiornamento app (APK Android)
                </span>
                <span
                  className={`px-2 py-0.5 rounded-full text-[10px] font-semibold border ${
                    apkInfo === null
                      ? 'bg-amber-500/10 text-amber-700 border-amber-500/30'
                      : updateAvailable
                        ? 'bg-blue-500/10 text-blue-700 border-blue-500/30'
                        : 'bg-emerald-500/10 text-emerald-700 border-emerald-500/30'
                  }`}
                >
                  {apkInfo === null ? 'Server non raggiungibile' : updateAvailable ? 'Nuova versione disponibile' : 'Sei aggiornato'}
                </span>
              </div>
              <p className="text-[11px] text-zinc-600">
                {native
                  ? 'L\'app nativa controlla in automatico (ogni 30 minuti) se il server ha un APK più nuovo e mostra un banner in alto con "Aggiorna ora". Qui trovi lo stato e il download manuale.'
                  : 'Dal browser questa pagina mostra lo stesso stato; sul telefono l\'app controlla in automatico e avvisa con un banner quando esce una versione più nuova.'}
              </p>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-[11px]">
                <div className="bg-white/70 rounded-lg p-2 border border-[#ECE9E2]">
                  <div className="text-zinc-500">Build installata in questa app</div>
                  <div className="font-semibold text-zinc-800 font-mono">
                    {APP_BUILD_TS ? fmt(APP_BUILD_TS) : 'n/d (browser)'}
                  </div>
                </div>
                <div className="bg-white/70 rounded-lg p-2 border border-[#ECE9E2]">
                  <div className="text-zinc-500">APK pubblicato sul server</div>
                  <div className="font-semibold text-zinc-800 font-mono">
                    {apkInfo ? `${fmt(apkInfo.apk_mtime * 1000)} · ${(apkInfo.apk_size / 1e6).toFixed(1)} MB` : '—'}
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-2 flex-wrap">
                <button
                  type="button"
                  onClick={() => void checkApkVersion()}
                  disabled={apkChecking}
                  className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white hover:bg-[#F3F1EA] border border-[#ECE9E2] text-zinc-700 font-medium text-xs transition-colors cursor-pointer disabled:opacity-50"
                >
                  <RefreshCw className={`h-3.5 w-3.5 ${apkChecking ? 'animate-spin' : ''}`} />
                  <span>Controlla ora</span>
                </button>
                <button
                  type="button"
                  onClick={() => (native ? startApkDownload() : onDownloadApk())}
                  disabled={native && !updateAvailable}
                  className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 active:scale-95 text-white font-medium text-xs shadow-sm transition-colors cursor-pointer disabled:opacity-40"
                  title={native && !updateAvailable ? 'Nessuna versione più nuova sul server' : 'Scarica e installa l\'APK più recente'}
                >
                  <Download className="h-3.5 w-3.5" />
                  <span>Aggiorna ora</span>
                </button>
                <button
                  type="button"
                  onClick={() => onCopy(getApi('/omnilocal-ai.apk'), 'apk-link')}
                  className="px-2.5 py-1.5 rounded-lg bg-[#F3F1EA] hover:bg-[#ECE9E2] active:scale-95 text-zinc-700 font-mono text-xs flex items-center gap-1 transition-colors cursor-pointer"
                  title="Copia link download"
                >
                  {copiedId === 'apk-link' ? <Check className="h-3.5 w-3.5 text-emerald-700" /> : <Copy className="h-3.5 w-3.5" />}
                  <span>Copia Link</span>
                </button>
              </div>
            </div>
          );
        })()}
            </div>
          )}

          {showSec('sec-modelli') && (
            <SettingsModelsGroup>
        {/* CARD 1: SELEZIONE MODELLI & CARICAMENTO ISTANTANEO */}
        <div id="sec-modelli" className="space-y-4 p-5 rounded-3xl bg-white border border-[#ECE9E2] shadow-[0_1px_2px_rgba(16,16,16,0.04)] scroll-mt-6">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#ECE9E2] pb-3">
            <div>
              <h3 className="text-sm font-bold text-zinc-900 flex items-center gap-2">
                <Zap className="h-4 w-4 text-blue-700" />
                Catalogo Modelli & Switch Istantaneo su {serverGpuName}
              </h3>
              <p className="text-xs text-zinc-600 mt-0.5">
                Tocca &quot;Carica su GPU&quot; per trasferire qualsiasi modello nella memoria della GPU ({serverGpuName}) in tempo reale.
              </p>
            </div>
            <div className="flex items-center gap-2">
              {onOpenModelHub && (
                <button
                  type="button"
                  onClick={onOpenModelHub}
                  className="text-xs text-emerald-700 font-semibold bg-emerald-500/10 hover:bg-emerald-500/20 border border-emerald-500/30 px-2.5 py-1 rounded-full cursor-pointer"
                >
                  Hub Modelli →
                </button>
              )}
              <span className="text-xs text-blue-700 font-medium bg-blue-50/80 border border-blue-600/30 px-2.5 py-1 rounded-full">
                {models.length} Modelli Disponibili
              </span>
            </div>
          </div>

          {(gpuTelemetry?.vram_warning || status?.gpu?.vram_warning) && (
            <div className="flex items-start justify-between gap-3 p-3 rounded-2xl bg-amber-50/90 border border-amber-500/40 text-xs text-amber-900">
              <div className="flex items-start gap-2 min-w-0">
                <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
                <span>{gpuTelemetry?.vram_warning || status?.gpu?.vram_warning}</span>
              </div>
              <button
                type="button"
                onClick={onUnloadGpuAll}
                className="px-2.5 py-1 rounded-lg bg-amber-600/15 hover:bg-amber-600/25 border border-amber-500/40 text-amber-900 text-[11px] font-semibold shrink-0 cursor-pointer"
              >
                Libera VRAM
              </button>
            </div>
          )}

          {models.length === 0 ? (
            <div className="p-4 rounded-xl border border-[#ECE9E2] bg-[#FBFAF7] text-center space-y-3">
              <div className="text-zinc-600 text-xs">
                {serverOnline
                  ? 'Nessun modello LLM trovato o scansione in corso...'
                  : 'Server PC non connesso. Connettiti via Tailscale o usa i modelli locali del dispositivo:'}
              </div>
              <div className="flex flex-wrap items-center justify-center gap-2">
                <button
                  type="button"
                  onClick={() => onAutoDetectServer()}
                  className="px-3 py-1.5 rounded-xl bg-[#2563EB]/30 hover:bg-[#2563EB]/50 border border-blue-600/40 text-blue-700 text-xs font-semibold cursor-pointer"
                >
                  ⚡ Rileva Server GPU
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setDeviceTarget('device');
                    if (deviceModels.length > 0) setSelectedModel(deviceModels[0].id);
                  }}
                  className="px-3 py-1.5 rounded-xl bg-emerald-600/30 hover:bg-emerald-600/50 border border-emerald-500/40 text-emerald-700 text-xs font-semibold cursor-pointer"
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
                        ? 'bg-gradient-to-br from-purple-950/30 via-white to-[#FBFAF7] border-blue-600/60 shadow-md ring-1 ring-purple-500/30'
                        : isFlagship
                          ? 'bg-white border-[#ECE9E2] hover:border-[#E3E0D6]'
                          : 'bg-[#FBFAF7] border-[#ECE9E2] hover:border-[#ECE9E2]'
                    }`}
                  >
                    <div className="space-y-2">
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <div className="flex items-center gap-1.5 flex-wrap">
                            <span className="text-xs font-bold text-zinc-900">{m.name.split('(')[0]}</span>
                            {isDefault && (
                              <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-amber-500/10 border border-amber-500/30 text-amber-700 font-medium">
                                ⭐ Predefinito
                              </span>
                            )}
                          </div>
                          <span className="text-[11px] text-zinc-600 block mt-0.5">
                            {isFlagship
                              ? 'Ammiraglio: Multimodale Vision, Chat, Codice & Ragionamento'
                              : m.type === 'llm_mobile'
                                ? `Ottimizzato per inferenza on-device (${clientDevice.type})`
                                : 'Modello locale GGUF scansionato sul disco'}
                          </span>
                        </div>

                        {isActive ? (
                          <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-500/15 text-emerald-700 border border-emerald-500/30 flex items-center gap-1 shrink-0">
                            <span className="h-1.5 w-1.5 rounded-full bg-emerald-600 animate-pulse" />
                            ATTIVO SU GPU
                          </span>
                        ) : (
                          <span className="text-[10px] text-zinc-600 font-mono shrink-0">~{Math.round(m.vram_mb / 1024)} GB VRAM</span>
                        )}
                      </div>

                      <div className="flex items-center gap-2 text-[10px] text-zinc-600 font-mono">
                        <span className="px-1.5 py-0.5 rounded bg-[#F3F1EA] text-zinc-700">
                          {isFlagship ? 'Q5_K_M (18.2 GB)' : m.type.toUpperCase()}
                        </span>
                        <span>•</span>
                        <span>Ctx: {m.context_tokens || 8192} token</span>
                      </div>
                    </div>

                    <div className="flex items-center gap-2 pt-1 border-t border-[#ECE9E2]">
                      {isActive ? (
                        <div className="flex-1 text-center py-1.5 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-700 text-xs font-semibold flex items-center justify-center gap-1.5">
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          <span>In Esecuzione su GPU</span>
                        </div>
                      ) : (
                        <button
                          type="button"
                          onClick={() => onLoadModelToGpu(m.id, m.id)}
                          disabled={isLoadingModel}
                          className="flex-1 py-1.5 px-3 rounded-lg bg-[#2563EB] hover:bg-blue-700 active:scale-95 text-white text-xs font-semibold shadow-xs flex items-center justify-center gap-1.5 transition-all disabled:opacity-50 cursor-pointer"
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
                            ? 'bg-amber-500/15 border-amber-500/40 text-amber-700'
                            : 'bg-[#F3F1EA] hover:bg-[#F3F1EA] border-[#ECE9E2] text-zinc-700'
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

          <div className="pt-3 border-t border-[#ECE9E2] space-y-2">
            <div className="flex items-center justify-between">
              <label className="text-xs font-semibold text-zinc-700 flex items-center gap-2">
                <ImageIcon className="h-3.5 w-3.5 text-blue-700" />
                Modello Immagini & Diffusione Predefinito (Studio Media):
              </label>
              <span className="text-[10px] text-blue-700">{imageModels.length} disponibili</span>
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
              className="w-full bg-[#FBFAF7] border border-[#ECE9E2] rounded-xl px-3 py-2.5 text-xs text-blue-700 font-medium focus:outline-none focus:border-blue-600 cursor-pointer"
            >
              {imageModels.map(m => (
                <option key={m.id} value={m.id}>
                  {m.name} ({m.badge}) {m.id === (settings.default_image_model || selectedImageModel) ? '⭐ (Predefinito)' : ''}
                </option>
              ))}
            </select>
          </div>
        </div>
        {/* CARD DEDICATA: MODELLI LOCALI ON-DEVICE */}
        <div id="sec-ondevice" className="space-y-4 p-5 rounded-3xl bg-white border border-[#ECE9E2] shadow-[0_1px_2px_rgba(16,16,16,0.04)] scroll-mt-6">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#ECE9E2] pb-3">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-emerald-500/10 text-emerald-700 border border-emerald-500/20">
                <Smartphone className="h-5 w-5" />
              </div>
              <div>
                <h3 className="text-sm font-bold text-zinc-900 flex items-center gap-2">
                  Modelli sul {clientDevice.name} ({clientDevice.type})
                </h3>
                <p className="text-xs text-zinc-600 mt-0.5">
                  Esecuzione 100% offline in memoria locale per Gemma 4B e modelli GGUF memorizzati sul dispositivo.
                </p>
              </div>
            </div>
            <span className="text-xs text-emerald-700 font-medium bg-emerald-50/80 border border-emerald-500/30 px-2.5 py-1 rounded-full">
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
            className="p-4 rounded-xl border border-dashed border-emerald-500/40 bg-emerald-50/80 hover:bg-emerald-50/80 transition-all cursor-pointer flex flex-col sm:flex-row items-center justify-between gap-3 text-center sm:text-left"
          >
            <div className="flex w-full sm:w-auto items-center gap-3">
              <div className="p-2.5 rounded-xl bg-emerald-500/20 text-emerald-700 shrink-0">
                <Upload className="h-5 w-5" />
              </div>
              <div>
                <span className="text-xs font-bold text-emerald-700 block">
                  📂 Seleziona file Modello (.gguf / .bin) dal Dispositivo
                </span>
                <span className="text-[11px] text-zinc-600 block mt-0.5">
                  Tocca per sfogliare la cartella Download o l&apos;archivio interno del tuo dispositivo.
                </span>
              </div>
            </div>
            <span className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold shrink-0">
              Sfoglia File
            </span>
          </div>

          <div className="p-3.5 rounded-3xl bg-white border border-[#ECE9E2] shadow-[0_1px_2px_rgba(16,16,16,0.04)] text-xs space-y-2">
            <div className="flex items-center gap-2 text-zinc-700 font-semibold">
              <span className="text-amber-700">💡</span>
              <span>Perché Edge Gallery non mostra il file nelle altre app?</span>
            </div>
            <p className="text-[11px] text-zinc-600 leading-relaxed">
              L&apos;app <strong>AI Edge Gallery</strong> salva i modelli nella sua sandbox privata protetta (<code className="text-zinc-700">/data/data/com.google.ai.edge.gallery/files/</code>) in formato proprietario LiteRT (<code className="text-zinc-700">.litertlm</code>). Per motivi di sicurezza, Android impedisce alle altre app di leggere direttamente quella cartella privata.
            </p>
            <div className="flex flex-wrap items-center gap-2 pt-1">
              <a
                href="https://huggingface.co/bartowski/gemma-2-2b-it-GGUF/resolve/main/gemma-2-2b-it-Q4_K_M.gguf"
                target="_blank"
                rel="noreferrer"
                className="px-2.5 py-1.5 rounded-lg bg-[#F3F1EA] hover:bg-[#ECE9E2] text-zinc-800 text-[11px] font-medium flex items-center gap-1.5 transition-colors border border-[#ECE9E2]"
              >
                <Download className="h-3.5 w-3.5 text-emerald-700" />
                <span>Scarica Gemma 2 2B GGUF nei Download (1.6 GB)</span>
              </a>
              <a
                href="https://huggingface.co/bartowski/gemma-2-9b-it-GGUF/resolve/main/gemma-2-9b-it-IQ3_M.gguf"
                target="_blank"
                rel="noreferrer"
                className="px-2.5 py-1.5 rounded-lg bg-[#F3F1EA] hover:bg-[#ECE9E2] text-zinc-800 text-[11px] font-medium flex items-center gap-1.5 transition-colors border border-[#ECE9E2]"
              >
                <Download className="h-3.5 w-3.5 text-blue-700" />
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
                    isSelected ? 'bg-emerald-50/80 border-emerald-500/60 shadow-md ring-1 ring-emerald-500/30' : 'bg-[#FBFAF7] border-[#ECE9E2] hover:border-[#ECE9E2]'
                  }`}
                >
                  <div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-bold text-zinc-900 truncate">{dm.name}</span>
                      {isSelected && (
                        <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-emerald-500/20 text-emerald-700 font-semibold border border-emerald-500/30 shrink-0">
                          ATTIVO
                        </span>
                      )}
                    </div>
                    <span className="text-[11px] text-zinc-600 block mt-1">
                      {dm.type} • RAM: ~{Math.round(dm.vram_mb / 1024)} GB
                    </span>
                  </div>

                  <div className="flex items-center gap-2 pt-1 border-t border-[#ECE9E2]">
                    <button
                      type="button"
                      onClick={() => {
                        setSelectedModel(dm.id);
                        setDeviceTarget('device');
                      }}
                      className={`flex-1 py-1.5 px-3 rounded-lg text-xs font-semibold transition-all cursor-pointer ${
                        isSelected ? 'bg-emerald-500/20 text-emerald-700 border border-emerald-500/40' : 'bg-[#F3F1EA] hover:bg-[#ECE9E2] text-zinc-800'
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
        <div id="sec-discovery" className="space-y-3 p-4 rounded-3xl bg-white border border-[#ECE9E2] shadow-[0_1px_2px_rgba(16,16,16,0.04)] scroll-mt-6">
          <div className="flex items-center justify-between">
            <label className="text-xs font-semibold text-zinc-800 flex items-center gap-2">
              <HardDrive className="h-4 w-4 text-indigo-700" />
              Auto-Discovery & Cartelle Modelli Rilevate
            </label>
            <button
              type="button"
              onClick={onScanSystemModels}
              disabled={scanningModels}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#F3F1EA] hover:bg-[#ECE9E2] text-zinc-800 text-xs font-semibold transition-colors disabled:opacity-50 cursor-pointer"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${scanningModels ? 'animate-spin text-blue-700' : ''}`} />
              <span>{scanningModels ? 'Scansione in corso...' : 'Scansiona Dischi'}</span>
            </button>
          </div>

          <p className="text-xs text-zinc-600">
            Il sistema individua automaticamente i modelli presenti su Hugging Face Hub, <code className="text-blue-700">MODELS_DIR</code> e nella cartella locale <code className="text-blue-700">./models</code>.
          </p>

          {scannedModels && (
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 pt-2">
              <div className="p-3 rounded-lg bg-white border border-[#ECE9E2]">
                <div className="text-[11px] text-zinc-600">Modelli Diffusione:</div>
                <div className="text-sm font-bold text-blue-700 mt-0.5">{scannedModels.diffusion_models?.length || 0} trovati</div>
              </div>
              <div className="p-3 rounded-lg bg-white border border-[#ECE9E2]">
                <div className="text-[11px] text-zinc-600">Modelli LLM GGUF:</div>
                <div className="text-sm font-bold text-indigo-700 mt-0.5">{scannedModels.llm_models?.length || 0} trovati</div>
              </div>
              <div className="p-3 rounded-lg bg-white border border-[#ECE9E2]">
                <div className="text-[11px] text-zinc-600">VAE & Text Encoders:</div>
                <div className="text-sm font-bold text-zinc-800 mt-0.5">{(scannedModels.vae_models?.length || 0) + (scannedModels.text_encoders?.length || 0)} pronti</div>
              </div>
            </div>
          )}
        </div>
            </SettingsModelsGroup>
          )}

          {showSec('sec-provider') && (
            <div className="space-y-4">
          {/* MOTORE LLM, GPU A RIPOSO & PROVIDER API */}
          <div id="sec-provider" className="space-y-3 p-4 rounded-3xl bg-white border border-[#ECE9E2] shadow-[0_1px_2px_rgba(16,16,16,0.04)] scroll-mt-6">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <div className="flex items-center gap-2 text-xs font-semibold text-zinc-800 flex-wrap">
                <Server className="h-4 w-4 text-[var(--ol-accent)]" />
                {L('Motore Chat & Fornitori API (GPU Locale / Server Locale / Cloud)', 'Chat Engine & API Providers (Local GPU / Local Server / Cloud)')}
                <HelpPopover
                  title={L('Come scegliere il motore LLM', 'Choosing your LLM engine')}
                  summary={L('OmniLocal supporta 3 modalità intercambiabili in qualsiasi momento: GPU integrata, un server locale OpenAI-compatibile esterno, oppure API cloud.', 'OmniLocal supports 3 interchangeable modes at any time: built-in GPU, an external local OpenAI-compatible server, or cloud APIs.')}
                  steps={L('it', 'en') === 'en' ? [
                    'Local (GPU): OmniLocal loads GGUF files directly using llama.cpp.',
                    'Local Server (API): connects over local HTTP (/v1/chat/completions) to already-running engines (Ollama, LM Studio, Strata, vLLM, ninfer) while freeing OmniLocal VRAM.',
                    'Cloud API: uses external providers (OpenRouter, OpenAI, Groq, DeepSeek) with encrypted keys in the local vault.',
                  ] : [
                    'Locale (GPU): OmniLocal carica direttamente i file GGUF con llama.cpp.',
                    'Server Locale (API): si collega via API HTTP locale (/v1/chat/completions) a motori già accesi sul PC (Ollama, LM Studio, Strata, vLLM, ninfer) liberando la VRAM di OmniLocal.',
                    'API Cloud: usa provider esterni (OpenRouter, OpenAI, Groq, DeepSeek) con chiave cifrata nel vault locale.',
                  ]}
                />
              </div>
              <button
                type="button"
                onClick={onUnloadGpuAll}
                className="text-[11px] px-2.5 py-1 rounded-lg bg-red-50/80 dark:bg-red-950/60 hover:bg-red-100/80 dark:hover:bg-red-900/60 text-red-700 dark:text-red-200 border border-red-500/20 dark:border-red-500/40 cursor-pointer"
              >
                {L('Scarica tutta la VRAM ora', 'Unload all VRAM now')}
              </button>
            </div>

            <div className="flex items-center justify-between gap-3 bg-[#FBFAF7] border border-[#ECE9E2] rounded-xl p-3">
              <div className="space-y-0.5">
                <div className="text-xs font-medium text-zinc-800">{L("Pre-carica modello in GPU all'avvio", 'Pre-load GPU model on startup')}</div>
                <p className="text-[11px] text-zinc-600">
                  {L('Consigliato', 'Recommended')} <strong>{L('Spento', 'Off')}</strong>: {L("all'avvio OmniLocal lascia la GPU a riposo", 'on startup OmniLocal keeps GPU idle')} (<code className="font-mono">0 MB</code>) {L('e carichi/usi solo ciò che decidi tu.', 'so you only load models when needed.')}
                </p>
              </div>
              <button
                type="button"
                onClick={() => onQuickToggleSetting({ autoload_on_startup: settings.autoload_on_startup === 'on' ? 'off' : 'on' })}
                className={`w-12 h-6 rounded-full transition-colors relative p-0.5 cursor-pointer shrink-0 ${
                  settings.autoload_on_startup === 'on' ? 'bg-[#2563EB]' : 'bg-[#F3F1EA]'
                }`}
              >
                <div className={`w-5 h-5 rounded-full bg-white transition-transform ${settings.autoload_on_startup === 'on' ? 'translate-x-6' : 'translate-x-0'}`} />
              </button>
            </div>

            {/* AUTO-DISCOVERY MOTORI LOCALI (STRATA / OLLAMA / LM STUDIO / NINFER-V100 / VLLM) */}
            <div className="bg-[#FBFAF7] border border-[#ECE9E2] rounded-xl p-3 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <span className="text-xs font-semibold text-zinc-800">{L('Motori Locali Rilevati (Auto-Discovery)', 'Detected Local Engines (Auto-Discovery)')}</span>
                  <p className="text-[10px] text-zinc-500">
                    {L('Scansiona Strata (:18500), Magnitude (:10100), Ollama (:11434), LM Studio (:1234), ninfer-v100 (:8080) e vLLM (:8001).', 'Scans Strata (:18500), Magnitude (:10100), Ollama (:11434), LM Studio (:1234), ninfer-v100 (:8080) and vLLM (:8001).')}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={onFetchProvidersStatus}
                  className="text-[11px] px-2.5 py-1 rounded-lg bg-[#F3F1EA] hover:bg-[#ECE9E2] text-zinc-700 cursor-pointer flex items-center gap-1 shrink-0"
                >
                  <RefreshCw className="h-3 w-3" /> {L('Rileva', 'Detect')}
                </button>
              </div>
              {localEngines.length > 0 ? (
                <div className="space-y-1.5">
                  {localEngines.map(eng => (
                    <div key={eng.id} className="flex items-center justify-between gap-2 rounded-lg bg-white border border-[#ECE9E2] px-3 py-2">
                      <div className="min-w-0">
                        <div className="flex items-center gap-1.5">
                          <span className="h-2 w-2 rounded-full bg-emerald-500 shrink-0" />
                          <span className="text-xs font-semibold text-zinc-900 truncate">{eng.name}</span>
                          {eng.models[0] && (
                            <span className="text-[10px] font-mono text-emerald-700 truncate">• {eng.models[0]}</span>
                          )}
                        </div>
                        <div className="text-[10px] font-mono text-zinc-500 truncate">{eng.base_url} — {eng.note}</div>
                      </div>
                      <button
                        type="button"
                        onClick={() => {
                          if (eng.provider_type === 'strata') {
                            onActivateProvider('strata', {
                              model_id: eng.models[0] || undefined,
                              strata_url: eng.base_url.replace(/\/v1\/?$/, ''),
                              unload_gpu: true,
                            });
                          } else {
                            onActivateProvider('api', {
                              api_provider_preset: eng.preset_id,
                              api_base_url: eng.base_url,
                              model_id: eng.models[0] || undefined,
                              unload_gpu: true,
                            });
                          }
                        }}
                        className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold shrink-0 cursor-pointer"
                      >
                        {L('Attiva', 'Activate')}
                      </button>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="text-[11px] text-zinc-500">
                  {L('Nessun motore esterno rilevato sulle porte standard. Avvia Strata, Magnitude, Ollama, LM Studio o ninfer-v100 e premi Rileva.', 'No external local engines detected on standard ports. Start Magnitude, Ollama, LM Studio, Strata or vLLM and click Detect.')}
                </p>
              )}
            </div>

            <div className="grid grid-cols-3 gap-2">
              {[
                { id: 'local' as const, label: L('Locale (GPU)', 'Local (GPU)'), sub: L('GGUF gestiti da OmniLocal', 'GGUF managed by OmniLocal') },
                { id: 'strata' as const, label: L('Server Locale (API)', 'Local Server (API)'), sub: (localEngines.length || strataInstances.length) ? `${Math.max(localEngines.length, strataInstances.length)} ${L('rilevati', 'detected')}` : 'Ollama / LM Studio / Strata' },
                { id: 'api' as const, label: L('API Cloud', 'Cloud API'), sub: 'OpenRouter / OpenAI / Custom' },
              ].map(tab => (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => {
                    setProviderPanel(tab.id);
                    setProviderTestMsg(null);
                  }}
                  className={`p-2.5 rounded-xl border text-left transition-all cursor-pointer ${
                    providerPanel === tab.id ? 'ol-nav-active border-[var(--ol-accent)]' : 'bg-[#FBFAF7] border-[#ECE9E2] text-zinc-600 hover:text-zinc-800'
                  }`}
                >
                  <div className="text-xs font-semibold">{tab.label}</div>
                  <div className="text-[10px] opacity-75">{tab.sub}</div>
                </button>
              ))}
            </div>

            {(providerPanel || 'local') === 'local' && (
              <div className="bg-[#FBFAF7] border border-[#ECE9E2] rounded-xl p-3 flex items-center justify-between gap-2 flex-wrap">
                <div className="text-xs text-zinc-700">
                  {L('Stato GPU attuale:', 'Current GPU status:')} <strong className="text-zinc-900">{status?.active_model && !status.active_model.startsWith('Nessuno') ? status.active_model : L('Nessuno carico (GPU a riposo)', 'None loaded (GPU idle)')}</strong>
                </div>
                <button
                  type="button"
                  onClick={() => onActivateProvider('local', { unload_gpu: false })}
                  className="px-3 py-1.5 rounded-lg ol-btn-primary text-xs font-semibold cursor-pointer"
                >
                  {L('Usa Locale GPU (su richiesta)', 'Use Local GPU (on demand)')}
                </button>
              </div>
            )}

            {providerPanel === 'strata' && (
              <div className="bg-[#FBFAF7] border border-[#ECE9E2] rounded-xl p-3 space-y-2.5">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-semibold text-zinc-900">Server Locale via API (OpenAI-compatibile)</span>
                    <HelpPopover
                      title="Collegare un Server Locale via API"
                      summary="Qualsiasi motore locale che espone endpoint OpenAI (/v1/models e /v1/chat/completions) — come Magnitude, Ollama, LM Studio, Strata, vLLM o llama-server — può essere usato in locale senza cloud."
                      steps={[
                        'Avvia il tuo server locale sul PC (es. Magnitude su :10100, Ollama su :11434, LM Studio su :1234, Strata su :18500, vLLM su :8001).',
                        'Premi "Rileva" per trovarlo automaticamente, oppure inserisci l’URL locale e il nome modello qui sotto.',
                        'Premi "Salva e Usa Server Locale": OmniLocal libera la propria VRAM così non c’è conflitto di memoria GPU.',
                      ]}
                      example={'http://127.0.0.1:10100/v1 # Magnitude\nhttp://127.0.0.1:18500    # Strata\nhttp://127.0.0.1:11434/v1 # Ollama\nhttp://127.0.0.1:1234/v1  # LM Studio'}
                    />
                  </div>
                  <button
                    type="button"
                    onClick={onFetchProvidersStatus}
                    className="text-[11px] px-2.5 py-1 rounded-lg bg-white border border-[#ECE9E2] hover:bg-[#F3F1EA] text-zinc-700 cursor-pointer flex items-center gap-1"
                  >
                    <RefreshCw className="h-3 w-3" /> Rileva
                  </button>
                </div>
                {strataInstances.length > 0 ? (
                  <div className="space-y-1.5">
                    {strataInstances.map(inst => (
                      <div key={inst.api_url} className="flex items-center justify-between gap-2 rounded-lg bg-white border border-[#ECE9E2] px-3 py-2">
                        <div className="min-w-0">
                          <div className="text-xs font-semibold text-zinc-900 truncate">{inst.title} ({inst.model_id})</div>
                          <div className="text-[10px] font-mono text-zinc-500">{inst.api_url} • ctx {Math.round((inst.max_ctx || 65536) / 1024)}K</div>
                        </div>
                        <button
                          type="button"
                          onClick={() => onActivateProvider('strata', { model_id: inst.model_id, unload_gpu: true })}
                          className="px-3 py-1.5 rounded-lg ol-btn-primary text-xs font-semibold shrink-0 cursor-pointer"
                        >
                          Attiva
                        </button>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-[11px] text-zinc-600">
                    Nessun server locale attivo rilevato su questa porta: avvia il motore locale (Strata, Ollama, LM Studio, vLLM) oppure inserisci URL e modello qui sotto.
                  </p>
                )}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 pt-1">
                  <input
                    type="text"
                    value={settings.strata_url || ''}
                    onChange={e => setSettings({ ...settings, strata_url: e.target.value })}
                    placeholder="URL Server Locale (es. http://127.0.0.1:18500/v1)"
                    className="bg-white border border-[#ECE9E2] rounded-lg px-2.5 py-1.5 text-xs text-zinc-800 font-mono"
                  />
                  <input
                    type="text"
                    value={settings.strata_model || ''}
                    onChange={e => setSettings({ ...settings, strata_model: e.target.value })}
                    placeholder="Nome modello (opzionale — vuoto = automatico)"
                    className="bg-white border border-[#ECE9E2] rounded-lg px-2.5 py-1.5 text-xs text-zinc-800 font-mono"
                  />
                </div>
                <div className="flex items-center gap-2">
                  <input
                    type={showLocalServerKey ? 'text' : 'password'}
                    value={settings.strata_api_key === '__KEEP__' ? '' : (settings.strata_api_key || '')}
                    onChange={e => setSettings({ ...settings, strata_api_key: e.target.value })}
                    placeholder={
                      settings.has_strata_api_key === 'true'
                        ? 'API Key / Token già salvato (inserisci qui per sostituirlo)'
                        : 'API Key / Bearer Token (opzionale — richiesto se il server locale risponde 401)'
                    }
                    className="flex-1 bg-white border border-[#ECE9E2] rounded-lg px-2.5 py-1.5 text-xs text-zinc-800 font-mono"
                  />
                  <button
                    type="button"
                    onClick={() => setShowLocalServerKey(v => !v)}
                    className="px-2.5 py-1.5 rounded-lg bg-white border border-[#ECE9E2] hover:bg-[#F3F1EA] text-[11px] text-zinc-700 cursor-pointer shrink-0"
                  >
                    {showLocalServerKey ? 'Nascondi' : 'Mostra'}
                  </button>
                </div>
                {providerModelsList.length > 0 && (
                  <div className="flex items-center gap-1.5 flex-wrap pt-0.5">
                    <span className="text-[10.5px] text-zinc-500">Modelli rilevati:</span>
                    {providerModelsList.slice(0, 8).map(m => (
                      <button
                        key={m.id}
                        type="button"
                        onClick={() => setSettings({ ...settings, strata_model: m.id })}
                        className={`px-2 py-0.5 rounded-full text-[10.5px] font-mono border cursor-pointer transition-colors ${
                          settings.strata_model === m.id
                            ? 'ol-nav-active border-[var(--ol-accent)]'
                            : 'bg-white border-[#ECE9E2] text-zinc-700 hover:bg-[#F3F1EA]'
                        }`}
                      >
                        {m.id}
                      </button>
                    ))}
                  </div>
                )}
                <div className="flex gap-2 flex-wrap">
                  <button
                    type="button"
                    onClick={() => onTestProvider('strata')}
                    disabled={testingProvider}
                    className="px-3 py-1.5 rounded-lg bg-white border border-[#ECE9E2] hover:bg-[#F3F1EA] text-xs text-zinc-800 cursor-pointer"
                  >
                    {testingProvider ? 'Test in corso...' : 'Testa Connessione'}
                  </button>
                  <button
                    type="button"
                    onClick={() => onActivateProvider('strata', { model_id: settings.strata_model || undefined, unload_gpu: true })}
                    className="px-3 py-1.5 rounded-lg ol-btn-primary text-xs font-semibold cursor-pointer"
                  >
                    Salva e Usa Server Locale (libera VRAM)
                  </button>
                </div>
              </div>
            )}

            {providerPanel === 'api' && (
              <div className="bg-[#FBFAF7] border border-sky-500/25 rounded-xl p-3 space-y-2.5">
                <div className="text-[11px] text-zinc-600">
                  Credenziali API indipendenti dal provider attivo: Locale e Strata restano attivi e funzionano in parallelo
                  (provider attivo: <strong>{settings.llm_provider || 'local'}</strong>). Gli agenti a cui serve l&apos;API la usano tramite le loro impostazioni.
                </div>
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
                    className="bg-white border border-[#ECE9E2] rounded-lg px-2.5 py-1.5 text-xs text-zinc-800"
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
                    className="bg-white border border-[#ECE9E2] rounded-lg px-2.5 py-1.5 text-xs text-zinc-800 font-mono"
                  />
                </div>

                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  <div className="flex gap-1">
                    <input
                      type={apiShowKey ? 'text' : 'password'}
                      value={apiKeyDraft}
                      onChange={e => {
                        const val = e.target.value;
                        setApiKeyDraft(val);
                        setSettings({
                          ...settings,
                          api_key: val.trim() ? val.trim() : (settings.has_api_key === 'true' ? '__KEEP__' : ''),
                        });
                      }}
                      placeholder={settings.has_api_key === 'true' ? `Chiave salvata (${settings.api_key_masked || '••••'}) — digita per cambiare` : 'API Key (sk-or-v1-...)'}
                      className="flex-1 bg-white border border-[#ECE9E2] rounded-lg px-2.5 py-1.5 text-xs text-zinc-800 font-mono"
                    />
                    <button
                      type="button"
                      onClick={() => setApiShowKey(v => !v)}
                      className="px-2 py-1 rounded-lg bg-[#F3F1EA] text-[11px] text-zinc-700 cursor-pointer"
                    >
                      {apiShowKey ? 'Nascondi' : 'Mostra'}
                    </button>
                  </div>
                  <input
                    type="text"
                    value={settings.api_model || ''}
                    onChange={e => setSettings({ ...settings, api_model: e.target.value })}
                    placeholder="ID Modello (es. qwen/qwen3-235b-a22b)"
                    className="bg-white border border-[#ECE9E2] rounded-lg px-2.5 py-1.5 text-xs text-zinc-800 font-mono"
                  />
                </div>

                {providerModelsList.length > 0 && (
                  <select
                    value={settings.api_model || ''}
                    onChange={e => setSettings({ ...settings, api_model: e.target.value })}
                    className="w-full bg-white border border-sky-500/30 rounded-lg px-2.5 py-1.5 text-xs text-sky-700"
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
                    className="px-3 py-1.5 rounded-lg bg-[#F3F1EA] hover:bg-[#ECE9E2] text-xs text-zinc-800 cursor-pointer"
                  >
                    {testingProvider ? 'Verifica...' : 'Testa & Carica Modelli'}
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      const patch: Partial<GlobalSettings> = {
                        api_provider_preset: settings.api_provider_preset,
                        api_base_url: settings.api_base_url,
                        api_model: settings.api_model,
                      };
                      if (apiKeyDraft.trim()) patch.api_key = apiKeyDraft.trim();
                      onQuickToggleSetting(patch);
                      setApiKeyDraft('');
                      setProviderTestMsg('✅ Credenziali API salvate in modo cifrato. Il provider attivo (Locale/Strata) NON è cambiato: scegli "API" solo negli agenti che devono usarla.');
                    }}
                    className="px-3 py-1.5 rounded-lg bg-sky-600 hover:bg-sky-500 text-xs font-semibold text-white cursor-pointer"
                  >
                    Salva credenziali API (senza cambiare provider attivo)
                  </button>
                  <button
                    type="button"
                    onClick={() => onActivateProvider('api', { model_id: settings.api_model, unload_gpu: true })}
                    className="px-3 py-1.5 rounded-lg bg-[#F3F1EA] hover:bg-[#ECE9E2] text-xs text-zinc-800 cursor-pointer"
                    title="Usa l'API anche per la chat principale; Local/Strata restano configurati ma il modello locale viene scaricato per liberare VRAM"
                  >
                    Usa API anche per la chat (opzionale)
                  </button>
                </div>
              </div>
            )}

            {providerTestMsg && (
              <div className="text-xs px-3 py-1.5 rounded-lg bg-white border border-[#ECE9E2] text-zinc-800">{providerTestMsg}</div>
            )}
          </div>
            </div>
          )}

          {showSec('sec-inferenza') && (
            <div className="space-y-4">
        {/* CARD 5: PARAMETRI DI INFERENZA, PROVIDER, VOCE & MEMORIA */}
        <div id="sec-inferenza" className="space-y-4 p-4 rounded-3xl bg-white border border-[#ECE9E2] shadow-[0_1px_2px_rgba(16,16,16,0.04)] scroll-mt-6">
          <div className="flex justify-between items-center text-xs font-semibold text-zinc-800 border-b border-[#ECE9E2] pb-2">
            <span>Parametri di Inferenza & Creatività</span>
            <span className="text-blue-700 font-mono">T° {settings.temperature}</span>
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

          <div className="space-y-1.5 pt-2 border-t border-[#ECE9E2]">
            <label className="text-xs font-medium text-zinc-700 flex items-center gap-1.5">
              <Sparkles className="h-3.5 w-3.5 text-blue-700" />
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
                      ? 'bg-blue-600/10 text-blue-700 border-blue-600'
                      : 'bg-white border-[#ECE9E2] text-zinc-600 hover:text-zinc-800'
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

          <div className="space-y-1.5 pt-2 border-t border-[#ECE9E2]">
            <label className="text-xs font-semibold text-zinc-800 flex items-center justify-between">
              <span>Finestra di Contesto (Context Window)</span>
              <span className="font-mono text-blue-700">{Math.round((settings.context_window || 51200) / 1024)}K token</span>
            </label>
            <select
              value={settings.context_window || 51200}
              onChange={e => setSettings({ ...settings, context_window: parseInt(e.target.value) })}
              className="w-full bg-[#FBFAF7] border border-[#ECE9E2] rounded-xl px-3 py-2 text-xs text-zinc-800 focus:outline-none focus:border-blue-400"
            >
              <option value={16384}>16.384 token (~16K)</option>
              <option value={32768}>32.768 token (~32K)</option>
              <option value={51200}>51.200 token (~50K • Consigliato)</option>
              <option value={65536}>65.536 token (~64K)</option>
              <option value={98304}>98.304 token (~96K)</option>
              <option value={131072}>131.072 token (~128K)</option>
            </select>
          </div>

          <div className="flex items-center justify-between pt-2 border-t border-[#ECE9E2]">
            <div className="space-y-0.5">
              <div className="flex items-center gap-2 text-xs font-semibold text-zinc-800">
                <Globe className="h-4 w-4 text-blue-700" />
                Ricerca Web in tempo reale
              </div>
              <p className="text-[11px] text-zinc-600">Cerca informazioni web recenti prima di rispondere.</p>
            </div>
            <button
              type="button"
              onClick={() => setSettings({ ...settings, web_search: settings.web_search === 'on' ? 'off' : 'on' })}
              className={`w-12 h-6 rounded-full transition-colors relative p-0.5 cursor-pointer ${
                settings.web_search === 'on' ? 'bg-blue-600' : 'bg-[#F3F1EA]'
              }`}
            >
              <div className={`w-5 h-5 rounded-full bg-white transition-transform ${settings.web_search === 'on' ? 'translate-x-6' : 'translate-x-0'}`} />
            </button>
          </div>
        </div>
            </div>
          )}

          {showSec('sec-llama') && (
            <div className="space-y-4">
        {/* CARD MOTORE LLAMA.CPP BOOTSTRAPPER */}
        <div id="sec-llama" className="space-y-3 p-4 rounded-3xl bg-white border border-[#ECE9E2] shadow-[0_1px_2px_rgba(16,16,16,0.04)] scroll-mt-6">
          <div className="flex items-center justify-between border-b border-[#ECE9E2] pb-2">
            <div className="flex items-center gap-2">
              <Cpu className="h-4 w-4 text-emerald-700" />
              <span className="text-xs font-semibold text-zinc-800">Motore Inferenza Locale (llama.cpp)</span>
            </div>
            <span
              className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${
                status?.llama_engine?.installed ? 'bg-emerald-500/15 text-emerald-700 border border-emerald-500/30' : 'bg-amber-500/15 text-amber-700 border border-amber-500/30'
              }`}
            >
              {status?.llama_engine?.installed ? 'Installato' : 'Da scaricare'}
            </span>
          </div>
          <p className="text-[11px] text-zinc-600">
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
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600/20 hover:bg-emerald-600/30 border border-emerald-500/40 text-emerald-700 text-xs font-medium transition-colors cursor-pointer disabled:opacity-50"
            >
              <Download className="h-3.5 w-3.5" />
              <span>{status?.llama_engine?.installed ? 'Aggiorna llama.cpp' : 'Scarica llama.cpp ora'}</span>
            </button>
            {status?.llama_engine?.status === 'downloading' && (
              <span className="text-[11px] text-amber-700 font-mono">{status.llama_engine.progress_pct}%</span>
            )}
          </div>

          {(gpuTelemetry?.vram_warning || status?.gpu?.vram_warning) && (
            <div className="flex items-start justify-between gap-2 p-2.5 rounded-xl bg-amber-50/90 border border-amber-500/40 text-[11px] text-amber-900">
              <div className="flex items-start gap-1.5 min-w-0">
                <AlertTriangle className="h-3.5 w-3.5 text-amber-600 shrink-0 mt-0.5" />
                <span>{gpuTelemetry?.vram_warning || status?.gpu?.vram_warning}</span>
              </div>
              <button
                type="button"
                onClick={onUnloadGpuAll}
                className="px-2 py-0.5 rounded bg-amber-600/15 hover:bg-amber-600/25 border border-amber-500/40 text-amber-900 text-[10px] font-semibold shrink-0 cursor-pointer"
              >
                Libera VRAM
              </button>
            </div>
          )}

          {/* PROFILO HARDWARE & OTTIMIZZAZIONI QWEN4 / LLAMA.CPP */}
          <div className="pt-2 border-t border-[#ECE9E2] space-y-2.5">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <span className="text-[11px] font-semibold text-zinc-800">
                Profilo Hardware &amp; Flag Avvio (universale V100 / RTX / Apple / CPU)
              </span>
              <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-[#F3F1EA] text-zinc-700 border border-[#ECE9E2]">
                {gpuTelemetry?.compute_cap || status?.gpu?.compute_cap
                  ? `CUDA sm_${(gpuTelemetry?.compute_cap || status?.gpu?.compute_cap || '').replace('.', '')}`
                  : (gpuTelemetry?.gpu_name || status?.gpu?.name || 'Auto')}
                {activeModelInfo?.runtime_profile ? ` • ${activeModelInfo.runtime_profile}` : ''}
              </span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
              <label className="block space-y-1">
                <span className="text-[10px] font-medium text-zinc-600">Flash Attention (-fa)</span>
                <select
                  value={settings.llama_flash_attn || 'auto'}
                  onChange={e => setSettings(prev => ({ ...prev, llama_flash_attn: e.target.value as 'auto' | 'on' | 'off' }))}
                  className="w-full bg-[#FBFAF7] border border-[#ECE9E2] rounded-lg px-2 py-1.5 text-[11px] text-zinc-800"
                >
                  <option value="auto">Auto (on su GPU sm_70+ / Metal)</option>
                  <option value="on">Sempre Attivo (-fa on)</option>
                  <option value="off">Disattivo (-fa off)</option>
                </select>
              </label>
              <label className="block space-y-1">
                <span className="text-[10px] font-medium text-zinc-600">KV Cache Quant (-ctk / -ctv)</span>
                <select
                  value={settings.llama_kv_cache || 'auto'}
                  onChange={e => setSettings(prev => ({ ...prev, llama_kv_cache: e.target.value as 'auto' | 'f16' | 'q8_0' | 'q4_0' }))}
                  className="w-full bg-[#FBFAF7] border border-[#ECE9E2] rounded-lg px-2 py-1.5 text-[11px] text-zinc-800"
                >
                  <option value="auto">Auto (q8_0 su ctx ≥ 16K)</option>
                  <option value="q8_0">Q8_0 (risparmia VRAM)</option>
                  <option value="f16">FP16 (massima precisione)</option>
                  <option value="q4_0">Q4_0 (ultra compatto)</option>
                </select>
              </label>
              <label className="block space-y-1">
                <span className="text-[10px] font-medium text-zinc-600">Qwen4 PLE &amp; Draft-MTP</span>
                <select
                  value={settings.llama_ple_mtp || 'auto'}
                  onChange={e => setSettings(prev => ({ ...prev, llama_ple_mtp: e.target.value as 'auto' | 'on' | 'off' }))}
                  className="w-full bg-[#FBFAF7] border border-[#ECE9E2] rounded-lg px-2 py-1.5 text-[11px] text-zinc-800"
                >
                  <option value="auto">Auto (PLE mmap + Draft-MTP)</option>
                  <option value="on">Forza PLE / MTP Attivi</option>
                  <option value="off">Disattiva PLE / MTP</option>
                </select>
              </label>
            </div>
            <div className="flex items-end gap-2 flex-wrap sm:flex-nowrap">
              <label className="block flex-1 min-w-0 space-y-1">
                <span className="text-[10px] font-medium text-zinc-600">Argomenti Extra CLI (opzionale)</span>
                <input
                  type="text"
                  value={settings.llama_extra_args || ''}
                  onChange={e => setSettings(prev => ({ ...prev, llama_extra_args: e.target.value }))}
                  placeholder="es. --batch-size 2048 --ubatch-size 512"
                  className="w-full bg-[#FBFAF7] border border-[#ECE9E2] rounded-lg px-2.5 py-1.5 text-[11px] font-mono text-zinc-800"
                />
              </label>
              <button
                type="button"
                disabled={savingSettings}
                onClick={() => onSaveGlobalSettings(settings)}
                className="px-3 py-1.5 rounded-lg bg-zinc-900 hover:bg-zinc-800 text-white text-[11px] font-semibold shrink-0 cursor-pointer disabled:opacity-50"
              >
                {savingSettings ? 'Salvo...' : 'Applica Profilo'}
              </button>
            </div>
          </div>

          {ggufCatalog.length > 0 && (
            <div className="pt-2 border-t border-[#ECE9E2] space-y-2">
              <div className="flex items-center justify-between text-[11px] text-zinc-700 font-medium">
                <span>Modelli Chat GGUF (Download automatico):</span>
                <button type="button" onClick={onFetchGgufCatalog} className="text-[10px] text-emerald-700 hover:underline">
                  Aggiorna
                </button>
              </div>
              {ggufDownload?.status === 'downloading' && (
                <div className="p-2 rounded-lg bg-emerald-50/80 border border-emerald-500/30 text-[11px] text-emerald-700 font-mono">
                  {ggufDownload.message || `Download in corso: ${ggufDownload.progress_pct}%`}
                </div>
              )}
              <div className="space-y-1.5">
                {ggufCatalog.map(item => (
                  <div key={item.id} className="flex items-center justify-between gap-2 p-2 rounded-lg bg-white border border-[#ECE9E2] text-[11px]">
                    <div className="min-w-0">
                      <div className="font-medium text-zinc-800 truncate">{item.name}</div>
                      <div className="text-[10px] text-zinc-500">{item.badge} • {item.size_gb} GB</div>
                    </div>
                    {item.is_downloaded ? (
                      <span className="px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-700 border border-emerald-500/30 text-[10px] shrink-0">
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
                        className="px-2.5 py-1 rounded bg-emerald-600/20 hover:bg-emerald-600/30 border border-emerald-500/40 text-emerald-700 text-[10px] shrink-0 disabled:opacity-40"
                      >
                        Scarica
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="pt-2 border-t border-[#ECE9E2]">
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

          <div className="pt-2 border-t border-[#ECE9E2] space-y-1 text-[11px] text-zinc-600">
            <div>
              📱 Dispositivo rilevato: <strong className="text-zinc-800">{clientDevice.name}</strong> ({clientDevice.ramGb} GB RAM •{' '}
              {clientDevice.webgpuSupported ? 'WebGPU attivo' : 'WebGPU richiede HTTPS'})
            </div>
            {status?.tailscale_dns && !status?.https_configured && (
              <div className="text-[10px] text-amber-700">
                🔒 Per sbloccare WebGPU + modello esatto su smartphone via Tailscale: avvia con HTTPS (`python backend/run_server.py --https`).
              </div>
            )}
          </div>
        </div>
            </div>
          )}

          {showSec('sec-media') && (
            hasPro('media') ? (
            <div className="space-y-4">
        {/* CARD MOTORE MEDIA DIFFUSERS + PYTORCH CUDA */}
        <div id="sec-media" className="space-y-3 p-4 rounded-3xl bg-white border border-[#ECE9E2] shadow-[0_1px_2px_rgba(16,16,16,0.04)] scroll-mt-6">
          <div className="flex items-center justify-between border-b border-[#ECE9E2] pb-2">
            <div className="flex items-center gap-2">
              <ImageIcon className="h-4 w-4 text-blue-700" />
              <span className="text-xs font-semibold text-zinc-800">Motore Immagini Standalone (PyTorch CUDA + Diffusers)</span>
            </div>
            <span
              className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${
                status?.media_engine?.installed ? 'bg-emerald-500/15 text-emerald-700 border border-emerald-500/30' : 'bg-amber-500/15 text-amber-700 border border-amber-500/30'
              }`}
            >
              {status?.media_engine?.installed ? 'Installato' : 'Da installare'}
            </span>
          </div>
          <p className="text-[11px] text-zinc-600">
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
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-blue-600/10 hover:bg-[#2563EB]/30 border border-blue-600/40 text-blue-700 text-xs font-medium transition-colors cursor-pointer disabled:opacity-50"
            >
              <Download className="h-3.5 w-3.5" />
              <span>{status?.media_engine?.installed ? 'Reinstalla PyTorch CUDA' : 'Scarica PyTorch CUDA + Diffusers'}</span>
            </button>
            {['checking', 'creating_env', 'installing_torch', 'installing_diffusers', 'verifying'].includes(status?.media_engine?.status || '') && (
              <span className="text-[11px] text-blue-700 font-mono">{status?.media_engine?.progress_pct || 0}%</span>
            )}
          </div>
        </div>
            </div>
            ) : (
              <ProSettingsCard
                id="sec-media"
                title={L('Motore Media Studio (Diffusers + PyTorch CUDA)', 'Media Studio Engine (Diffusers + PyTorch CUDA)')}
                description={L(
                  'Generazione immagini locale standalone con FLUX, Qwen-Image, LoRA e inpainting.',
                  'Standalone local image generation with FLUX, Qwen-Image, LoRA and inpainting.',
                )}
              />
            )
          )}

          {showSec('sec-voce') && (
            <div className="space-y-4">
          {/* LINGUA & VOCE AI MULTILINGUA */}
          <div id="sec-voce" className="space-y-3 p-4 rounded-3xl bg-white border border-[#ECE9E2] shadow-[0_1px_2px_rgba(16,16,16,0.04)] scroll-mt-6">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs font-semibold text-zinc-800">
                <Volume2 className="h-4 w-4 text-blue-700" />
                Lingua & Voce AI (Edge Neural / Qwen3-TTS GPU)
              </div>
              <div className="flex items-center gap-1.5">
                <button
                  type="button"
                  onClick={() => setVoiceManagerOpen(true)}
                  className="text-[11px] px-2.5 py-1 rounded-lg bg-[#F3F1EA] hover:bg-[#ECE9E2] text-zinc-800 cursor-pointer"
                >
                  Gestisci voci
                </button>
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
                className="text-[11px] px-2.5 py-1 rounded-lg bg-[#2563EB]/25 hover:bg-[#2563EB]/40 text-blue-700 cursor-pointer flex items-center gap-1"
              >
                <Volume2 className="h-3 w-3" />
                Prova voce
              </button>
              </div>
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
                className="w-full bg-[#FBFAF7] border border-[#ECE9E2] rounded-xl px-3 py-2 text-xs text-zinc-800 focus:outline-none focus:border-purple-400"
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
                className="w-full bg-[#FBFAF7] border border-[#ECE9E2] rounded-xl px-3 py-2 text-xs text-zinc-800 focus:outline-none focus:border-purple-400"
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

          {/* SMART ROUTER + PERSONA (Fase 5) */}
          <div className="pt-3 border-t border-[#ECE9E2] space-y-3">
            <div className="flex items-center justify-between">
              <div className="space-y-0.5">
                <div className="flex items-center gap-2 text-xs font-semibold text-zinc-800">
                  <Zap className="h-4 w-4 text-emerald-700" />
                  Smart Router Automatico
                </div>
                <p className="text-[11px] text-zinc-600">
                  Instrada ogni messaggio al modello locale più adatto (visione, codice, testi lunghi o conversazione veloce).
                </p>
              </div>
              <button
                type="button"
                onClick={() => onQuickToggleSetting({ smart_router: settings.smart_router === 'on' ? 'off' : 'on' })}
                className={`w-12 h-6 rounded-full transition-colors relative p-0.5 cursor-pointer shrink-0 ${
                  settings.smart_router === 'on' ? 'bg-emerald-600' : 'bg-[#F3F1EA]'
                }`}
              >
                <div className={`w-5 h-5 rounded-full bg-white transition-transform ${settings.smart_router === 'on' ? 'translate-x-6' : 'translate-x-0'}`} />
              </button>
            </div>

            <div className="space-y-1.5">
              <div className="flex items-center gap-2 text-xs font-semibold text-zinc-800">
                <Sparkles className="h-4 w-4 text-purple-700" />
                Persona dell'Assistente
              </div>
              <p className="text-[11px] text-zinc-600">
                Imposta il tono e il ruolo predefinito per tutte le chat.
              </p>
              <select
                value={settings.persona || 'default'}
                onChange={e => onQuickToggleSetting({ persona: e.target.value })}
                className="w-full bg-[#FBFAF7] border border-[#ECE9E2] rounded-xl px-3 py-2 text-xs text-zinc-800 focus:outline-none focus:border-purple-400"
              >
                {(status?.personas && status.personas.length > 0
                  ? status.personas
                  : [
                      { id: 'default', label: 'Predefinita', description: 'Assistente generale OmniLocal', local_only: false, tier: 'free' },
                      { id: 'salute', label: '🩺 Salute', description: 'Referti medici, esami e sintomi (100% locale)', local_only: true, tier: 'free' },
                      { id: 'coach', label: '🏋️ Personal Trainer', description: 'Allenamenti, carichi e recupero', local_only: true, tier: 'free' },
                      { id: 'casa', label: '🏠 Casa', description: 'Domotica, stanze e routine', local_only: false, tier: 'paid' },
                      { id: 'mail', label: '📬 Mail & Agenda', description: 'Email e scadenze (solo locale)', local_only: true, tier: 'paid' },
                      { id: 'assistente', label: 'Assistente personale', description: 'Pratico e orientato all\'azione', local_only: false, tier: 'free' },
                      { id: 'programmatore', label: '💻 Programmatore senior', description: 'Codice completo e commentato', local_only: false, tier: 'free' },
                    ]
                ).map(p => (
                  <option key={p.id} value={p.id}>
                    {p.label}{p.description ? ` — ${p.description}` : ''}{p.local_only ? ' 🔒' : ''}
                  </option>
                ))}
              </select>
              {status?.licensing && (
                <p className="text-[10px] text-zinc-500">
                  Licenza: <span className="font-mono font-semibold text-emerald-700">{status.licensing.tier}</span> ({status.licensing.dev_unlock ? 'tutti i profili sbloccati in test' : 'modalità strict'})
                </p>
              )}
            </div>
          </div>
            </div>
          )}

          {showSec('sec-memoria') && (
            hasPro('memory') ? (
            <div className="space-y-4">
          {/* MEMORIA PERSISTENTE GLOBALE */}
          <div id="sec-memoria" className="space-y-3 p-4 rounded-3xl bg-white border border-[#ECE9E2] shadow-[0_1px_2px_rgba(16,16,16,0.04)] scroll-mt-6">
            <div className="flex items-center justify-between">
              <div className="space-y-0.5">
                <div className="flex items-center gap-2 text-xs font-semibold text-zinc-800">
                  <Layers className="h-4 w-4 text-blue-700" />
                  Memoria Persistente Cross-Chat & Progetti
                </div>
                <p className="text-[11px] text-zinc-600">
                  Ricorda automaticamente fatti, identità, preferenze e decisioni tra tutte le chat e tutti i progetti.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSettings({ ...settings, memory_enabled: settings.memory_enabled === 'off' ? 'on' : 'off' })}
                className={`w-12 h-6 rounded-full transition-colors relative p-0.5 cursor-pointer shrink-0 ${
                  settings.memory_enabled !== 'off' ? 'bg-[#2563EB]' : 'bg-[#F3F1EA]'
                }`}
              >
                <div className={`w-5 h-5 rounded-full bg-white transition-transform ${settings.memory_enabled !== 'off' ? 'translate-x-6' : 'translate-x-0'}`} />
              </button>
            </div>

            {/* MOTORE MEMORIA V2 IBRIDO (FTS5 + E5 + SUPERSEDE) */}
            <div className="flex items-center justify-between gap-3 pt-2 border-t border-[#F3F1EA]">
              <div className="space-y-0.5">
                <div className="flex items-center gap-2 text-xs font-semibold text-zinc-800 flex-wrap">
                  <Sparkles className="h-3.5 w-3.5 text-[var(--ol-accent)]" />
                  Motore Memoria v2 Ibrido (FTS5 + E5 + Supersede)
                  <span className="text-[10px] px-2 py-0.5 rounded-full bg-[#F3F1EA] text-[var(--ol-accent)] border border-[#ECE9E2] font-medium">
                    Consigliato
                  </span>
                  <HelpPopover
                    title="Come funziona Memoria v2 e Auto-Compattazione"
                    summary="La Memoria v2 combina ricerca testuale FTS5 e vettori semantici locali (100% su CPU, 0 MB VRAM) e sostituisce automaticamente i vecchi fatti quando li correggi."
                    steps={[
                      'Scrivi in chat "Ricordati che..." oppure tagga un agente (es. "@coach mi alleno 4 volte a settimana"): vedrai comparire una pillola sotto la risposta con Modifica / Annulla in 1 click.',
                      'I ricordi sono organizzati per ambito (Globale, Progetto, Dominio agente) e richiamati solo quando pertinenti.',
                      'Se una chat diventa molto lunga, OmniLocal compatta automaticamente i turni più vecchi mantenendo i file discussi e gli ultimi 10 messaggi.',
                    ]}
                  />
                </div>
                <p className="text-[11px] text-zinc-600">
                  Ricerca semantica calibrata per scope (Globale / Progetto / Agente), correzioni automatiche dei vecchi fatti e pillole trasparenti in chat.
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSettings({ ...settings, memory_v2_live: settings.memory_v2_live === 'off' ? 'on' : 'off' })}
                className={`w-12 h-6 rounded-full transition-colors relative p-0.5 cursor-pointer shrink-0 ${
                  settings.memory_v2_live !== 'off' ? 'bg-[#2563EB]' : 'bg-[#F3F1EA]'
                }`}
              >
                <div className={`w-5 h-5 rounded-full bg-white transition-transform ${settings.memory_v2_live !== 'off' ? 'translate-x-6' : 'translate-x-0'}`} />
              </button>
            </div>

            <div className="bg-[#FBFAF7] border border-[#ECE9E2] rounded-xl p-3 space-y-2.5">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className="text-[11px] font-medium text-zinc-700">
                    {loadingMemories ? 'Caricamento memoria...' : `${memories.length} ricordi • ${memorySummaries.length} sessioni`}
                  </span>
                  <span className={`text-[10px] px-1.5 py-0.5 rounded font-mono ${vectorStatus?.neural_ready ? 'bg-emerald-500/15 text-emerald-700' : 'bg-blue-500/15 text-blue-700'}`}>
                    {vectorStatus?.neural_ready ? `Vettori: ${vectorStatus.neural_model} (384d)` : 'Vettori: Ibrido Multilingua'}
                  </span>
                </div>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={onReindexProjectsMemory}
                    disabled={reindexingProjects}
                    className="text-[11px] px-2 py-1 rounded-lg bg-blue-50/80 hover:bg-purple-800/60 text-blue-700 cursor-pointer flex items-center gap-1 disabled:opacity-50"
                  >
                    <FolderGit2 className="h-3 w-3" />
                    {reindexingProjects ? 'Indicizzo...' : 'Indicizza Progetti'}
                  </button>
                  <button
                    type="button"
                    onClick={onFetchMemories}
                    className="text-[11px] px-2 py-1 rounded-lg bg-[#F3F1EA] hover:bg-[#ECE9E2] text-zinc-700 cursor-pointer flex items-center gap-1"
                  >
                    <RefreshCw className="h-3 w-3" />
                    Aggiorna
                  </button>
                  {memories.length > 0 && (
                    <button
                      type="button"
                      onClick={onClearMemories}
                      className="text-[11px] px-2 py-1 rounded-lg bg-red-50/80 hover:bg-red-50/80 text-red-700 cursor-pointer flex items-center gap-1"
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
                  placeholder="Aggiungi un ricordo permanente (es. Mi chiamo Mario, usa porte alte...)"
                  className="flex-1 bg-white border border-[#ECE9E2] rounded-lg px-2.5 py-1.5 text-xs text-zinc-800 placeholder-zinc-400 focus:outline-none focus:border-purple-400"
                />
                <button
                  type="button"
                  onClick={onAddMemory}
                  disabled={!newMemoryText.trim()}
                  className="px-3 py-1.5 rounded-lg bg-[#2563EB] hover:bg-blue-700 disabled:opacity-40 text-xs font-medium text-white cursor-pointer flex items-center gap-1"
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
                    className="w-full bg-white border border-[#ECE9E2] rounded-lg pl-8 pr-2.5 py-1 text-[11px] text-zinc-800 placeholder-zinc-400 focus:outline-none focus:border-purple-400"
                  />
                </div>
              )}

              <div className="max-h-48 overflow-y-auto space-y-1.5 pr-1">
                {memories
                  .filter(m => !memoryFilter.trim() || m.content.toLowerCase().includes(memoryFilter.toLowerCase()) || (m.project_name || '').toLowerCase().includes(memoryFilter.toLowerCase()))
                  .map(m => (
                    <div key={m.id} className="flex items-start justify-between gap-2 bg-white border border-[#ECE9E2] rounded-lg px-2.5 py-1.5">
                      <div className="space-y-0.5 min-w-0">
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <span className="text-[10px] uppercase tracking-wider px-1.5 py-0.5 rounded bg-blue-600/10 text-blue-700 font-medium">{m.category}</span>
                          <span className="text-[10px] px-1.5 py-0.5 rounded bg-[#F3F1EA] text-zinc-600">{m.project_name ? `Progetto: ${m.project_name}` : 'Globale'}</span>
                        </div>
                        <p className="text-xs text-zinc-800 break-words">{m.content}</p>
                      </div>
                      <button type="button" onClick={() => onDeleteMemory(m.id)} title="Elimina ricordo" className="p-1 text-zinc-500 hover:text-red-700 cursor-pointer shrink-0">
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
            ) : (
              <ProSettingsCard
                id="sec-memoria"
                title={L('Memoria Persistente Cross-Chat & Progetti (v2 + RAG)', 'Persistent Cross-Chat & Project Memory (v2 + RAG)')}
                description={L(
                  'Ricorda automaticamente fatti, preferenze e decisioni con ricerca semantica FTS5 + embeddings neurali ed export cifrato.',
                  'Automatically remembers facts, preferences and decisions with FTS5 + neural embeddings search and encrypted export.',
                )}
              />
            )
          )}

          {showSec('sec-agent') && (
            hasPro('agents') ? (
            <div className="space-y-4">
          {/* SUPERVISIONE TASK AUTONOMI (/loop) */}
          <div id="sec-agent" className="space-y-3 p-4 rounded-3xl bg-white border border-[#ECE9E2] shadow-[0_1px_2px_rgba(16,16,16,0.04)] scroll-mt-6">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <div className="flex items-center gap-2 text-xs font-semibold text-zinc-800 flex-wrap">
                <RefreshCw className="h-4 w-4 text-[var(--ol-accent)]" />
                Supervisione Task Autonomi (<code className="font-mono text-[var(--ol-accent)]">/loop</code>)
                <HelpPopover
                  title="Come funziona /loop e la Supervisione"
                  summary="Quando lanci un obiettivo complesso scrivendo /loop in chat, il modello locale lavora gratis sui file e sui comandi; il supervisore interviene solo se rileva uno stallo o alla verifica finale."
                  steps={[
                    'Supervisore API automatico: chiama il modello configurato in Impostazioni → API e Provider solo in caso di blocco o review finale.',
                    'Supervisore CLI / Inbox esterna: scrive la richiesta di aiuto in H1.md e attende la risposta R1.md da un agente CLI esterno (Codex, Claude, Gemini CLI o script).',
                    'Per assegnare un motore fisso (Locale / API / CLI) a un singolo agente, usa invece la scheda Agenti nella barra laterale.',
                  ]}
                />
              </div>
              <span className="text-[10px] font-mono text-zinc-500">
                Worker locale + Supervisore selettivo
              </span>
            </div>
            <p className="text-[11px] text-zinc-600">
              Nei task lunghi eseguiti con <code className="font-mono">/loop</code>, il modello locale svolge il lavoro su file e comandi a costo zero; il supervisore interviene solo se il worker si blocca o per il controllo finale.
              Per scegliere se un <strong>singolo agente</strong> (es. <code className="font-mono">@coder</code>, <code className="font-mono">@salute</code>, <code className="font-mono">@coach</code>) usa Modello Locale, API o CLI, configuralo direttamente nella sezione <strong>Agenti</strong>.
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => onQuickToggleSetting({ loop_supervisor_mode: 'openrouter' })}
                className={`p-3 rounded-xl border text-left transition-all cursor-pointer ${
                  (settings.loop_supervisor_mode || 'openrouter') === 'openrouter'
                    ? 'ol-nav-active border-[var(--ol-accent)]'
                    : 'bg-[#FBFAF7] border-[#ECE9E2] text-zinc-600 hover:text-zinc-900'
                }`}
              >
                <div className="text-xs font-semibold">Supervisore API automatico</div>
                <div className="text-[10px] opacity-80 mt-0.5">
                  Chiama automaticamente il provider API configurato ({settings.api_model || 'API esterna'}) solo in caso di stallo o revisione finale.
                </div>
              </button>
              <button
                type="button"
                onClick={() => onQuickToggleSetting({ loop_supervisor_mode: 'inbox' })}
                className={`p-3 rounded-xl border text-left transition-all cursor-pointer ${
                  settings.loop_supervisor_mode === 'inbox'
                    ? 'ol-nav-active border-[var(--ol-accent)]'
                    : 'bg-[#FBFAF7] border-[#ECE9E2] text-zinc-600 hover:text-zinc-900'
                }`}
              >
                <div className="text-xs font-semibold">Supervisore CLI / Inbox esterna</div>
                <div className="text-[10px] opacity-80 mt-0.5">
                  Scrive la richiesta su file condiviso (<code className="font-mono">H1.md / R1.md</code>) per farti revisionare il blocco da un agente CLI o editor esterno (Codex CLI, Claude Code, Gemini CLI, script).
                </div>
              </button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
              <select
                value={settings.loop_worker_provider || 'auto'}
                onChange={e => onQuickToggleSetting({ loop_worker_provider: e.target.value as any })}
                className="bg-white border border-[#ECE9E2] rounded-lg px-2.5 py-1.5 text-xs text-zinc-800"
              >
                <option value="auto">Worker: Auto (Motore locale attivo → GPU)</option>
                <option value="strata">Worker: Solo Strata locale</option>
                <option value="local">Worker: Solo GPU Locale (llama.cpp)</option>
                <option value="api">Worker: Solo API Esterna</option>
              </select>
              <select
                value={settings.loop_max_corrections || 2}
                onChange={e => onQuickToggleSetting({ loop_max_corrections: parseInt(e.target.value) })}
                className="bg-white border border-[#ECE9E2] rounded-lg px-2.5 py-1.5 text-xs text-zinc-800"
              >
                <option value={1}>Escalation supervisore: max 1 correzione</option>
                <option value={2}>Escalation supervisore: max 2 correzioni (Standard)</option>
                <option value={3}>Escalation supervisore: max 3 correzioni</option>
              </select>
            </div>
            <div className="flex items-center justify-between gap-3 rounded-xl border border-[#ECE9E2] bg-[#FBFAF7] px-3 py-2.5">
              <div>
                <div className="text-xs font-semibold text-zinc-800">Consulente per agente computer-use</div>
                <div className="text-[10px] text-zinc-500 mt-0.5">
                  Se il controllo schermo entra in loop, chiede una diagnosi al provider secondario scelto qui sotto.
                </div>
              </div>
              <button
                type="button"
                onClick={() => onQuickToggleSetting({ computer_advisor_enabled: (settings.computer_advisor_enabled || 'on') === 'on' ? 'off' : 'on' })}
                className={`shrink-0 rounded-full px-3 py-1.5 text-[11px] font-semibold cursor-pointer transition-colors ${
                  (settings.computer_advisor_enabled || 'on') === 'on'
                    ? 'ol-btn-primary'
                    : 'bg-zinc-200 text-zinc-600 hover:bg-zinc-300'
                }`}
              >
                {(settings.computer_advisor_enabled || 'on') === 'on' ? 'Attivo' : 'Spento'}
              </button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
              <label className="flex flex-col gap-1">
                <span className="text-[10px] font-semibold text-zinc-500 uppercase tracking-wide">Provider agente computer-use</span>
                <select
                  value={settings.computer_agent_provider || 'auto'}
                  onChange={e => onQuickToggleSetting({ computer_agent_provider: e.target.value as any })}
                  className="bg-white border border-[#ECE9E2] rounded-lg px-2.5 py-1.5 text-xs text-zinc-800"
                >
                  <option value="auto">Auto (segue il provider attivo)</option>
                  <option value="local">Locale GPU (llama.cpp)</option>
                  <option value="strata">Strata locale</option>
                  <option value="api">API Esterna</option>
                </select>
              </label>
              <label className="flex flex-col gap-1">
                <span className="text-[10px] font-semibold text-zinc-500 uppercase tracking-wide">Provider consulente</span>
                <select
                  value={settings.computer_advisor_provider || 'api'}
                  onChange={e => onQuickToggleSetting({ computer_advisor_provider: e.target.value as any })}
                  className="bg-white border border-[#ECE9E2] rounded-lg px-2.5 py-1.5 text-xs text-zinc-800"
                >
                  <option value="api">API Esterna (chiave cifrata)</option>
                  <option value="strata">Strata locale</option>
                  <option value="local">Locale GPU (llama.cpp)</option>
                </select>
              </label>
            </div>
            <p className="text-[10px] text-zinc-500">
              Ogni agente può usare un provider diverso: la chat e gli altri agenti continuano col provider attivo senza spegnere Locale o Strata.
            </p>
            <div className="pt-2 border-t border-[#ECE9E2]">
          <AgentPermissionControls
            settings={settings}
            setSettings={setSettings}
            hostCaps={hostCaps}
            phoneFullAccess={phoneFullAccess}
            setPhoneFullAccess={setPhoneFullAccess}
          />
          </div>
          </div>
            </div>
            ) : (
              <ProSettingsCard
                id="sec-agent"
                title={L('Agenti Autonomi, Controllo PC & Loop (/loop)', 'Autonomous Agents, PC Control & /loop')}
                description={L(
                  'Supervisione task autonomi /loop, controllo mouse/tastiera desktop, permessi agente avanzati e scheduler.',
                  'Autonomous /loop supervision, desktop mouse/keyboard control, advanced agent permissions and scheduler.',
                )}
              />
            )
          )}

          {showSec('sec-appfactory') && (
            hasPro('apps') ? (
            <div className="space-y-4">
              <div id="sec-appfactory" className="space-y-3 p-4 rounded-3xl bg-white border border-[#ECE9E2] shadow-[0_1px_2px_rgba(16,16,16,0.04)] scroll-mt-6">
                <div className="flex items-center gap-2 text-xs font-semibold text-zinc-800">
                  <ShieldAlert className="h-4 w-4 text-amber-700" />
                  {L('App Factory — consenso e sicurezza', 'App Factory — consent and security')}
                </div>
                <p className="text-[11px] text-zinc-600">
                  {L(
                    "Le app generate eseguono HTML/JS nel tuo browser con la stessa origine di OmniLocal. Possono leggere il token API locale, chiamare le API e accedere allo stato condiviso: non sono un sandbox separato. Aprile solo se ti fidi del codice.",
                    "Generated apps run HTML/JS in your browser with the same origin as OmniLocal. They can read the local API token, call APIs and access shared state: they are not a separate sandbox. Open them only if you trust the code.",
                  )}
                </p>
                <div className="flex items-center justify-between gap-3 rounded-xl border border-[#ECE9E2] bg-[#FBFAF7] px-3 py-2.5">
                  <div>
                    <div className="text-xs font-semibold text-zinc-800">
                      {L('Consenti App Factory', 'Allow App Factory')}
                    </div>
                    <div className="text-[10px] text-zinc-500 mt-0.5">
                      {L(
                        "Se disattivato, prima di aprire un'app generata compare un avviso con richiesta di consenso.",
                        "When off, a warning asks for consent before opening a generated app.",
                      )}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => setAllowAppFactory(!allowAppFactory)}
                    aria-pressed={allowAppFactory}
                    className={`shrink-0 rounded-full px-3 py-1.5 text-[11px] font-semibold cursor-pointer transition-colors ${
                      allowAppFactory
                        ? 'bg-emerald-600 text-white hover:bg-emerald-700'
                        : 'bg-zinc-200 text-zinc-700 hover:bg-zinc-300'
                    }`}
                  >
                    {allowAppFactory ? L('Attivo', 'On') : L('Disattivato', 'Off')}
                  </button>
                </div>
                <p className="text-[11px] text-zinc-500">
                  {L('Dettagli tecnici e limiti noti in ', 'Technical details and known limits in ')}
                  <code className="font-mono">docs/APP_FACTORY_SECURITY.md</code>.
                </p>
              </div>
            </div>
            ) : (
              <ProSettingsCard
                id="sec-appfactory"
                title={L('App Factory — micro-app web interne', 'App Factory — internal web micro-apps')}
                description={L(
                  'Crea, modifica ed esegui micro-app web interne (Spese, Allenamento, Dispensa e app custom) con stato condiviso.',
                  'Create, edit and run internal web micro-apps (Expenses, Workout, Pantry and custom apps) with shared state.',
                )}
              />
            )
          )}

          {showSec('sec-backup') && (
            <div className="space-y-4">
        {/* BACKUP E RIPRISTINO DATI */}
        <div id="sec-backup" className="space-y-3 p-4 rounded-3xl bg-white border border-[#ECE9E2] shadow-[0_1px_2px_rgba(16,16,16,0.04)] scroll-mt-6">
          <div className="space-y-0.5">
            <div className="flex items-center gap-2 text-xs font-semibold text-zinc-800">
              <DatabaseBackup className="h-4 w-4 text-blue-700" />
              Backup & Ripristino Dati
            </div>
            <p className="text-[11px] text-zinc-600">
              Esporta database e configurazione in un file .zip, o ripristina un backup precedente.
              Il ripristino crea automaticamente un backup di sicurezza (.bak) del database attuale.
            </p>
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            <button
              type="button"
              onClick={handleExportBackup}
              disabled={backupBusy !== 'idle'}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#2563EB] hover:bg-blue-700 disabled:opacity-40 text-xs font-medium text-white transition-colors cursor-pointer"
            >
              <Download className="h-3.5 w-3.5" />
              <span>{backupBusy === 'exporting' ? 'Esportazione...' : 'Esporta backup (.zip)'}</span>
            </button>
            <button
              type="button"
              onClick={() => backupFileInputRef.current?.click()}
              disabled={backupBusy !== 'idle'}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-white hover:bg-[#F3F1EA] border border-[#ECE9E2] text-zinc-700 text-xs font-medium transition-colors cursor-pointer disabled:opacity-40"
            >
              <Upload className="h-3.5 w-3.5 text-emerald-700" />
              <span>{backupBusy === 'restoring' ? 'Ripristino...' : 'Ripristina da backup'}</span>
            </button>
            <input
              ref={backupFileInputRef}
              type="file"
              accept=".zip,application/zip"
              className="hidden"
              onChange={e => {
                const f = e.target.files?.[0];
                e.target.value = '';
                if (f) void handleRestoreBackup(f);
              }}
            />
            {backupMsg && (
              <span className={`text-[11px] font-semibold ${backupMsg.kind === 'ok' ? 'text-emerald-700' : 'text-red-700'}`}>
                {backupMsg.text}
              </span>
            )}
          </div>
        </div>
            </div>
          )}
        </div>
      </div>

      {/* MODALI PAIRING QR & GESTIONE VOCI */}
      <VoiceManagerModal
        open={voiceManagerOpen}
        onClose={() => setVoiceManagerOpen(false)}
        getApi={getApi}
      />
      <PairingQr open={showPairingQr} onClose={() => setShowPairingQr(false)} serverUrl={serverUrl} />
      <PairingScan
        open={showPairingScan}
        onClose={() => setShowPairingScan(false)}
        onPaired={(p: PairingPayload) => {
          setServerUrl(p.url);
          if (p.token) {
            setApiToken(p.token);
            setApiTokenDraft(p.token);
            setApiTokenSaved(true);
          }
          setPairingMsg(p.token ? '✓ Pairing riuscito: server e token configurati.' : '✓ Pairing riuscito: indirizzo server configurato.');
          window.setTimeout(() => setPairingMsg(null), 6000);
          setShowPairingScan(false);
          onAutoDetectServer(p.url);
        }}
      />
    </div>
  );
}
