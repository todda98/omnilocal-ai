import React, { useState, useEffect, useRef, useMemo } from 'react';
import {
  MessageSquare,
  Image as ImageIcon,
  FolderGit2,
  Plus,
  Send,
  Square,
  Copy,
  Check,
  ChevronDown,
  ChevronRight,
  Menu,
  X,
  Trash2,
  Edit2,
  Cpu,
  Sparkles,
  Terminal,
  ShieldCheck,
  Server,
  Sliders,
  Globe,
  Lock,
  Unlock,
  Code2,
  Download,
  RefreshCw,
  Wand2,
  Layers,
  SlidersHorizontal,
  Upload,
  Smartphone,
  HardDrive,
  Settings,
  Zap,
  CheckCircle2,
  Folder,
  FileCode,
  GitBranch,
  Star,
  Search,
  Monitor,
  Wifi,
  Radio,
  AlertCircle,
  Mic,
  AudioWaveform,
  Volume2,
  VolumeX
} from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  detectClientHardware,
  runWebLlmStream,
  WEBLLM_DEVICE_MODELS,
  type ClientHardwareInfo,
} from './webllm';
import { ModelDiscoverBar } from './ModelDiscoverBar';
import { MeshPanel } from './MeshPanel';
import { VoiceLiveModal, type VoiceLiveTurnResult } from './VoiceLiveModal';
import { createStreamingTtsQueue, type StreamingTtsQueue, unlockSharedAudioSync } from './ttsPlayer';

interface Conversation {
  id: string;
  title: string;
  model: string;
  created_at: string;
  updated_at: string;
}

interface ToolEvent {
  id: string;
  step?: number;
  name: string;
  arguments?: Record<string, any>;
  result_preview?: string;
  duration_ms?: number;
  ok?: boolean;
  status?: 'running' | 'done' | 'error';
}

interface SlashCommandSpec {
  command: string;
  title: string;
  badge: string;
  description: string;
  placeholder: string;
}

const DEFAULT_SLASH_COMMANDS: SlashCommandSpec[] = [
  { command: 'plan', title: 'Planner & Architetto', badge: 'Pianifica', description: 'Ispeziona file e progetta un piano operativo passo-passo.', placeholder: 'obiettivo o feature da progettare...' },
  { command: 'audit', title: 'Security & Network Auditor', badge: 'Sicurezza', description: 'Analizza porte aperte, firewall OS, Tailscale e sicurezza rete.', placeholder: 'ambito da verificare (opzionale)...' },
  { command: 'coder', title: 'Full-Stack Code Agent', badge: 'Codice', description: 'Scrive, modifica codice ed esegue build e test reali.', placeholder: 'modifica o feature da implementare...' },
  { command: 'team', title: 'Multi-Agent Swarm', badge: 'Sub-Agenti', description: 'Coordina sotto-agenti specializzati (Analyst, Coder, Verifier).', placeholder: 'task complesso multi-agente...' },
  { command: 'sys', title: 'SysAdmin & Hardware', badge: 'Sistema', description: 'Diagnostica OS, dischi, GPU/processi e dispositivi ADB.', placeholder: 'controllo hardware/processi (opzionale)...' },
  { command: 'fix', title: 'Bug Hunter & Auto-Fix', badge: 'Debug', description: 'Trova errori nei file/log, applica la patch e verifica.', placeholder: 'errore o bug da risolvere...' },
  { command: 'research', title: 'Deep Web Researcher', badge: 'Web Search', description: 'Cerca fonti e documentazione online aggiornata con URL reali.', placeholder: 'argomento o docs da cercare...' },
  { command: 'terminal', title: 'Direct Shell Executor', badge: 'Shell', description: 'Esegue comandi reali PowerShell/Bash e spiega l’output.', placeholder: 'comando da eseguire...' },
];

interface MessageTelemetry {
  duration_s: number;
  ttft_s?: number | null;
  completion_tokens: number;
  prompt_tokens?: number;
  tokens_per_sec: number;
}

interface Message {
  id: string;
  conversation_id: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  reasoning_content?: string | null;
  tool_events?: ToolEvent[];
  telemetry?: MessageTelemetry | null;
  model?: string;
  created_at: string;
}

function GeminiSparkle({ spinning = false, size = 'md' }: { spinning?: boolean; size?: 'sm' | 'md' | 'lg' }) {
  const dim = size === 'lg' ? 'w-9 h-9' : size === 'sm' ? 'w-4 h-4' : 'w-6 h-6';
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      className={`${dim} shrink-0 ${spinning ? 'animate-spin' : ''}`}
      style={spinning ? { animationDuration: '2.4s' } : undefined}
    >
      <defs>
        <linearGradient id="geminiGrad" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#4285F4" />
          <stop offset="50%" stopColor="#9B72CB" />
          <stop offset="100%" stopColor="#D96570" />
        </linearGradient>
      </defs>
      <path
        d="M12 2C12.4 7.3 16.7 11.6 22 12C16.7 12.4 12.4 16.7 12 22C11.6 16.7 7.3 12.4 2 12C7.3 11.6 11.6 7.3 12 2Z"
        fill="url(#geminiGrad)"
      />
    </svg>
  );
}

interface GpuStatus {
  available: boolean;
  name: string;
  memory_total_mb: number;
  memory_used_mb: number;
  memory_free_mb: number;
  temp_c: number;
  utilization_pct: number;
}

interface ServerStatus {
  status: string;
  engine_online: boolean;
  active_model: string;
  context_size: number;
  gpu: GpuStatus;
  llm_provider?: 'local' | 'strata' | 'api';
  provider_label?: string;
  autoload_on_startup?: 'on' | 'off';
  strata_instances?: Array<{
    api_url: string;
    v1_url: string;
    port: number;
    pid: number;
    model_id: string;
    title: string;
    api_state: string;
    model_state: string;
    max_ctx: number;
    alive: boolean;
  }>;
  tailscale_ip: string | null;
  tailscale_dns?: string | null;
  https_configured?: boolean;
  lan_ip: string;
  auth_required?: boolean;
  llama_engine?: {
    installed: boolean;
    status: string;
    progress_pct: number;
    message?: string;
    release_tag?: string | null;
    binary_path?: string | null;
    error?: string | null;
  };
  media_engine?: {
    installed: boolean;
    status: string;
    progress_pct: number;
    message?: string;
    cuda_tag?: string | null;
    python_path?: string | null;
    error?: string | null;
  };
}

interface ModelItem {
  id: string;
  name: string;
  type: string;
  active: boolean;
  vram_mb: number;
  context_tokens: number;
  recommended?: boolean;
}

interface GlobalSettings {
  temperature: number;
  max_tokens: number;
  context_window: number;
  reasoning_effort: 'off' | 'low' | 'medium' | 'high';
  web_search: 'on' | 'off';
  agent_mode: 'on' | 'off';
  agent_access_level: 'standard' | 'full';
  memory_enabled?: 'on' | 'off';
  tts_voice?: string;
  voice_language?: string;
  voice_engine?: 'pipeline' | 'qwen_omni';
  omni_model?: string;
  omni_speaker?: string;
  autoload_on_startup?: 'on' | 'off';
  llm_provider?: 'local' | 'strata' | 'api';
  api_provider_preset?: string;
  api_base_url?: string;
  api_key?: string;
  api_model?: string;
  strata_url?: string;
  strata_api_key?: string;
  strata_model?: string;
  has_api_key?: string;
  api_key_masked?: string;
  restriction_level: 'uncensored' | 'helpful' | 'coder';
  default_chat_model?: string;
  default_image_model?: string;
  default_device_target?: 'server' | 'device' | 'hybrid';
}

interface MemoryItem {
  id: string;
  scope: string;
  project_id?: string | null;
  project_name?: string | null;
  category: string;
  content: string;
  importance: number;
  updated_at: string;
}

interface ConversationSummaryItem {
  conversation_id: string;
  project_id?: string | null;
  project_name?: string;
  title: string;
  summary: string;
  updated_at: string;
}

interface ImageModel {
  id: string;
  name: string;
  badge: string;
  family: string;
  description: string;
  vram_mb: number;
  default_steps: number;
  default_guidance: number;
  recommended: boolean;
  tags: string[];
  is_cached?: boolean;
  cached_gb?: number;
  total_gb?: number;
  cache_pct?: number;
}

interface GalleryItem {
  id: string;
  prompt: string;
  model_id: string;
  model_name: string;
  filename: string;
  url: string;
  width: number;
  height: number;
  steps: number;
  guidance: number;
  seed: number;
  created_at: string;
}

interface MediaJobStatus {
  status: 'idle' | 'swapping_vram' | 'downloading' | 'loading_model' | 'generating' | 'done' | 'error';
  progress_pct: number;
  message: string;
  model_id?: string;
  model_name?: string;
  prompt?: string;
  result?: GalleryItem;
  error?: string;
  logs?: string[];
  download_info?: {
    downloaded_gb: number;
    total_gb: number;
    pct: number;
  };
  step_info?: {
    current_step: number;
    total_steps: number;
    eta_seconds?: number;
  };
}

interface GitInfo {
  branch: string;
  modified_count: number;
  is_clean: boolean;
  last_commit: string;
  remote_url?: string;
}

interface ProjectItem {
  id: string;
  name: string;
  path: string;
  type: string;
  device_origin: string;
  description: string;
  tech_stack: string[];
  git_url?: string;
  git_branch?: string;
  git_info?: GitInfo;
  file_count?: number;
  is_favorite: number;
  exists?: boolean;
}

interface NetworkDeviceInfo {
  host_name: string;
  server_role: string;
  lan_url: string;
  tailscale_url: string;
  localhost_url: string;
  tailscale_active: boolean;
  connected_devices: Array<{
    id: string;
    name: string;
    type: string;
    ip?: string;
    status: string;
    hint?: string;
    is_current_host?: boolean;
  }>;
}

interface FileTreeItem {
  name: string;
  path: string;
  type: 'file' | 'directory';
  size?: number;
  extension?: string;
  children?: FileTreeItem[];
}

const getServerBaseUrl = () => {
  if (typeof window !== 'undefined') {
    if (
      window.location.protocol.startsWith('http') &&
      window.location.port !== '5173' &&
      window.location.port !== '4173'
    ) {
      return window.location.origin;
    }
    const saved = localStorage.getItem('omnilocal_server_url') || localStorage.getItem('unsloth_server_url');
    if (saved) return saved.replace(/\/+$/, '');
  }
  return 'http://127.0.0.1:8000';
};

export default function App() {
  const [activeTab, setActiveTab] = useState<'chat' | 'media' | 'projects' | 'settings'>('chat');
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [inputText, setInputText] = useState('');
  const [isStreaming, setIsStreaming] = useState(false);
  const [streamingContent, setStreamingContent] = useState('');
  const [streamingReasoning, setStreamingReasoning] = useState('');
  const [streamingTools, setStreamingTools] = useState<ToolEvent[]>([]);
  const [streamingStats, setStreamingStats] = useState<{ elapsedS: number; estTokens: number; tps: number } | null>(null);
  const [expandedTools, setExpandedTools] = useState<Record<string, boolean>>({});
  const [webSearchProgress, setWebSearchProgress] = useState<string>('');
  const [status, setStatus] = useState<ServerStatus | null>(null);
  const [serverOnline, setServerOnline] = useState<boolean>(true);
  const [models, setModels] = useState<ModelItem[]>([]);
  const [selectedModel, setSelectedModel] = useState<string>('LFM2.5-24B-A2B-UD-Q4_K_XL.gguf');
  const [gpuTelemetry, setGpuTelemetry] = useState<any>(null);
  const [activeModelInfo, setActiveModelInfo] = useState<any>(null);
  const [isLoadingModel, setIsLoadingModel] = useState<boolean>(false);
  const [modelLoadingMessage, setModelLoadingMessage] = useState<string>('');
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [showThinking, setShowThinking] = useState(true);
  const [editingTitleId, setEditingTitleId] = useState<string | null>(null);
  const [editTitleValue, setEditTitleValue] = useState('');

  // Modale Impostazioni Globali Modello
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [serverUrl, setServerUrl] = useState<string>(getServerBaseUrl());
  const [settings, setSettings] = useState<GlobalSettings>({
    temperature: 0.7,
    max_tokens: 4096,
    context_window: 51200,
    reasoning_effort: 'medium',
    web_search: 'off',
    agent_mode: 'on',
    agent_access_level: 'full',
    memory_enabled: 'on',
    tts_voice: 'edge:it-IT-IsabellaNeural',
    voice_language: 'it',
    voice_engine: 'pipeline',
    omni_model: 'Qwen/Qwen2.5-Omni-3B',
    omni_speaker: 'edge:it-IT-IsabellaNeural',
    autoload_on_startup: 'off',
    llm_provider: 'local',
    api_provider_preset: 'openrouter',
    api_base_url: 'https://openrouter.ai/api/v1',
    api_key: '',
    api_model: '',
    strata_url: '',
    strata_api_key: '',
    strata_model: '',
    restriction_level: 'uncensored',
    default_chat_model: 'LFM2.5-24B-A2B-UD-Q4_K_XL.gguf',
    default_image_model: 'FLUX.2-klein-9B',
    default_device_target: 'server'
  });
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [memorySummaries, setMemorySummaries] = useState<ConversationSummaryItem[]>([]);
  const [memoryFilter, setMemoryFilter] = useState('');
  const [newMemoryText, setNewMemoryText] = useState('');
  const [loadingMemories, setLoadingMemories] = useState(false);
  const [vectorStatus, setVectorStatus] = useState<{ neural_ready: boolean; neural_model: string; dim: number } | null>(null);
  const [reindexingProjects, setReindexingProjects] = useState(false);
  const [hostCaps, setHostCaps] = useState<{
    os: string;
    arch: string;
    shell: string;
    workspace_root: string;
    worker_blocked: boolean;
    commands?: SlashCommandSpec[];
  } | null>(null);
  const [slashCommands, setSlashCommands] = useState<SlashCommandSpec[]>(DEFAULT_SLASH_COMMANDS);
  const [slashManualOpen, setSlashManualOpen] = useState(false);
  const [slashActiveIdx, setSlashActiveIdx] = useState(0);
  const chatInputRef = useRef<HTMLTextAreaElement | null>(null);
  const [phoneFullAccess, setPhoneFullAccess] = useState<boolean>(() => {
    try {
      return Boolean((window as any).OmniLocalDevice?.hasFullStorageAccess?.());
    } catch {
      return false;
    }
  });
  const [savingSettings, setSavingSettings] = useState(false);
  const [voiceLiveOpen, setVoiceLiveOpen] = useState(false);
  const [isDictating, setIsDictating] = useState(false);
  const dictationRecRef = useRef<{ stop: () => void } | null>(null);
  const [autoVoiceReply, setAutoVoiceReply] = useState<boolean>(() => {
    try {
      return localStorage.getItem('omnilocal_auto_voice') === '1';
    } catch {
      return false;
    }
  });
  const [speakingMsgId, setSpeakingMsgId] = useState<string | null>(null);
  const chatTtsRef = useRef<StreamingTtsQueue | null>(null);
  const [availableVoices, setAvailableVoices] = useState<Array<{ id: string; name: string; label: string; gender?: string; lang?: string; engine?: string; quality?: string; downloaded?: boolean }>>([
    { id: 'edge:it-IT-IsabellaNeural', name: 'Isabella', label: 'Isabella · Neural (IT)', gender: 'F', lang: 'it', engine: 'edge', downloaded: true },
    { id: 'edge:it-IT-GiuseppeMultilingualNeural', name: 'Giuseppe', label: 'Giuseppe · Neural (IT)', gender: 'M', lang: 'it', engine: 'edge', downloaded: true },
    { id: 'qwen3:serena', name: 'Serena · Qwen3', label: 'Serena · Qwen3 1.7B (GPU)', gender: 'F', lang: 'all', engine: 'qwen3', downloaded: false },
    { id: 'piper:it_IT-paola-medium', name: 'Paola · Piper', label: 'Paola · Piper Offline (CPU)', gender: 'F', lang: 'it', engine: 'piper', downloaded: true },
  ]);
  const [availableLanguages, setAvailableLanguages] = useState<Array<{ code: string; name: string; native: string; flag: string }>>([
    { code: 'it', name: 'Italiano', native: 'Italiano', flag: '🇮🇹' },
    { code: 'en', name: 'Inglese', native: 'English', flag: '🇺🇸' },
    { code: 'es', name: 'Spagnolo', native: 'Español', flag: '🇪🇸' },
    { code: 'fr', name: 'Francese', native: 'Français', flag: '🇫🇷' },
    { code: 'de', name: 'Tedesco', native: 'Deutsch', flag: '🇩🇪' },
    { code: 'pt', name: 'Portoghese', native: 'Português', flag: '🇵🇹' },
    { code: 'zh', name: 'Cinese', native: '中文', flag: '🇨🇳' },
    { code: 'ja', name: 'Giapponese', native: '日本語', flag: '🇯🇵' },
    { code: 'ko', name: 'Coreano', native: '한국어', flag: '🇰🇷' },
    { code: 'ru', name: 'Russo', native: 'Русский', flag: '🇷🇺' },
  ]);
  const [providerPresets, setProviderPresets] = useState<Array<{ id: string; name: string; base_url: string; sample_model: string }>>([
    { id: 'openrouter', name: 'OpenRouter', base_url: 'https://openrouter.ai/api/v1', sample_model: 'qwen/qwen3-32b' },
    { id: 'openai', name: 'OpenAI', base_url: 'https://api.openai.com/v1', sample_model: 'gpt-4o-mini' },
    { id: 'groq', name: 'Groq', base_url: 'https://api.groq.com/openai/v1', sample_model: 'llama-3.3-70b-versatile' },
    { id: 'deepseek', name: 'DeepSeek', base_url: 'https://api.deepseek.com/v1', sample_model: 'deepseek-chat' },
    { id: 'together', name: 'Together AI', base_url: 'https://api.together.xyz/v1', sample_model: 'Qwen/Qwen2.5-72B-Instruct-Turbo' },
    { id: 'ollama', name: 'Ollama Locale', base_url: 'http://127.0.0.1:11434/v1', sample_model: 'qwen2.5:14b' },
    { id: 'lmstudio', name: 'LM Studio Locale', base_url: 'http://127.0.0.1:1234/v1', sample_model: 'local-model' },
    { id: 'custom', name: 'Endpoint Custom (OpenAI API)', base_url: '', sample_model: '' },
  ]);
  const [strataInstances, setStrataInstances] = useState<NonNullable<ServerStatus['strata_instances']>>([]);
  const [apiKeyDraft, setApiKeyDraft] = useState('');
  const [apiShowKey, setApiShowKey] = useState(false);
  const [providerModelsList, setProviderModelsList] = useState<Array<{ id: string; name: string; context_length?: number }>>([]);
  const [testingProvider, setTestingProvider] = useState(false);
  const [providerTestMsg, setProviderTestMsg] = useState<string | null>(null);

  // Stati Sezione Media & Immagini (Diffusers Standalone)
  const [imageModels, setImageModels] = useState<ImageModel[]>([]);
  const [selectedImageModel, setSelectedImageModel] = useState<string>('FLUX.2-klein-9B');
  const [imagePrompt, setImagePrompt] = useState<string>('');
  const [aspectRatio, setAspectRatio] = useState<'1:1' | '16:9' | '9:16' | '4:3' | '3:4'>('1:1');
  const [mediaSteps, setMediaSteps] = useState<number>(20);
  const [mediaGuidance, setMediaGuidance] = useState<number>(4.0);
  const [mediaSeed, setMediaSeed] = useState<string>('');
  const [mediaJob, setMediaJob] = useState<MediaJobStatus>({
    status: 'idle',
    progress_pct: 0,
    message: ''
  });
  const [gallery, setGallery] = useState<GalleryItem[]>([]);
  const [selectedGalleryItem, setSelectedGalleryItem] = useState<GalleryItem | null>(null);
  const [showAdvancedMedia, setShowAdvancedMedia] = useState(false);
  const [loadingGallery, setLoadingGallery] = useState(false);

  // Stati per Image-to-Image / Modifica foto
  const [inputImage, setInputImage] = useState<string | null>(null);
  const [inputImageName, setInputImageName] = useState<string | null>(null);
  const [inputImageDenoise, setInputImageDenoise] = useState<number>(1.0);
  const [isEnhancingPrompt, setIsEnhancingPrompt] = useState(false);
  const [copiedError, setCopiedError] = useState(false);
  const [deviceTarget, setDeviceTarget] = useState<'server' | 'device' | 'hybrid'>('server');
  const [scannedModels, setScannedModels] = useState<any>(null);
  const [scanningModels, setScanningModels] = useState(false);
  const [installingLlama, setInstallingLlama] = useState(false);
  const [installingMedia, setInstallingMedia] = useState(false);
  const [loras, setLoras] = useState<Array<{ id: string; name: string; filename: string; size_mb: number }>>([]);
  const [selectedLora, setSelectedLora] = useState<string>('');
  const [loraScale, setLoraScale] = useState<number>(0.8);
  const [ggufCatalog, setGgufCatalog] = useState<any[]>([]);
  const [ggufDownload, setGgufDownload] = useState<any>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const localModelFileInputRef = useRef<HTMLInputElement | null>(null);

  // Rilevamento reale asincrono del dispositivo client (Android native / Client Hints / WebGPU / WebGL)
  const [clientDevice, setClientDevice] = useState<ClientHardwareInfo>(() => ({
    name: typeof navigator !== 'undefined' && /Android/i.test(navigator.userAgent) ? 'Dispositivo Android' : 'Dispositivo Locale',
    short: typeof navigator !== 'undefined' && /Android/i.test(navigator.userAgent) ? 'Android' : 'On-Device',
    type: 'WebGPU / NPU On-Device',
    npu: 'Rilevamento GPU/NPU...',
    tag: 'On-Device',
    gpuRenderer: null,
    ramGb: 12,
    webgpuSupported: false,
    hasFp16: false,
    secureContext: typeof window !== 'undefined' ? Boolean(window.isSecureContext) : false,
    detectionSource: 'user-agent',
  }));

  // Rilevamento dinamico nome e VRAM della GPU del Server
  const serverGpuName = useMemo(() => {
    if (status?.gpu?.name && status.gpu.name !== 'GPU Server') {
      return status.gpu.name.replace(/-PCIE.*/i, '').trim();
    }
    if (gpuTelemetry?.name && gpuTelemetry.name !== 'GPU Server') {
      return gpuTelemetry.name.replace(/-PCIE.*/i, '').trim();
    }
    return 'Server GPU';
  }, [status?.gpu?.name, gpuTelemetry?.name]);

  const serverGpuVram = useMemo(() => {
    const mb = status?.gpu?.memory_total_mb || gpuTelemetry?.vram_total_mb;
    if (mb && mb > 0) {
      return `${Math.round(mb / 1024)}GB VRAM`;
    }
    return 'VRAM Dedicata';
  }, [status?.gpu?.memory_total_mb, gpuTelemetry?.vram_total_mb]);

  // Modelli Locali WebGPU eseguiti direttamente sul dispositivo utente
  const [deviceModels, setDeviceModels] = useState<ModelItem[]>(() => {
    try {
      const saved = localStorage.getItem('omnilocal_device_models');
      if (saved) return JSON.parse(saved);
    } catch {}
    return WEBLLM_DEVICE_MODELS.map((m, idx) => ({
      id: m.id,
      name: `${m.name} (${m.sizeGb} GB)`,
      type: 'WebGPU On-Device',
      active: idx === 0,
      vram_mb: m.vramMb,
      context_tokens: 8192,
      recommended: idx === 0,
    }));
  });

  const handleSelectLocalModelFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;

    const sizeGb = (file.size / (1024 * 1024 * 1024)).toFixed(2);
    const modelName = file.name.replace(/\.gguf$/i, '');
    const newModel: ModelItem = {
      id: `local_phone_${Date.now()}_${file.name}`,
      name: `${modelName} (${sizeGb} GB)`,
      type: 'Memoria Locale',
      active: true,
      vram_mb: Math.round(file.size / (1024 * 1024)),
      context_tokens: 8192,
      recommended: true
    };

    setDeviceModels(prev => {
      const updated = [newModel, ...prev.filter(m => m.name !== newModel.name)];
      localStorage.setItem('omnilocal_device_models', JSON.stringify(updated));
      return updated;
    });

    setSelectedModel(newModel.id);
    setDeviceTarget('device');
  };

  const getSelectedDeviceModel = () => {
    return deviceModels.find(m => m.id === selectedModel) || deviceModels[0];
  };

  const getPhoneRamStats = () => {
    const curModel = getSelectedDeviceModel();
    const modelMb = curModel?.vram_mb || 2400;
    const modelGb = (modelMb / 1024).toFixed(1);
    const systemBaseGb = 3.5;
    const totalUsedGb = (parseFloat(modelGb) + systemBaseGb).toFixed(1);
    const totalRamGb = clientDevice.ramGb >= 4 ? clientDevice.ramGb : 12.0;
    const pct = Math.min(100, Math.round((parseFloat(totalUsedGb) / totalRamGb) * 100));
    return {
      modelName: curModel?.name.split('(')[0].trim() || 'Modello Locale',
      modelGb,
      totalUsedGb,
      totalRamGb,
      pct
    };
  };

  const phoneRam = getPhoneRamStats();

  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);

  const scanSystemModels = async () => {
    setScanningModels(true);
    try {
      const res = await fetch(getApi('/api/system/models-scan'));
      if (res.ok) {
        const data = await res.json();
        setScannedModels(data);

        // Arricchisce i modelli immagine con i file safetensors trovati
        if (data.diffusion_models && Array.isArray(data.diffusion_models)) {
          setImageModels(prev => {
            const existingIds = new Set(prev.map(p => p.id));
            const newScanned = data.diffusion_models
              .filter((m: any) => !existingIds.has(m.name) && !existingIds.has(m.path))
              .map((m: any) => ({
                id: m.path,
                name: m.name.replace(/\.(safetensors|ckpt)$/i, ''),
                badge: 'Locale',
                family: 'Rilevato',
                description: `Pesi rilevati sul disco (${m.size_gb} GB): ${m.path}`,
                vram_mb: Math.round(m.size_gb * 1024),
                default_steps: 20,
                default_guidance: 4.0,
                recommended: false,
                tags: ['Locale', 'Auto-Scan'],
                is_cached: true,
                cached_gb: m.size_gb,
                total_gb: m.size_gb,
                cache_pct: 100
              }));
            return [...prev, ...newScanned];
          });
        }

        // Arricchisce i modelli linguistici con i file GGUF trovati
        if (data.llm_models && Array.isArray(data.llm_models)) {
          setModels(prev => {
            const existingIds = new Set(prev.map(p => p.id));
            const newGguf = data.llm_models
              .filter((m: any) => !existingIds.has(m.name) && !existingIds.has(m.path))
              .map((m: any) => ({
                id: m.path,
                name: `${m.name.replace(/\.gguf$/i, '')} (${m.size_gb} GB)`,
                type: 'GGUF Locale',
                active: false,
                vram_mb: Math.round(m.size_gb * 1024),
                context_tokens: 8192
              }));
            return [...prev, ...newGguf];
          });
        }
      }
    } catch (e) {
      console.error('Errore scansione modelli:', e);
    } finally {
      setScanningModels(false);
    }
  };

  const getApi = (path: string) => {
    if (
      typeof window !== 'undefined' &&
      window.location.hostname !== 'localhost' &&
      window.location.hostname !== '127.0.0.1' &&
      (window.location.port === '8000' || window.location.port === '')
    ) {
      return path;
    }
    return `${serverUrl.replace(/\/+$/, '')}${path}`;
  };

  // Carica impostazioni globali
  const fetchSettings = async () => {
    try {
      const res = await fetch(getApi('/api/settings'));
      if (res.ok) {
        const data = await res.json();
        const loadedSettings: GlobalSettings = {
          temperature: parseFloat(data.temperature) || 0.7,
          max_tokens: parseInt(data.max_tokens) || 4096,
          context_window: parseInt(data.context_window) || 51200,
          reasoning_effort: data.reasoning_effort || 'medium',
          web_search: data.web_search || 'off',
          agent_mode: data.agent_mode || 'on',
          agent_access_level: data.agent_access_level === 'standard' ? 'standard' : 'full',
          memory_enabled: data.memory_enabled === 'off' ? 'off' : 'on',
          tts_voice: data.tts_voice || 'edge:it-IT-IsabellaNeural',
          voice_language: data.voice_language || 'it',
          voice_engine: data.voice_engine === 'qwen_omni' ? 'qwen_omni' : 'pipeline',
          omni_model: data.omni_model || 'Qwen/Qwen2.5-Omni-3B',
          omni_speaker: data.omni_speaker || 'edge:it-IT-IsabellaNeural',
          autoload_on_startup: data.autoload_on_startup === 'on' ? 'on' : 'off',
          llm_provider: (data.llm_provider as any) || 'local',
          api_provider_preset: data.api_provider_preset || 'openrouter',
          api_base_url: data.api_base_url || 'https://openrouter.ai/api/v1',
          api_key: data.has_api_key === 'true' ? '__KEEP__' : '',
          api_model: data.api_model || '',
          strata_url: data.strata_url || '',
          strata_api_key: data.has_strata_api_key === 'true' ? '__KEEP__' : '',
          strata_model: data.strata_model || '',
          has_api_key: data.has_api_key || 'false',
          api_key_masked: data.api_key_masked || '',
          restriction_level: data.restriction_level || 'uncensored',
          default_chat_model: data.default_chat_model || 'Qwen3.8-27B-ABLITERATED-GGUF',
          default_image_model: data.default_image_model || 'FLUX.2-klein-9B',
          default_device_target: (data.default_device_target as any) || 'server'
        };
        setSettings(loadedSettings);

        if (data.default_chat_model) {
          setSelectedModel(data.default_chat_model);
        }
        if (data.default_image_model) {
          setSelectedImageModel(data.default_image_model);
        }
        if (data.default_device_target) {
          setDeviceTarget(data.default_device_target as any);
        }
      }
    } catch (e) {
      console.error('Errore fetch settings:', e);
    }
  };

  const saveGlobalSettings = async (newSettings: GlobalSettings) => {
    setSavingSettings(true);
    localStorage.setItem('omnilocal_server_url', serverUrl);
    if (newSettings.default_chat_model) {
      localStorage.setItem('omnilocal_default_chat_model', newSettings.default_chat_model);
      setSelectedModel(newSettings.default_chat_model);
    }
    if (newSettings.default_image_model) {
      localStorage.setItem('omnilocal_default_image_model', newSettings.default_image_model);
      setSelectedImageModel(newSettings.default_image_model);
    }
    if (newSettings.default_device_target) {
      localStorage.setItem('omnilocal_default_device_target', newSettings.default_device_target);
      setDeviceTarget(newSettings.default_device_target);
    }

    try {
      const res = await fetch(getApi('/api/settings'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          ...newSettings,
          default_chat_model: newSettings.default_chat_model || selectedModel,
          default_image_model: newSettings.default_image_model || selectedImageModel,
          default_device_target: newSettings.default_device_target || deviceTarget
        })
      });
      if (res.ok) {
        const resJson = await res.json().catch(() => null);
        const saved = resJson?.settings;
        setSettings(saved ? {
          ...newSettings,
          api_key: saved.has_api_key === 'true' ? '__KEEP__' : '',
          has_api_key: saved.has_api_key || 'false',
          api_key_masked: saved.api_key_masked || '',
          strata_api_key: saved.has_strata_api_key === 'true' ? '__KEEP__' : '',
        } : newSettings);
        setApiKeyDraft('');
        setSettingsOpen(false);
        fetchStatus();
      }
    } catch (e) {
      console.error('Errore salvataggio settings:', e);
    } finally {
      setSavingSettings(false);
    }
  };

  // Carica stato del server e modelli
  const fetchStatus = async () => {
    try {
      const res = await fetch(getApi('/api/status'));
      if (res.ok) {
        const data = await res.json();
        setStatus(data);
        if (Array.isArray(data.strata_instances)) {
          setStrataInstances(data.strata_instances);
        }
        setServerOnline(true);
        try {
          const capRes = await fetch(getApi('/api/agent/capabilities'));
          if (capRes.ok) {
            const capData = await capRes.json();
            setHostCaps(capData);
            if (Array.isArray(capData.commands) && capData.commands.length > 0) {
              setSlashCommands(capData.commands);
            }
          }
        } catch {
          // optional endpoint
        }
        try {
          if ((window as any).OmniLocalDevice?.hasFullStorageAccess) {
            setPhoneFullAccess(Boolean((window as any).OmniLocalDevice.hasFullStorageAccess()));
          }
        } catch {
          // ignore webview check
        }
      } else {
        setServerOnline(false);
      }
    } catch (e) {
      setServerOnline(false);
    }
  };

  const autoDetectServer = async (manualTarget?: string) => {
    if (manualTarget) {
      try {
        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), 2500);
        const res = await fetch(`${manualTarget.replace(/\/+$/, '')}/api/status`, { signal: controller.signal });
        clearTimeout(timeout);
        if (res.ok) {
          const data = await res.json();
          setServerUrl(manualTarget);
          localStorage.setItem('omnilocal_server_url', manualTarget);
          setStatus(data);
          setServerOnline(true);
          fetchModels();
          fetchSettings();
          fetchImageModels();
          return manualTarget;
        }
      } catch (e) {
        console.warn('Target manuale non raggiungibile:', manualTarget);
      }
    }

    const currentOrigin =
      typeof window !== 'undefined' &&
      window.location.protocol.startsWith('http') &&
      window.location.port !== '5173' &&
      window.location.port !== '4173'
        ? window.location.origin
        : '';

    const tailscaleCandidate = status?.tailscale_ip ? `http://${status.tailscale_ip}:8000` : '';
    const lanCandidate = status?.lan_ip ? `http://${status.lan_ip}:8000` : '';

    // Lista candidati dinamica
    const candidates = Array.from(new Set([
      currentOrigin,
      serverUrl,
      tailscaleCandidate,
      lanCandidate,
      'http://127.0.0.1:8000',
      'http://10.0.2.2:8000'
    ])).filter(Boolean);

    // Eseguiamo il probe in PARALLELO: il primo che risponde vince istantaneamente senza attendere timeout
    const probe = async (url: string): Promise<string> => {
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 1800);
      try {
        const res = await fetch(`${url.replace(/\/+$/, '')}/api/status`, { signal: controller.signal });
        clearTimeout(timeout);
        if (res.ok) {
          const data = await res.json();
          setStatus(data);
          return url;
        }
      } catch {}
      clearTimeout(timeout);
      throw new Error(`Unreachable: ${url}`);
    };

    try {
      const winner = await Promise.any(candidates.map(url => probe(url)));
      if (winner) {
        setServerUrl(winner);
        localStorage.setItem('omnilocal_server_url', winner);
        setServerOnline(true);
        fetchModels();
        fetchSettings();
        fetchImageModels();
        fetchGallery();
        scanSystemModels();
        return winner;
      }
    } catch {
      setServerOnline(false);
    }
    return null;
  };

  const pickBestServerModelId = (list: ModelItem[]) => {
    const serverOnly = list.filter(m => m.type !== 'llm_mobile');
    const pool = serverOnly.length > 0 ? serverOnly : list;
    return (
      pool.find(m => m.active)?.id ||
      pool.find(m => m.id === settings.default_chat_model || m.id.endsWith(`/${settings.default_chat_model}`) || m.id.endsWith(`\\${settings.default_chat_model}`))?.id ||
      pool.find(m => m.recommended)?.id ||
      pool[0]?.id ||
      ''
    );
  };

  const fetchModels = async () => {
    try {
      const res = await fetch(getApi('/api/models'));
      if (res.ok) {
        const data = await res.json();
        const list: ModelItem[] = data.models || [];
        setModels(list);
        if (data.gpu) setGpuTelemetry(data.gpu);
        if (data.active_model) {
          setActiveModelInfo(data.active_model);
        }
        if (deviceTarget !== 'device' && list.length > 0) {
          const curMatch = list.find(
            m => m.id === selectedModel || m.id.endsWith(`/${selectedModel}`) || m.id.endsWith(`\\${selectedModel}`)
          );
          if (curMatch && curMatch.id !== selectedModel) {
            setSelectedModel(curMatch.id);
          } else if (!curMatch) {
            const bestId = pickBestServerModelId(list);
            if (bestId) setSelectedModel(bestId);
          }
        }
      }
    } catch (e) {
      console.error('Errore fetch models:', e);
    }
  };

  const handleLoadModelToGpu = async (modelId: string, modelPath?: string) => {
    setIsLoadingModel(true);
    const shortName = modelId.split(/[/\\]/).pop()?.replace('.gguf', '') || modelId;
    setModelLoadingMessage(`Allocazione ${shortName} su ${serverGpuName}...`);
    setSelectedModel(modelId);

    try {
      const res = await fetch(getApi('/api/models/load'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ model_id: modelId, model_path: modelPath })
      });

      if (res.ok) {
        const data = await res.json();
        setModelLoadingMessage(data.message || 'Inizializzazione VRAM in corso...');

        let attempts = 0;
        const interval = setInterval(async () => {
          attempts++;
          try {
            const stRes = await fetch(getApi('/api/models/active'));
            if (stRes.ok) {
              const st = await stRes.json();
              setActiveModelInfo(st);
              if (st.gpu) setGpuTelemetry(st.gpu);

              if (st.status === 'ready') {
                clearInterval(interval);
                setIsLoadingModel(false);
                setModelLoadingMessage('');
                fetchModels();
              } else if (st.status === 'error') {
                clearInterval(interval);
                setIsLoadingModel(false);
                setModelLoadingMessage(st.status_message || 'Errore');
              } else {
                setModelLoadingMessage(st.status_message || 'Caricamento pesi VRAM...');
              }
            }
          } catch (e) {
            console.error('Polling status error:', e);
          }

          if (attempts > 70) {
            clearInterval(interval);
            setIsLoadingModel(false);
          }
        }, 1500);
      } else {
        const err = await res.json();
        alert(`Errore caricamento: ${err.detail || 'Impossibile caricare il modello'}`);
        setIsLoadingModel(false);
      }
    } catch (e: any) {
      alert(`Errore di connessione al server: ${e.message}`);
      setIsLoadingModel(false);
    }
  };

  // Carica conversazioni
  const fetchConversations = async () => {
    try {
      const res = await fetch(getApi('/api/conversations'));
      if (res.ok) {
        const data = await res.json();
        setConversations(data);
        if (data.length > 0 && !activeConvId) {
          loadConversation(data[0].id);
        }
      }
    } catch (e) {
      console.error('Errore fetch conversazioni:', e);
    }
  };

  const getEffectiveChatModel = () => {
    const prov = settings.llm_provider || 'local';
    if (prov === 'strata') {
      return strataInstances[0]?.model_id || settings.strata_model || 'qwen4-35b-a3b-balanced';
    }
    if (prov === 'api') {
      return settings.api_model || selectedModel;
    }
    return selectedModel;
  };

  // Carica dettaglio conversazione
  const loadConversation = async (id: string) => {
    try {
      const res = await fetch(getApi(`/api/conversations/${id}`));
      if (res.ok) {
        const data = await res.json();
        setActiveConvId(id);
        setMessages(data.messages || []);
        if (data.model && (settings.llm_provider || 'local') === 'local') {
          setSelectedModel(data.model);
        }
        setSidebarOpen(false);
      }
    } catch (e) {
      console.error('Errore load conversazione:', e);
    }
  };

  // Crea nuova conversazione
  const handleNewChat = async () => {
    try {
      const res = await fetch(getApi('/api/conversations'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: 'Nuova Chat', model: getEffectiveChatModel() })
      });
      if (res.ok) {
        const newConv = await res.json();
        setConversations(prev => [newConv, ...prev]);
        setActiveConvId(newConv.id);
        setMessages([]);
        setSidebarOpen(false);
      }
    } catch (e) {
      console.error('Errore creazione chat:', e);
    }
  };

  // Elimina conversazione
  const handleDeleteConversation = async (id: string, e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      const res = await fetch(getApi(`/api/conversations/${id}`), { method: 'DELETE' });
      if (res.ok) {
        const remaining = conversations.filter(c => c.id !== id);
        setConversations(remaining);
        if (activeConvId === id) {
          if (remaining.length > 0) {
            loadConversation(remaining[0].id);
          } else {
            setActiveConvId(null);
            setMessages([]);
          }
        }
      }
    } catch (e) {
      console.error('Errore eliminazione:', e);
    }
  };

  // Rinomina conversazione
  const handleSaveTitle = async (id: string) => {
    if (!editTitleValue.trim()) return;
    try {
      await fetch(getApi(`/api/conversations/${id}`), {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: editTitleValue.trim() })
      });
      setConversations(prev =>
        prev.map(c => (c.id === id ? { ...c, title: editTitleValue.trim() } : c))
      );
      setEditingTitleId(null);
    } catch (e) {
      console.error('Errore rinomina:', e);
    }
  };

  // Ricerca Web in tempo reale (accessibile sia tramite server PC sia direttamente da smartphone via RAG locale)
  const fetchLiveWebContext = async (query: string): Promise<string> => {
    // 1. Prova prima tramite l'endpoint del server PC
    try {
      const res = await fetch(getApi(`/api/search?q=${encodeURIComponent(query)}`));
      if (res.ok) {
        const data = await res.json();
        if (data.results && data.results.trim()) {
          return data.results.trim();
        }
      }
    } catch {
      // Prova fallback diretto da client
    }

    // 2. Fallback diretto da smartphone tramite Wikipedia / Open Search API
    try {
      const wikiRes = await fetch(
        `https://it.wikipedia.org/w/api.php?action=opensearch&search=${encodeURIComponent(
          query
        )}&limit=3&namespace=0&format=json&origin=*`
      );
      if (wikiRes.ok) {
        const data = await wikiRes.json();
        if (data && data[2] && data[2].length > 0) {
          const snippets = (data[2] as string[]).filter(d => d && d.length > 15);
          if (snippets.length > 0) {
            return snippets.map((s, idx) => `- ${data[1][idx] || 'Fonte'}: ${s}`).join('\n');
          }
        }
      }
    } catch {
      // Nessuna risposta
    }
    return '';
  };

  const fetchProvidersStatus = async () => {
    try {
      const r = await fetch(getApi('/api/providers/status'));
      if (r.ok) {
        const d = await r.json();
        if (Array.isArray(d.presets) && d.presets.length) setProviderPresets(d.presets);
        if (Array.isArray(d.strata_instances)) setStrataInstances(d.strata_instances);
      }
    } catch {}
  };

  const handleTestProvider = async (prov: 'strata' | 'api') => {
    setTestingProvider(true);
    setProviderTestMsg(null);
    try {
      const res = await fetch(getApi('/api/providers/test'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          provider: prov,
          base_url: prov === 'strata' ? (settings.strata_url || undefined) : settings.api_base_url,
          api_key: prov === 'strata' ? (settings.strata_api_key || undefined) : (apiKeyDraft || settings.api_key || undefined),
        }),
      });
      const d = await res.json();
      if (d.online) {
        setProviderModelsList(d.models || []);
        setProviderTestMsg(`✅ Connesso (${(d.models || []).length} modelli trovati)`);
      } else {
        setProviderTestMsg(`⚠️ ${d.error || 'Provider non raggiungibile'}`);
      }
    } catch (e: any) {
      setProviderTestMsg(`⚠️ ${e?.message || e}`);
    } finally {
      setTestingProvider(false);
    }
  };

  const handleActivateProvider = async (
    prov: 'local' | 'strata' | 'api',
    opts?: { model_id?: string; unload_gpu?: boolean }
  ) => {
    try {
      const res = await fetch(getApi('/api/providers/select'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          llm_provider: prov,
          model_id: opts?.model_id,
          api_provider_preset: settings.api_provider_preset,
          api_base_url: settings.api_base_url,
          api_key: apiKeyDraft || settings.api_key || undefined,
          strata_url: settings.strata_url || undefined,
          strata_api_key: settings.strata_api_key || undefined,
          unload_gpu: Boolean(opts?.unload_gpu ?? prov !== 'local'),
        }),
      });
      if (res.ok) {
        const d = await res.json();
        const s = d.settings || {};
        setSettings(prev => ({
          ...prev,
          llm_provider: prov,
          api_model: s.api_model ?? prev.api_model,
          strata_model: s.strata_model ?? prev.strata_model,
          has_api_key: s.has_api_key ?? prev.has_api_key,
          api_key_masked: s.api_key_masked ?? prev.api_key_masked,
          api_key: s.has_api_key === 'true' ? '__KEEP__' : prev.api_key,
        }));
        if (d.active_label) {
          setProviderTestMsg(`✅ Attivo: ${d.active_label}`);
        }
        setApiKeyDraft('');
        fetchStatus();
        fetchModels();
      }
    } catch {}
  };

  const handleUnloadGpuAll = async () => {
    try {
      await fetch(getApi('/api/models/unload'), { method: 'POST' });
      fetchStatus();
      fetchModels();
    } catch {}
  };

  const quickToggleSetting = async (patch: Partial<GlobalSettings>) => {
    const updated: GlobalSettings = { ...settings, ...patch };
    setSettings(updated);
    try {
      await fetch(getApi('/api/settings'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          ...updated,
          default_chat_model: updated.default_chat_model || selectedModel,
          default_image_model: updated.default_image_model || selectedImageModel,
          default_device_target: updated.default_device_target || deviceTarget
        })
      });
    } catch {
      // ignore quick save error
    }
  };

  const renderToolTrace = (events: ToolEvent[] | undefined, prefix: string) => {
    if (!events || events.length === 0) return null;
    return (
      <div className="mb-3 space-y-1.5">
        {events.map((ev, idx) => {
          const key = `${prefix}-${ev.id || idx}`;
          const isOpen = !!expandedTools[key];
          const isRunning = ev.status === 'running';
          const isOk = ev.status === 'error' || ev.ok === false ? false : true;
          const argsObj = ev.arguments || {};
          const previewArg =
            argsObj.command || argsObj.path || argsObj.pattern || argsObj.query || '';
          const shortArg =
            typeof previewArg === 'string' && previewArg.length > 52
              ? previewArg.slice(0, 52) + '...'
              : String(previewArg || '');

          return (
            <div
              key={key}
              className="rounded-xl bg-zinc-950/85 border border-zinc-800/90 overflow-hidden text-xs"
            >
              <button
                type="button"
                onClick={() =>
                  setExpandedTools(prev => ({ ...prev, [key]: !prev[key] }))
                }
                className="flex items-center justify-between w-full px-3 py-1.5 text-left hover:bg-zinc-900/60 transition-colors gap-2"
              >
                <span className="flex items-center gap-2 min-w-0">
                  {isRunning ? (
                    <RefreshCw className="h-3.5 w-3.5 animate-spin text-emerald-400 shrink-0" />
                  ) : isOk ? (
                    <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400 shrink-0" />
                  ) : (
                    <AlertCircle className="h-3.5 w-3.5 text-red-400 shrink-0" />
                  )}
                  <Terminal className="h-3 w-3 text-purple-400 shrink-0" />
                  <span className="font-mono font-semibold text-[11px] text-zinc-200 shrink-0">
                    {ev.name}
                  </span>
                  {shortArg && (
                    <span className="font-mono text-[10px] text-zinc-400 truncate">
                      {shortArg}
                    </span>
                  )}
                </span>
                <span className="flex items-center gap-1.5 shrink-0 text-[10px] text-zinc-500 font-mono">
                  {typeof ev.duration_ms === 'number' && (
                    <span>{ev.duration_ms}ms</span>
                  )}
                  {isOpen ? (
                    <ChevronDown className="h-3.5 w-3.5" />
                  ) : (
                    <ChevronRight className="h-3.5 w-3.5" />
                  )}
                </span>
              </button>
              {isOpen && (
                <div className="px-3 py-2 border-t border-zinc-800/60 bg-black/40 space-y-1.5">
                  {Object.keys(argsObj).length > 0 && (
                    <pre className="text-[10px] text-purple-300/90 font-mono whitespace-pre-wrap break-all">
                      {JSON.stringify(argsObj, null, 2)}
                    </pre>
                  )}
                  {ev.result_preview && (
                    <pre className="text-[10px] text-zinc-300 font-mono whitespace-pre-wrap break-words max-h-56 overflow-y-auto border-t border-zinc-800/50 pt-1.5">
                      {ev.result_preview}
                    </pre>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>
    );
  };

  const renderAgentPermissionControls = () => {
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
  };

  // Invia messaggio con streaming SSE
  const ensureActiveConversation = async (): Promise<string | null> => {
    if (activeConvId) return activeConvId;
    try {
      const res = await fetch(getApi('/api/conversations'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: 'Nuova Chat', model: getEffectiveChatModel() })
      });
      if (res.ok) {
        const newConv = await res.json();
        setActiveConvId(newConv.id);
        setConversations(prev => [newConv, ...prev]);
        return newConv.id;
      }
    } catch (err) {
      console.error(err);
    }
    return null;
  };

  const handleVoiceTurnComplete = (convId: string, result: VoiceLiveTurnResult) => {
    const nowIso = new Date().toISOString();
    setActiveConvId(convId);
    setMessages(prev => [
      ...prev,
      {
        id: `voice-u-${Date.now()}`,
        conversation_id: convId,
        role: 'user',
        content: result.userText,
        created_at: nowIso,
      },
      {
        id: `voice-a-${Date.now() + 1}`,
        conversation_id: convId,
        role: 'assistant',
        content: result.assistantText,
        reasoning_content: result.reasoningText || null,
        tool_events: result.toolEvents,
        telemetry: result.telemetry || null,
        model: getEffectiveChatModel(),
        created_at: nowIso,
      },
    ]);
    fetchConversations();
  };

  const handleToggleDictation = async () => {
    if (isDictating && dictationRecRef.current) {
      dictationRecRef.current.stop();
      dictationRecRef.current = null;
      setIsDictating(false);
      return;
    }
    if (typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia) {
      setVoiceLiveOpen(true);
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mimeCandidates = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4'];
      const chosenMime = mimeCandidates.find(m => MediaRecorder.isTypeSupported(m)) || '';
      const rec = chosenMime ? new MediaRecorder(stream, { mimeType: chosenMime }) : new MediaRecorder(stream);
      const chunks: Blob[] = [];
      rec.ondataavailable = e => { if (e.data.size > 0) chunks.push(e.data); };
      rec.onstop = async () => {
        stream.getTracks().forEach(t => t.stop());
        setIsDictating(false);
        const blob = new Blob(chunks, { type: rec.mimeType || chosenMime || 'audio/webm' });
        if (blob.size < 800) return;
        setWebSearchProgress('Trascrizione Whisper...');
        try {
          const buf = await blob.arrayBuffer();
          const res = await fetch(getApi(`/api/voice/stt?language=it&mime=${encodeURIComponent(blob.type)}`), {
            method: 'POST',
            headers: { 'Content-Type': blob.type || 'audio/webm' },
            body: buf,
          });
          if (res.ok) {
            const data = await res.json();
            if (data.text) {
              setInputText(prev => (prev ? `${prev.trim()} ${data.text}` : data.text));
              setTimeout(() => chatInputRef.current?.focus(), 30);
            }
          }
        } finally {
          setWebSearchProgress('');
        }
      };
      dictationRecRef.current = rec;
      rec.start(150);
      setIsDictating(true);
    } catch {
      setIsDictating(false);
      setVoiceLiveOpen(true);
    }
  };

  const handleSpeakText = (msgId: string, text: string) => {
    unlockSharedAudioSync();
    if (speakingMsgId === msgId) {
      chatTtsRef.current?.stop();
      setSpeakingMsgId(null);
      return;
    }
    chatTtsRef.current?.stop();
    setSpeakingMsgId(msgId);
    const q = createStreamingTtsQueue(
      getApi,
      () => 1.05,
      speaking => {
        if (!speaking) {
          setSpeakingMsgId(prev => (prev === msgId ? null : prev));
        }
      },
      () => setSpeakingMsgId(prev => (prev === msgId ? null : prev)),
      errMsg => setWebSearchProgress(errMsg),
      () => settings.tts_voice || 'edge:it-IT-IsabellaNeural',
      () => settings.voice_language || 'it'
    );
    chatTtsRef.current = q;
    const sentences = text.match(/[\s\S]{1,350}?(?:[.!?]+(?:\s+|$)|\n+|$)/g) || [text];
    sentences.forEach(s => {
      if (s.trim()) q.enqueue(s.trim());
    });
  };

  const handleToggleAutoVoice = () => {
    unlockSharedAudioSync();
    const next = !autoVoiceReply;
    setAutoVoiceReply(next);
    try {
      localStorage.setItem('omnilocal_auto_voice', next ? '1' : '0');
    } catch {}
    if (next) {
      fetch(getApi('/api/voice/warmup'), { method: 'POST' }).catch(() => {});
    } else {
      chatTtsRef.current?.stop();
      setSpeakingMsgId(null);
    }
  };

  const handleSendMessage = async (textToSend?: string) => {
    const text = (textToSend || inputText).trim();
    if (!text || isStreaming) return;
    if (autoVoiceReply) {
      unlockSharedAudioSync();
      chatTtsRef.current?.stop();
      setSpeakingMsgId(null);
    }

    const effectiveChatModel = getEffectiveChatModel();

    let targetConvId = activeConvId;
    if (!targetConvId) {
      try {
        const res = await fetch(getApi('/api/conversations'), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ title: 'Nuova Chat', model: effectiveChatModel })
        });
        if (res.ok) {
          const newConv = await res.json();
          targetConvId = newConv.id;
          setActiveConvId(newConv.id);
          setConversations(prev => [newConv, ...prev]);
        }
      } catch (err) {
        console.error(err);
        return;
      }
    }

    setInputText('');

    const tempUserMsg: Message = {
      id: `temp-${Date.now()}`,
      conversation_id: targetConvId!,
      role: 'user',
      content: text,
      created_at: new Date().toISOString()
    };
    setMessages(prev => [...prev, tempUserMsg]);

    setIsStreaming(true);
    setStreamingContent('');
    setStreamingReasoning('');
    setWebSearchProgress('');

    let liveWebContext = '';
    if (deviceTarget === 'device' && settings.web_search === 'on') {
      liveWebContext = await fetchLiveWebContext(text);
    }

    const controller = new AbortController();
    abortControllerRef.current = controller;

    // Esecuzione reale on-device via WebGPU (WebLLM) in modalita Android/Device o Ibrido offline/leggero
    const shouldTryLocalWebGpu =
      deviceTarget === 'device' ||
      (deviceTarget === 'hybrid' &&
        (!status?.engine_online || (clientDevice.webgpuSupported && settings.web_search !== 'on' && text.length < 180)));

    if (shouldTryLocalWebGpu) {
      try {
        const localHistory = messages.slice(-8).map(m => ({
          role: m.role,
          content: m.content,
        }));
        const sysPrompt = liveWebContext
          ? `Sei un assistente AI locale veloce in esecuzione su ${clientDevice.name}. Usa questi dati web solo se pertinenti:\n${liveWebContext}`
          : `Sei un assistente AI locale veloce in esecuzione su ${clientDevice.name}. Rispondi in italiano con chiarezza.`;
        let streamedLocal = '';
        const finalLocal = await runWebLlmStream({
          selectedModelId: selectedModel,
          messages: [
            { role: 'system', content: sysPrompt },
            ...localHistory,
            { role: 'user', content: text },
          ],
          temperature: settings.temperature,
          maxTokens: Math.min(2048, settings.max_tokens || 1024),
          signal: controller.signal,
          onProgress: msg => setWebSearchProgress(msg),
          onDelta: delta => {
            streamedLocal += delta;
            setStreamingContent(streamedLocal);
          },
        });
        const localAssistantMsg: Message = {
          id: `asst-local-${Date.now()}`,
          conversation_id: targetConvId!,
          role: 'assistant',
          content: finalLocal || streamedLocal || '⚠️ Nessun token generato on-device.',
          reasoning_content: settings.reasoning_effort !== 'off'
            ? `${clientDevice.name} • WebGPU Reale (${clientDevice.gpuRenderer || clientDevice.type})`
            : undefined,
          model: selectedModel,
          created_at: new Date().toISOString(),
        };
        setMessages(prev => [...prev, localAssistantMsg]);
        setStreamingContent('');
        setStreamingReasoning('');
        setWebSearchProgress('');
        setIsStreaming(false);
        abortControllerRef.current = null;
        return;
      } catch (localErr: any) {
        if (deviceTarget === 'device') {
          const msg = localErr?.message || 'Errore esecuzione WebGPU locale.';
          const httpsHint = !window.isSecureContext && status?.tailscale_dns
            ? `\n\n💡 Apri \`https://${status.tailscale_dns}\` (con certificato Tailscale) per abilitare WebGPU e il riconoscimento modello hardware sul telefono.`
            : '';
          setMessages(prev => [...prev, {
            id: `err-local-${Date.now()}`,
            conversation_id: targetConvId!,
            role: 'assistant',
            content: `⚠️ **Impossibile eseguire il modello su ${clientDevice.name}:** ${msg}${httpsHint}`,
            model: selectedModel,
            created_at: new Date().toISOString(),
          }]);
          setStreamingContent('');
          setStreamingReasoning('');
          setWebSearchProgress('');
          setIsStreaming(false);
          abortControllerRef.current = null;
          return;
        }
        // In modalita Ibrida fa fallback trasparente al server GPU
        setWebSearchProgress(`Fallback automatico su ${serverGpuName}...`);
      }
    }

    const openChatStream = (cid: string) =>
      fetch(getApi(`/api/conversations/${cid}/chat`), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: text,
          model: effectiveChatModel,
          web_search: settings.web_search === 'on',
          agent_mode: settings.agent_mode !== 'off',
          agent_access_level: settings.agent_access_level || 'full',
          reasoning_effort: settings.reasoning_effort,
          voice_mode: autoVoiceReply
        }),
        signal: controller.signal
      });

    try {
      let response = await openChatStream(targetConvId!);

      // Recupero automatico se la conversazione attiva era obsoleta o eliminata (HTTP 404)
      if (response.status === 404) {
        const recreateRes = await fetch(getApi('/api/conversations'), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ title: 'Nuova Chat', model: effectiveChatModel })
        });
        if (recreateRes.ok) {
          const newConv = await recreateRes.json();
          targetConvId = newConv.id;
          setActiveConvId(newConv.id);
          fetchConversations();
          response = await openChatStream(newConv.id);
        }
      }

      if (!response.ok || !response.body) {
        throw new Error(`Errore HTTP ${response.status}`);
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      let finalContent = '';
      let finalReasoning = '';
      let finalTools: ToolEvent[] = [];
      const streamStartMs = performance.now();
      let chunkUnits = 0;

      const refreshLiveStats = () => {
        const elapsedS = Math.max(0.1, (performance.now() - streamStartMs) / 1000);
        const estTokens = Math.max(chunkUnits, Math.round((finalContent.length + finalReasoning.length) / 3.8));
        setStreamingStats({
          elapsedS: Number(elapsedS.toFixed(1)),
          estTokens,
          tps: Number((estTokens / elapsedS).toFixed(1)),
        });
      };

      let ttsSentenceBuf = '';
      const streamMsgId = `asst-${Date.now()}`;
      if (autoVoiceReply) {
        setSpeakingMsgId(streamMsgId);
        chatTtsRef.current = createStreamingTtsQueue(
          getApi,
          () => 1.05,
          speaking => {
            if (!speaking) {
              setSpeakingMsgId(prev => (prev === streamMsgId ? null : prev));
            }
          },
          () => setSpeakingMsgId(prev => (prev === streamMsgId ? null : prev)),
          errMsg => setWebSearchProgress(errMsg),
          () => settings.tts_voice || 'edge:it-IT-IsabellaNeural',
          () => settings.voice_language || 'it'
        );
      }

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';

        for (const line of lines) {
          if (line.startsWith('data: ')) {
            const jsonStr = line.slice(6).trim();
            if (!jsonStr) continue;
            try {
              const data = JSON.parse(jsonStr);
              if (data.type === 'status') {
                setWebSearchProgress(data.message || '');
              } else if (data.type === 'tool_call') {
                setWebSearchProgress(`Esecuzione tool PC: ${data.name}...`);
                finalTools = [
                  ...finalTools,
                  {
                    id: data.id,
                    step: data.step,
                    name: data.name,
                    arguments: data.arguments || {},
                    status: 'running'
                  }
                ];
                setStreamingTools([...finalTools]);
                refreshLiveStats();
              } else if (data.type === 'tool_result') {
                const idx = finalTools.findIndex(t => t.id === data.id);
                const updated: ToolEvent = {
                  ...(idx >= 0 ? finalTools[idx] : { id: data.id, name: data.name }),
                  result_preview: data.result,
                  duration_ms: data.duration_ms,
                  ok: data.ok,
                  status: data.ok ? 'done' : 'error'
                };
                if (idx >= 0) {
                  finalTools[idx] = updated;
                } else {
                  finalTools.push(updated);
                }
                finalTools = [...finalTools];
                setStreamingTools(finalTools);
                refreshLiveStats();
              } else if (data.type === 'reasoning') {
                if (settings.reasoning_effort !== 'off') {
                  finalReasoning += data.delta;
                  chunkUnits += 1;
                  setStreamingReasoning(finalReasoning);
                  refreshLiveStats();
                }
              } else if (data.type === 'content') {
                if (webSearchProgress) setWebSearchProgress('');
                finalContent += data.delta;
                chunkUnits += 1;
                setStreamingContent(finalContent);
                refreshLiveStats();
                if (autoVoiceReply && chatTtsRef.current) {
                  ttsSentenceBuf += data.delta;
                  while (true) {
                    const match = ttsSentenceBuf.match(/^([\s\S]{18,}?(?:[.!?]+(?:\s+|$)|\n+))/);
                    if (!match) break;
                    const sentenceChunk = match[1];
                    ttsSentenceBuf = ttsSentenceBuf.slice(sentenceChunk.length);
                    chatTtsRef.current.enqueue(sentenceChunk);
                  }
                }
              } else if (data.type === 'error') {
                setWebSearchProgress('');
                finalContent += (finalContent ? '\n\n' : '') + `⚠️ ${data.error || 'Errore durante la generazione.'}`;
                setStreamingContent(finalContent);
              } else if (data.type === 'done') {
                const elapsedFallback = Number(Math.max(0.1, (performance.now() - streamStartMs) / 1000).toFixed(2));
                const estTokensFallback = Math.max(chunkUnits, Math.round((finalContent.length + finalReasoning.length) / 3.8));
                const resolvedTelemetry: MessageTelemetry = data.telemetry || {
                  duration_s: elapsedFallback,
                  completion_tokens: estTokensFallback,
                  tokens_per_sec: Number((estTokensFallback / Math.max(0.1, elapsedFallback)).toFixed(1)),
                };
                const assistantMsg: Message = {
                  id: streamMsgId,
                  conversation_id: targetConvId!,
                  role: 'assistant',
                  content: data.content || finalContent,
                  reasoning_content: settings.reasoning_effort !== 'off' ? (data.reasoning || finalReasoning) : undefined,
                  tool_events: (data.tool_events && data.tool_events.length > 0) ? data.tool_events : finalTools,
                  telemetry: resolvedTelemetry,
                  model: data.model || effectiveChatModel,
                  created_at: new Date().toISOString()
                };
                setMessages(prev => [...prev, assistantMsg]);
                setStreamingContent('');
                setStreamingReasoning('');
                setStreamingTools([]);
                setStreamingStats(null);
                setWebSearchProgress('');
                fetchConversations();
                if (autoVoiceReply && chatTtsRef.current) {
                  const tail = ttsSentenceBuf.trim();
                  ttsSentenceBuf = '';
                  if (tail) {
                    chatTtsRef.current.enqueue(tail);
                  } else if (!finalContent.trim() && data.content) {
                    chatTtsRef.current.enqueue(data.content);
                  }
                }
              }
            } catch (err) {
              console.error('Errore parsing chunk:', err);
            }
          }
        }
      }
    } catch (err: any) {
      if (err.name !== 'AbortError') {
        console.error('Errore streaming:', err);
        const errText = err?.message ? String(err.message) : 'Connessione interrotta con il server GPU';
        setMessages(prev => [...prev, {
          id: `err-${Date.now()}`,
          conversation_id: targetConvId!,
          role: 'assistant',
          content: `⚠️ **Errore connessione server GPU:** ${errText}. Riprova tra qualche secondo (il modello potrebbe essere in ricaricamento in VRAM).`,
          model: effectiveChatModel,
          created_at: new Date().toISOString()
        }]);
        setStreamingContent('');
        setStreamingReasoning('');
        setStreamingTools([]);
        setStreamingStats(null);
        setWebSearchProgress('');
      }
    } finally {
      setIsStreaming(false);
      setWebSearchProgress('');
      abortControllerRef.current = null;
      fetchStatus();
    }
  };

  const handleStopStreaming = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      setIsStreaming(false);
    }
  };

  const copyTextUniversal = async (text: string): Promise<boolean> => {
    try {
      const nativeBridge = (window as any)?.OmniLocalDevice;
      if (nativeBridge && typeof nativeBridge.copyText === 'function') {
        if (nativeBridge.copyText(text)) return true;
      }
    } catch {
      // fallback browser
    }

    try {
      if (navigator.clipboard && window.isSecureContext) {
        await navigator.clipboard.writeText(text);
        return true;
      }
    } catch {
      // fallback textarea
    }

    try {
      const ta = document.createElement('textarea');
      ta.value = text;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.top = '-9999px';
      ta.style.left = '-9999px';
      ta.style.opacity = '0';
      document.body.appendChild(ta);
      ta.focus();
      ta.select();
      ta.setSelectionRange(0, text.length);
      const ok = document.execCommand('copy');
      document.body.removeChild(ta);
      return ok;
    } catch {
      return false;
    }
  };

  const copyToClipboard = async (text: string, id: string) => {
    const ok = await copyTextUniversal(text);
    if (ok) {
      setCopiedId(id);
      setTimeout(() => setCopiedId(null), 2000);
    }
  };

  const handleDownloadApk = () => {
    const apkUrl = getApi('/omnilocal-ai.apk');
    try {
      window.open(apkUrl, '_system');
    } catch {
      window.location.href = apkUrl;
    }
  };

  // Funzioni Media & Generazione Immagini (Qwen-Image 2.1, FLUX, Z-Image, SDXL)
  const fetchImageModels = async () => {
    try {
      const [mRes, lRes] = await Promise.all([
        fetch(getApi('/api/media/models')),
        fetch(getApi('/api/media/loras')).catch(() => null),
      ]);
      if (mRes.ok) {
        const data = await mRes.json();
        if (data.models && data.models.length > 0) {
          setImageModels(data.models);
        }
      }
      if (lRes && lRes.ok) {
        const lData = await lRes.json();
        setLoras(lData.loras || []);
      }
    } catch (e) {
      console.error('Errore caricamento modelli immagine:', e);
    }
  };

  const fetchGgufCatalog = async () => {
    try {
      const res = await fetch(getApi('/api/models/catalog'));
      if (res.ok) {
        const data = await res.json();
        setGgufCatalog(data.catalog || []);
        setGgufDownload(data.download || null);
      }
    } catch (e) {
      console.error('Errore caricamento catalogo GGUF:', e);
    }
  };

  const fetchGallery = async () => {
    try {
      setLoadingGallery(true);
      const res = await fetch(getApi('/api/media/gallery'));
      if (res.ok) {
        const data = await res.json();
        setGallery(data.images || []);
      }
    } catch (e) {
      console.error('Errore caricamento galleria:', e);
    } finally {
      setLoadingGallery(false);
    }
  };

  const pollMediaStatus = async () => {
    try {
      const res = await fetch(getApi('/api/media/status'));
      if (res.ok) {
        const data: MediaJobStatus = await res.json();
        setMediaJob(data);
        if (data.status === 'done') {
          fetchGallery();
        }
      }
    } catch (e) {
      console.error('Errore polling media status:', e);
    }
  };

  const handleImageUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      const reader = new FileReader();
      reader.onload = () => {
        setInputImage(reader.result as string);
        setInputImageName(file.name);
      };
      reader.readAsDataURL(file);
    }
  };

  const clearInputImage = () => {
    setInputImage(null);
    setInputImageName(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
  };

  const useImageAsReference = (item: GalleryItem) => {
    setInputImage(getApi(item.url));
    setInputImageName(item.filename);
    setSelectedGalleryItem(null);
    setActiveTab('media');
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const handleEnhancePrompt = async () => {
    if (!imagePrompt.trim() || isEnhancingPrompt) return;
    try {
      setIsEnhancingPrompt(true);
      const res = await fetch(getApi('/api/media/enhance-prompt'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ prompt: imagePrompt.trim(), target_model: selectedImageModel })
      });
      if (res.ok) {
        const data = await res.json();
        if (data.enhanced_prompt) {
          setImagePrompt(data.enhanced_prompt);
        }
      } else {
        const err = await res.json();
        alert(err.detail || 'Impossibile migliorare il prompt in questo momento.');
      }
    } catch (e) {
      console.error('Errore miglioramento prompt:', e);
    } finally {
      setIsEnhancingPrompt(false);
    }
  };

  const handleGenerateImage = async () => {
    if (!imagePrompt.trim()) return;
    try {
      const payload = {
        prompt: imagePrompt.trim(),
        model_id: selectedImageModel,
        aspect_ratio: aspectRatio,
        steps: mediaSteps,
        guidance: mediaGuidance,
        seed: mediaSeed.trim() ? parseInt(mediaSeed.trim()) : null,
        input_image: inputImage,
        denoise: inputImage ? inputImageDenoise : 1.0,
        lora: selectedLora || null,
        lora_scale: selectedLora ? loraScale : null,
      };
      setMediaJob({
        status: 'swapping_vram',
        progress_pct: 10,
        message: inputImage
          ? `Inizializzazione modifica immagine su ${serverGpuName}...`
          : `Inizializzazione VRAM ${serverGpuName}...`
      });
      const res = await fetch(getApi('/api/media/generate'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      if (!res.ok) {
        const err = await res.json();
        alert(err.detail || 'Errore durante la richiesta di generazione');
      }
    } catch (e) {
      console.error('Errore generazione immagine:', e);
    }
  };

  const handleCancelMedia = async () => {
    try {
      await fetch(getApi('/api/media/cancel'), { method: 'POST' });
      setMediaJob({ status: 'idle', progress_pct: 0, message: 'Operazione annullata.' });
    } catch (e) {
      console.error('Errore annullamento operazione media:', e);
    }
  };

  const handleDeleteGalleryItem = async (imgId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    if (!confirm('Vuoi eliminare questa immagine dalla galleria?')) return;
    try {
      const res = await fetch(getApi(`/api/media/gallery/${imgId}`), {
        method: 'DELETE'
      });
      if (res.ok) {
        if (selectedGalleryItem?.id === imgId) {
          setSelectedGalleryItem(null);
        }
        fetchGallery();
      }
    } catch (e) {
      console.error('Errore eliminazione immagine:', e);
    }
  };

  // --- GESTIONE PROGETTI & WORKSPACE MULTI-DISPOSITIVO ---
  const [projects, setProjects] = useState<ProjectItem[]>([]);
  const [projectsLoading, setProjectsLoading] = useState(false);
  const [projectSearch, setProjectSearch] = useState('');
  const [projectFilter, setProjectFilter] = useState<'all' | 'fav' | 'git' | 'local'>('all');
  const [networkInfo, setNetworkInfo] = useState<NetworkDeviceInfo | null>(null);

  // Modale per collegare nuovi progetti
  const [connectModalOpen, setConnectModalOpen] = useState(false);
  const [newProjectPath, setNewProjectPath] = useState('');
  const [newProjectName, setNewProjectName] = useState('');
  const [newProjectDevice, setNewProjectDevice] = useState('Workstation V100');
  const [connectingProject, setConnectingProject] = useState(false);
  const [connectError, setConnectError] = useState<string | null>(null);

  // File Tree Explorer & Code Viewer Drawer
  const [selectedProject, setSelectedProject] = useState<ProjectItem | null>(null);
  const [fileTree, setFileTree] = useState<FileTreeItem[]>([]);
  const [loadingTree, setLoadingTree] = useState(false);
  const [selectedFile, setSelectedFile] = useState<{
    name: string;
    path: string;
    content: string;
    is_binary: boolean;
    size: number;
    truncated?: boolean;
    extension?: string;
  } | null>(null);
  const [loadingFile, setLoadingFile] = useState(false);
  const [expandedFolders, setExpandedFolders] = useState<Record<string, boolean>>({});

  const toggleFolder = (folderPath: string) => {
    setExpandedFolders(prev => ({ ...prev, [folderPath]: !prev[folderPath] }));
  };

  const fetchProjects = async (rescan = false) => {
    setProjectsLoading(true);
    try {
      const res = await fetch(`${serverUrl}/api/projects?rescan=${rescan ? 'true' : 'false'}`);
      if (res.ok) {
        const data = await res.json();
        setProjects(data.projects || []);
        if (data.network) {
          setNetworkInfo(data.network);
        }
      }
    } catch (e) {
      console.error('Errore caricamento progetti:', e);
    } finally {
      setProjectsLoading(false);
    }
  };

  const handleToggleFavorite = async (pId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      const res = await fetch(`${serverUrl}/api/projects/${pId}/favorite`, { method: 'POST' });
      if (res.ok) {
        const data = await res.json();
        setProjects(prev => prev.map(p => p.id === pId ? { ...p, is_favorite: data.is_favorite ? 1 : 0 } : p));
      }
    } catch (err) {
      console.error(err);
    }
  };

  const handleDeleteProject = async (pId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    if (!confirm('Vuoi rimuovere questo progetto dal workspace?')) return;
    try {
      const res = await fetch(`${serverUrl}/api/projects/${pId}`, { method: 'DELETE' });
      if (res.ok) {
        setProjects(prev => prev.filter(p => p.id !== pId));
        if (selectedProject?.id === pId) {
          setSelectedProject(null);
        }
      }
    } catch (err) {
      console.error(err);
    }
  };

  const handleConnectProjectSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newProjectPath.trim()) return;
    setConnectingProject(true);
    setConnectError(null);
    try {
      const res = await fetch(`${serverUrl}/api/projects`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          path_or_url: newProjectPath.trim(),
          name: newProjectName.trim() || undefined,
          device_origin: newProjectDevice.trim() || undefined
        })
      });
      if (!res.ok) {
        const errData = await res.json();
        throw new Error(errData.detail || 'Impossibile connettere il progetto');
      }
      setConnectModalOpen(false);
      setNewProjectPath('');
      setNewProjectName('');
      fetchProjects(false);
    } catch (err: any) {
      setConnectError(err.message || 'Errore di connessione al progetto');
    } finally {
      setConnectingProject(false);
    }
  };

  const handleOpenProjectExplorer = async (proj: ProjectItem) => {
    setSelectedProject(proj);
    setSelectedFile(null);
    setLoadingTree(true);
    try {
      const res = await fetch(`${serverUrl}/api/projects/${proj.id}/tree`);
      if (res.ok) {
        const data = await res.json();
        setFileTree(data.tree || []);
      }
    } catch (err) {
      console.error('Errore caricamento albero file:', err);
    } finally {
      setLoadingTree(false);
    }
  };

  const handleSelectFile = async (relPath: string) => {
    if (!selectedProject) return;
    setLoadingFile(true);
    try {
      const res = await fetch(`${serverUrl}/api/projects/${selectedProject.id}/file?path=${encodeURIComponent(relPath)}`);
      if (res.ok) {
        const data = await res.json();
        setSelectedFile(data);
      }
    } catch (err) {
      console.error('Errore lettura file:', err);
    } finally {
      setLoadingFile(false);
    }
  };

  const handleStartProjectChat = async (proj: ProjectItem) => {
    try {
      const res = await fetch(`${serverUrl}/api/projects/${proj.id}/chat`, { method: 'POST' });
      if (res.ok) {
        const data = await res.json();
        await fetchConversations();
        loadConversation(data.conversation_id);
        setActiveTab('chat');
        setSelectedProject(null);
      }
    } catch (err) {
      console.error('Errore avvio chat con contesto progetto:', err);
    }
  };

  const handleDiscussFileWithAI = (proj: ProjectItem, file: { name: string; path: string }) => {
    handleStartProjectChat(proj);
    setInputText(`Analizziamo il file \`${file.path}\` di questo progetto. Puoi spiegarmi come funziona e se ci sono punti di miglioramento o bug?`);
  };

  const fetchMemories = async () => {
    setLoadingMemories(true);
    try {
      const res = await fetch(getApi('/api/memories'));
      if (res.ok) {
        const data = await res.json();
        setMemories(Array.isArray(data.memories) ? data.memories : []);
        setMemorySummaries(Array.isArray(data.summaries) ? data.summaries : []);
        if (data.vector_status) setVectorStatus(data.vector_status);
      }
    } catch (e) {
      console.error('Errore fetch memories:', e);
    } finally {
      setLoadingMemories(false);
    }
  };

  const handleReindexProjectsMemory = async () => {
    setReindexingProjects(true);
    try {
      const res = await fetch(getApi('/api/memories/reindex-projects'), { method: 'POST' });
      if (res.ok) {
        await fetchMemories();
      }
    } catch (e) {
      console.error('Errore reindex progetti memoria:', e);
    } finally {
      setReindexingProjects(false);
    }
  };

  const handleAddMemory = async () => {
    const clean = newMemoryText.trim();
    if (!clean) return;
    try {
      const res = await fetch(getApi('/api/memories'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ content: clean, category: 'fact', scope: 'global', importance: 5 })
      });
      if (res.ok) {
        setNewMemoryText('');
        await fetchMemories();
      }
    } catch (e) {
      console.error('Errore salvataggio memoria:', e);
    }
  };

  const handleDeleteMemory = async (memoryId: string) => {
    try {
      const res = await fetch(getApi(`/api/memories/${memoryId}`), { method: 'DELETE' });
      if (res.ok) {
        setMemories(prev => prev.filter(m => m.id !== memoryId));
      }
    } catch (e) {
      console.error('Errore eliminazione memoria:', e);
    }
  };

  const handleClearMemories = async () => {
    try {
      const res = await fetch(getApi('/api/memories'), { method: 'DELETE' });
      if (res.ok) {
        setMemories([]);
        setMemorySummaries([]);
      }
    } catch (e) {
      console.error('Errore reset memoria:', e);
    }
  };

  useEffect(() => {
    if (activeTab === 'projects') {
      fetchProjects(false);
    } else if (activeTab === 'settings') {
      fetchMemories();
    }
  }, [activeTab]);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, [messages, streamingContent, streamingReasoning]);

  useEffect(() => {
    detectClientHardware().then(setClientDevice).catch(() => {});
    fetchStatus();
    fetchModels();
    fetchSettings();
    fetchMemories();
    fetch(getApi('/api/voice/voices')).then(r => (r.ok ? r.json() : null)).then(d => {
      if (d?.voices?.length) setAvailableVoices(d.voices);
      if (d?.languages?.length) setAvailableLanguages(d.languages);
    }).catch(() => {});
    fetchProvidersStatus();
    fetchConversations();
    fetchImageModels();
    fetchGgufCatalog();
    fetchGallery();
    scanSystemModels();
    autoDetectServer();
    const interval = setInterval(fetchStatus, 8000);
    return () => clearInterval(interval);
  }, []);

  // Polling progresso generazione immagini quando attivo
  useEffect(() => {
    let interval: any = null;
    if (['swapping_vram', 'downloading', 'loading_model', 'generating'].includes(mediaJob.status)) {
      interval = setInterval(pollMediaStatus, 1500);
    }
    return () => {
      if (interval) clearInterval(interval);
    };
  }, [mediaJob.status]);

  // Se l'utente apre il tab media ricarica galleria e modelli
  useEffect(() => {
    if (activeTab === 'media') {
      fetchImageModels();
      fetchGallery();
      pollMediaStatus();
    }
  }, [activeTab]);

  return (
    <div className="flex h-[100dvh] w-screen overflow-hidden bg-zinc-950 text-zinc-100 font-sans select-none relative">
      {/* FLOATING STATUS PILL (SAFE-AREA SAFE, APPLE STUDIO STYLE) */}
      {!serverOnline && (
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
                onClick={() => autoDetectServer(`http://${status.tailscale_ip}:8000`)}
                className="px-2.5 py-1 rounded-xl bg-purple-600/30 hover:bg-purple-600/50 text-purple-200 border border-purple-500/40 text-[10px] font-semibold transition-all cursor-pointer flex items-center gap-1"
              >
                <Globe className="h-3 w-3 text-purple-300" />
                <span>Tailscale ({status.tailscale_ip})</span>
              </button>
            )}
            {status?.lan_ip && (
              <button
                type="button"
                onClick={() => autoDetectServer(`http://${status.lan_ip}:8000`)}
                className="px-2.5 py-1 rounded-xl bg-zinc-800 hover:bg-zinc-700 text-zinc-300 border border-zinc-700 text-[10px] font-semibold transition-all cursor-pointer flex items-center gap-1"
              >
                <Server className="h-3 w-3 text-zinc-400" />
                <span>LAN ({status.lan_ip})</span>
              </button>
            )}
            <button
              type="button"
              onClick={() => autoDetectServer()}
              className="p-1 rounded-xl bg-amber-500/20 hover:bg-amber-500/30 text-amber-100 text-[10px] font-semibold transition-all cursor-pointer"
              title="Riprova auto-detect"
            >
              <RefreshCw className="h-3 w-3" />
            </button>
          </div>
        </div>
      )}

      {/* SIDEBAR OVERLAY MOBILE */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/70 backdrop-blur-xs md:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* SIDEBAR (GEMINI DARK SURFACE) */}
      <aside
        className={`fixed md:static inset-y-0 left-0 z-50 flex w-72 flex-col border-r border-white/[0.06] bg-[#1e1f20] transition-transform duration-300 ease-in-out md:translate-x-0 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        {/* BRAND / GPU STATUS */}
        <div className="safe-top-padding p-4 border-b border-white/[0.06]">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <div className="flex h-8 w-8 items-center justify-center rounded-full bg-[#282a2c]">
                <GeminiSparkle size="sm" />
              </div>
              <div>
                <h1 className="font-semibold text-sm tracking-tight text-[#e3e3e3]">OmniLocal</h1>
                <p className="text-[11px] text-[#8e918f]">
                  {status?.context_size ? `${Math.round(status.context_size / 1024)}K ctx` : `${Math.round((settings.context_window || 51200) / 1024)}K ctx`} • Locale & Privato
                </p>
              </div>
            </div>
            <button
              onClick={() => setSidebarOpen(false)}
              className="p-1.5 rounded-full text-[#9aa0a6] hover:text-[#e3e3e3] hover:bg-[#282a2c] md:hidden"
            >
              <X className="h-5 w-5" />
            </button>
          </div>

          {/* TELEMETRIA HARDWARE COMPATTA */}
          <div className="mt-3 rounded-2xl bg-[#131314] p-2.5 border border-white/[0.06] text-xs space-y-2">
            <div className="flex items-center justify-between pb-1 border-b border-zinc-800/60">
              <div className="flex items-center gap-1">
                <button
                  type="button"
                  onClick={() => {
                    setDeviceTarget('device');
                    if (deviceModels.length > 0) setSelectedModel(deviceModels[0].id);
                  }}
                  className={`px-2 py-0.5 rounded text-[10px] font-semibold transition-colors cursor-pointer ${
                    deviceTarget === 'device'
                      ? 'bg-emerald-600/30 text-emerald-300 border border-emerald-500/40'
                      : 'text-zinc-500 hover:text-zinc-300'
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
                  className={`px-2 py-0.5 rounded text-[10px] font-semibold transition-colors cursor-pointer ${
                    deviceTarget === 'server'
                      ? 'bg-purple-600/30 text-purple-300 border border-purple-500/40'
                      : 'text-zinc-500 hover:text-zinc-300'
                  }`}
                >
                  🖥️ {serverGpuName}
                </button>
              </div>
              <span className="text-[10px] text-zinc-400 font-mono">
                {deviceTarget === 'device' ? clientDevice.tag : (status?.gpu?.temp_c ? `${status.gpu.temp_c}°C` : '40°C')}
              </span>
            </div>

            {deviceTarget === 'device' ? (
              <div>
                <div className="flex items-center justify-between text-zinc-300 font-medium mb-1">
                  <span className="flex items-center gap-1.5 text-[11px] text-emerald-400 truncate max-w-[140px]">
                    <span className="h-2 w-2 rounded-full bg-emerald-400 animate-pulse" />
                    {clientDevice.npu}
                  </span>
                  <span className="text-[10px] text-zinc-400 font-mono">~{phoneRam.modelGb} GB Modello</span>
                </div>
                <div className="w-full bg-zinc-800 h-1.5 rounded-full overflow-hidden my-1">
                  <div
                    className="bg-gradient-to-r from-emerald-500 to-cyan-400 h-full rounded-full transition-all duration-500"
                    style={{ width: `${phoneRam.pct}%` }}
                  />
                </div>
                <div className="flex justify-between text-[10px] text-zinc-400 font-mono">
                  <span>RAM: {phoneRam.totalUsedGb} / {phoneRam.totalRamGb} GB</span>
                  <span className="text-emerald-400 font-semibold">100% Locale</span>
                </div>
              </div>
            ) : (
              <div>
                <div className="flex items-center justify-between text-zinc-300 font-medium mb-1">
                  <span className="flex items-center gap-1.5 text-[11px] truncate max-w-[150px]">
                    <span className="h-2 w-2 rounded-full bg-purple-400 animate-pulse" />
                    {serverGpuName} ({serverGpuVram})
                  </span>
                  <span className="text-[10px] text-zinc-400 font-mono">
                    {status?.gpu?.memory_used_mb ? `${(status.gpu.memory_used_mb / 1024).toFixed(1)} GB` : '0 GB'}
                  </span>
                </div>
                <div className="w-full bg-zinc-800 h-1.5 rounded-full overflow-hidden my-1">
                  <div
                    className="bg-purple-500 h-full rounded-full transition-all duration-500"
                    style={{
                      width: `${status && status.gpu.memory_total_mb > 0 ? Math.round((status.gpu.memory_used_mb / status.gpu.memory_total_mb) * 100) : 50}%`
                    }}
                  />
                </div>
                <div className="flex justify-between text-[10px] text-zinc-400">
                  <span>VRAM: {status ? Math.round(status.gpu.memory_used_mb / 1024) : 0} / {status?.gpu?.memory_total_mb ? Math.round(status.gpu.memory_total_mb / 1024) : 32} GB</span>
                  <span>{serverOnline ? 'Online' : 'Offline'}</span>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* NAV TABS (GEMINI PILLS) */}
        <div className="p-2.5 space-y-1">
          <button
            onClick={() => { setActiveTab('chat'); setSidebarOpen(false); }}
            className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-full text-sm font-medium transition-colors ${
              activeTab === 'chat'
                ? 'bg-[#004a77]/65 text-[#c2e7ff]'
                : 'text-[#c4c7c5] hover:text-[#e3e3e3] hover:bg-[#282a2c]'
            }`}
          >
            <MessageSquare className="h-4 w-4" />
            Chat
          </button>
          <button
            onClick={() => { setActiveTab('media'); setSidebarOpen(false); }}
            className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-full text-sm font-medium transition-colors ${
              activeTab === 'media'
                ? 'bg-[#004a77]/65 text-[#c2e7ff]'
                : 'text-[#c4c7c5] hover:text-[#e3e3e3] hover:bg-[#282a2c]'
            }`}
          >
            <ImageIcon className="h-4 w-4" />
            Media Studio
          </button>
          <button
            onClick={() => { setActiveTab('projects'); setSidebarOpen(false); }}
            className={`w-full flex items-center gap-3 px-3.5 py-2.5 rounded-full text-sm font-medium transition-colors cursor-pointer ${
              activeTab === 'projects'
                ? 'bg-[#004a77]/65 text-[#c2e7ff]'
                : 'text-[#c4c7c5] hover:text-[#e3e3e3] hover:bg-[#282a2c]'
            }`}
          >
            <FolderGit2 className="h-4 w-4" />
            Progetti & Agente
          </button>
          <button
            onClick={() => { setActiveTab('settings'); setSidebarOpen(false); }}
            className={`w-full flex items-center justify-between px-3.5 py-2.5 rounded-full text-sm font-medium transition-colors cursor-pointer ${
              activeTab === 'settings'
                ? 'bg-[#004a77]/65 text-[#c2e7ff]'
                : 'text-[#c4c7c5] hover:text-[#e3e3e3] hover:bg-[#282a2c]'
            }`}
          >
            <span className="flex items-center gap-3">
              <Settings className="h-4 w-4" />
              Impostazioni
            </span>
            <span className="text-[10px] text-[#c2e7ff] bg-[#131314]/80 px-2 py-0.5 rounded-full font-mono">
              {Math.round((settings.context_window || 51200) / 1024)}K
            </span>
          </button>
        </div>

        {/* NUOVA CHAT (GEMINI PILL) */}
        <div className="px-3 pt-1">
          <button
            onClick={handleNewChat}
            className="w-full flex items-center justify-center gap-2 rounded-full bg-[#282a2c] hover:bg-[#333537] border border-white/[0.06] px-4 py-2.5 text-sm font-medium text-[#e3e3e3] transition-colors cursor-pointer"
          >
            <Plus className="h-4 w-4" />
            Nuova chat
          </button>
        </div>

        {/* CRONOLOGIA CHAT */}
        <div className="flex-1 overflow-y-auto px-2 py-3 space-y-1">
          <div className="px-2 pb-1 text-[11px] font-semibold uppercase tracking-wider text-zinc-500">
            Cronologia
          </div>
          {conversations.map(conv => (
            <div
              key={conv.id}
              onClick={() => loadConversation(conv.id)}
              className={`group relative flex items-center justify-between rounded-lg px-2.5 py-2 text-sm cursor-pointer transition-colors ${
                activeConvId === conv.id
                  ? 'bg-zinc-800 text-zinc-100 font-medium'
                  : 'text-zinc-400 hover:bg-zinc-800/50 hover:text-zinc-200'
              }`}
            >
              <div className="flex items-center gap-2 overflow-hidden pr-6">
                <MessageSquare className="h-3.5 w-3.5 shrink-0 text-zinc-500 group-hover:text-zinc-300" />
                {editingTitleId === conv.id ? (
                  <input
                    type="text"
                    value={editTitleValue}
                    onChange={e => setEditTitleValue(e.target.value)}
                    onKeyDown={e => e.key === 'Enter' && handleSaveTitle(conv.id)}
                    onBlur={() => handleSaveTitle(conv.id)}
                    autoFocus
                    className="w-full bg-zinc-950 px-1 py-0.5 text-xs text-white rounded-sm border border-purple-500 outline-none"
                    onClick={e => e.stopPropagation()}
                  />
                ) : (
                  <span className="truncate text-xs">{conv.title}</span>
                )}
              </div>

              <div className="absolute right-1 flex items-center gap-0.5 opacity-0 group-hover:opacity-100 transition-opacity">
                <button
                  onClick={e => {
                    e.stopPropagation();
                    setEditingTitleId(conv.id);
                    setEditTitleValue(conv.title);
                  }}
                  className="p-1 text-zinc-400 hover:text-zinc-100 hover:bg-zinc-700 rounded-sm"
                  title="Rinomina"
                >
                  <Edit2 className="h-3 w-3" />
                </button>
                <button
                  onClick={e => handleDeleteConversation(conv.id, e)}
                  className="p-1 text-zinc-400 hover:text-red-400 hover:bg-zinc-700 rounded-sm"
                  title="Elimina"
                >
                  <Trash2 className="h-3 w-3" />
                </button>
              </div>
            </div>
          ))}
          {conversations.length === 0 && (
            <p className="px-3 py-4 text-center text-xs text-zinc-500 italic">
              Nessuna chat recente
            </p>
          )}
        </div>

        {/* FOOTER DISPOSITIVO */}
        <div className="safe-bottom-padding p-3 border-t border-zinc-800 text-[11px] text-zinc-500 flex items-center justify-between">
          <span className="flex items-center gap-1.5">
            {deviceTarget === 'device' ? (
              <>
                <Smartphone className="h-3.5 w-3.5 text-blue-400" />
                <span className="text-blue-300 font-medium">{clientDevice.short} Locale (~{phoneRam.modelGb} GB RAM)</span>
              </>
            ) : (
              <>
                <Server className="h-3.5 w-3.5 text-emerald-400" />
                <span>{serverGpuName} Online</span>
              </>
            )}
          </span>
          <span className="text-zinc-400">v2.3.0</span>
        </div>
      </aside>

      {/* CONTENUTO PRINCIPALE (GEMINI SURFACE #131314) */}
      <main className="flex-1 flex flex-col h-full overflow-hidden bg-[#131314] relative">
        {/* HEADER TOP MINIMALE STILE GEMINI */}
        <header className="safe-top-padding flex flex-col justify-end px-3 sm:px-5 pb-2 bg-[#131314]/95 backdrop-blur-md z-10 border-b border-white/[0.05]">
          <div className="flex items-center justify-between w-full h-11 gap-2">
            <div className="flex items-center gap-2 min-w-0">
              <button
                onClick={() => setSidebarOpen(true)}
                className="p-2 rounded-full text-[#c4c7c5] hover:text-[#e3e3e3] hover:bg-[#282a2c] active:scale-95 transition-all md:hidden shrink-0"
                title="Apri menu"
              >
                <Menu className="h-5 w-5" />
              </button>
              <div className="flex items-center gap-2 min-w-0">
                <GeminiSparkle size="sm" />
                <span className="text-base font-medium text-[#e3e3e3] tracking-tight truncate">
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
                        onClick={() => handleActivateProvider('local', { unload_gpu: false })}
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
                        onClick={() => handleActivateProvider('strata', { unload_gpu: true })}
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
                            handleActivateProvider('api', { unload_gpu: true });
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
                                handleLoadModelToGpu(val);
                              }
                            }}
                            disabled={isLoadingModel}
                            className="appearance-none bg-[#1e1f20] hover:bg-[#282a2c] border border-white/[0.07] rounded-full px-3 py-1 pr-7 text-xs font-medium text-[#c4c7c5] focus:outline-none transition-colors cursor-pointer disabled:opacity-50 max-w-[180px] truncate"
                          >
                            {(deviceTarget === 'device' ? deviceModels : (models.length > 0 ? models : [
                              { id: 'LFM2.5-24B-A2B-UD-Q4_K_XL.gguf', name: 'LFM2.5 24B', active: false, vram_mb: 17000, context_tokens: 51200, type: 'GPU' }
                            ])).map(m => (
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
                            onClick={handleUnloadGpuAll}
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
                        {status?.active_model || (settings.llm_provider === 'strata' ? 'Strata · Qwen4' : (settings.api_model || 'Configura API'))}
                      </button>
                    )}
                  </>
                )}
              </div>
            </div>

            {/* CONTROLLI DESTRA HEADER */}
            <div className="flex items-center gap-1.5 shrink-0">
              {/* Mobile model & provider picker compact */}
              <div className="relative sm:hidden">
                {activeTab === 'media' ? (
                  <select
                    value={selectedImageModel}
                    onChange={e => setSelectedImageModel(e.target.value)}
                    disabled={isLoadingModel}
                    className="appearance-none bg-[#1e1f20] border border-white/[0.08] rounded-full px-2.5 py-1 pr-6 text-[11px] font-medium text-[#e3e3e3] focus:outline-none max-w-[140px] truncate"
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
                        await handleActivateProvider('strata', { unload_gpu: true });
                      } else if (val === '__provider__:api') {
                        if (settings.api_model) {
                          await handleActivateProvider('api', { unload_gpu: true });
                        } else {
                          setActiveTab('settings');
                        }
                      } else {
                        if ((settings.llm_provider || 'local') !== 'local') {
                          await handleActivateProvider('local', { unload_gpu: false });
                        }
                        setSelectedModel(val);
                        if (deviceTarget === 'server') handleLoadModelToGpu(val);
                      }
                    }}
                    disabled={isLoadingModel}
                    className={`appearance-none border rounded-full px-2.5 py-1 pr-6 text-[11px] font-medium focus:outline-none max-w-[165px] truncate ${
                      settings.llm_provider === 'strata'
                        ? 'bg-emerald-500/15 border-emerald-500/35 text-emerald-200'
                        : settings.llm_provider === 'api'
                          ? 'bg-sky-500/15 border-sky-500/35 text-sky-200'
                          : 'bg-[#1e1f20] border-white/[0.08] text-[#e3e3e3]'
                    }`}
                  >
                    <optgroup label="Provider / API">
                      <option value="__provider__:strata">
                        Strata{strataInstances.length ? ' ●' : ''} · {strataInstances[0]?.model_id || settings.strata_model || 'qwen4-35b-a3b-balanced'}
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
                className="flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-[#1e1f20] hover:bg-[#282a2c] border border-white/[0.07] text-[11px] text-[#c4c7c5] transition-colors cursor-pointer"
                title="Configura finestra di contesto, temperatura e modello"
              >
                <span className={`h-1.5 w-1.5 rounded-full ${isLoadingModel ? 'bg-amber-400 animate-ping' : (activeModelInfo?.status === 'ready' || deviceTarget === 'device' ? 'bg-emerald-400' : 'bg-zinc-500')}`} />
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

        {/* MODALE IMPOSTAZIONI GLOBALI MODELLO */}
        {settingsOpen && (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-xs p-4">
            <div className="w-full max-w-lg rounded-2xl border border-zinc-800 bg-zinc-900 p-6 space-y-5 shadow-2xl overflow-y-auto max-h-[85vh]">
              <div className="flex items-center justify-between border-b border-zinc-800 pb-3">
                <div className="flex items-center gap-2">
                  <Sliders className="h-5 w-5 text-purple-400" />
                  <h3 className="font-semibold text-base text-zinc-100">
                    Parametri Globali del Modello
                  </h3>
                </div>
                <button
                  onClick={() => setSettingsOpen(false)}
                  className="p-1 text-zinc-400 hover:text-zinc-200 rounded-md"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>

              {/* INDIRIZZO SERVER (PER APK MOBILE) */}
              <div className="space-y-1.5 p-3 rounded-xl bg-zinc-950 border border-zinc-800">
                <label className="text-xs font-medium text-zinc-200 flex items-center gap-1.5">
                  <Server className="h-3.5 w-3.5 text-emerald-400" />
                  Indirizzo Server AI (Tailscale o LAN)
                </label>
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={serverUrl}
                    onChange={e => setServerUrl(e.target.value)}
                    placeholder="http://127.0.0.1:8000"
                    className="flex-1 bg-zinc-900 border border-zinc-700/80 rounded-lg px-2.5 py-1.5 text-xs text-zinc-200 font-mono outline-none"
                  />
                  <button
                    type="button"
                    onClick={() => setServerUrl(getServerBaseUrl())}
                    className="px-2.5 py-1.5 rounded-lg bg-zinc-800 text-[10px] text-zinc-300 hover:text-white"
                  >
                    Reset
                  </button>
                </div>
                <p className="text-[10px] text-zinc-500">
                  Inserisci l&apos;IP LAN o Tailscale dell&apos;host GPU (es. <code>http://&lt;ip-host&gt;:8000</code>).
                </p>
              </div>

              {/* SELEZIONE MODELLI PREDEFINITI & GESTIONE MANUALE */}
              <div className="space-y-3 p-3.5 rounded-xl bg-purple-950/20 border border-purple-500/30">
                <div className="flex items-center justify-between border-b border-purple-500/20 pb-2">
                  <div className="flex items-center gap-2">
                    <Sparkles className="h-4 w-4 text-purple-400" />
                    <span className="text-xs font-semibold text-zinc-100">Modelli Predefiniti & Selezione Manuale</span>
                  </div>
                  <span className="text-[10px] text-purple-300 font-mono">Persistente</span>
                </div>

                {/* Modello Chat & Vision Predefinito */}
                <div className="space-y-1">
                  <label className="text-xs font-medium text-zinc-300 flex items-center justify-between">
                    <span>💬 Modello Chat & Vision Predefinito:</span>
                    <span className="text-[10px] text-zinc-400">{models.length} disponibili</span>
                  </label>
                  <select
                    value={settings.default_chat_model || selectedModel}
                    onChange={e => {
                      const val = e.target.value;
                      setSettings({ ...settings, default_chat_model: val });
                      setSelectedModel(val);
                    }}
                    className="w-full bg-zinc-950 border border-zinc-700/80 rounded-xl px-3 py-2 text-xs text-zinc-200 focus:outline-none focus:border-purple-500 cursor-pointer"
                  >
                    {models.map(m => (
                      <option key={m.id} value={m.id}>
                        {m.name} {m.id === (settings.default_chat_model || selectedModel) ? '⭐ (Predefinito)' : ''}
                      </option>
                    ))}
                  </select>
                  <p className="text-[10px] text-zinc-500">
                    Modello linguistico principale che verrà caricato automaticamente per tutte le nuove chat.
                  </p>
                </div>

                {/* Modello Immagini & Diffusione Predefinito */}
                <div className="space-y-1 pt-1 border-t border-purple-500/15">
                  <label className="text-xs font-medium text-zinc-300 flex items-center justify-between">
                    <span>🎨 Modello Immagini / Diffusione Predefinito:</span>
                    <span className="text-[10px] text-purple-300">{imageModels.length} disponibili</span>
                  </label>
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
                    className="w-full bg-zinc-950 border border-zinc-700/80 rounded-xl px-3 py-2 text-xs text-purple-200 font-medium focus:outline-none focus:border-purple-500 cursor-pointer"
                  >
                    {imageModels.map(m => (
                      <option key={m.id} value={m.id}>
                        {m.name} ({m.badge}) {m.id === (settings.default_image_model || selectedImageModel) ? '⭐ (Predefinito)' : ''}
                      </option>
                    ))}
                  </select>
                  <p className="text-[10px] text-zinc-500">
                    Modello artistico primario selezionato nello Studio Immagini (Qwen-Image 2.1, Krea 2 o safetensors locali).
                  </p>
                </div>
              </div>

              {/* 1. TEMPERATURA */}
              <div className="space-y-1.5">
                <div className="flex justify-between text-xs font-medium">
                  <span className="text-zinc-200">Temperatura (Creatività vs Precisione)</span>
                  <span className="text-purple-400 font-mono font-semibold">{settings.temperature}</span>
                </div>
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
                  <span>1.5 (Molto creativo)</span>
                </div>
              </div>

              {/* 2. LIVELLO DI RAGIONAMENTO (THINKING EFFORT) */}
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-zinc-200 flex items-center gap-1.5">
                  <Sparkles className="h-3.5 w-3.5 text-purple-400" />
                  Livello di Ragionamento (Processo di Pensiero)
                </label>
                <div className="grid grid-cols-4 gap-2">
                  {(['off', 'low', 'medium', 'high'] as const).map(effort => (
                    <button
                      key={effort}
                      type="button"
                      onClick={() => setSettings({ ...settings, reasoning_effort: effort })}
                      className={`px-2 py-2 rounded-xl text-xs font-medium border transition-colors ${
                        settings.reasoning_effort === effort
                          ? 'bg-purple-600/20 text-purple-300 border-purple-500'
                          : 'bg-zinc-950 border-zinc-800 text-zinc-400 hover:text-zinc-200'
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

              {/* 3. FINESTRA DI CONTESTO & MAX TOKENS */}
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-zinc-200">
                  Lunghezza Massima Risposta (Max Tokens)
                </label>
                <select
                  value={settings.max_tokens}
                  onChange={e => setSettings({ ...settings, max_tokens: parseInt(e.target.value) })}
                  className="w-full bg-[#131314] border border-white/10 rounded-xl px-3 py-2 text-xs text-zinc-200 focus:outline-none focus:border-blue-400"
                >
                  <option value={2048}>2.048 token (Breve e compatto)</option>
                  <option value={4096}>4.096 token (Standard raccomandato)</option>
                  <option value={8192}>8.192 token (Risposte lunghe e dettagliate)</option>
                  <option value={16384}>16.384 token (Generazione codice esteso)</option>
                </select>
              </div>

              <div className="space-y-1.5">
                <label className="text-xs font-medium text-zinc-200 flex items-center justify-between">
                  <span>Finestra di Contesto (Context Window)</span>
                  <span className="text-[10px] font-mono text-blue-300">{Math.round((settings.context_window || 51200) / 1024)}K token</span>
                </label>
                <select
                  value={settings.context_window || 51200}
                  onChange={e => setSettings({ ...settings, context_window: parseInt(e.target.value) })}
                  className="w-full bg-[#131314] border border-white/10 rounded-xl px-3 py-2 text-xs text-zinc-200 focus:outline-none focus:border-blue-400"
                >
                  <option value={16384}>16.384 token (~16K • Leggero)</option>
                  <option value={32768}>32.768 token (~32K • Bilanciato)</option>
                  <option value={51200}>51.200 token (~50K • Consigliato)</option>
                  <option value={65536}>65.536 token (~64K • Lungo)</option>
                  <option value={98304}>98.304 token (~96K • Extra)</option>
                  <option value={131072}>131.072 token (~128K • Massimo)</option>
                </select>
              </div>

              {/* 4. ACCESSO A INTERNET (WEB SEARCH) */}
              <div className="flex items-center justify-between p-3 rounded-xl bg-zinc-950 border border-zinc-800">
                <div className="space-y-0.5">
                  <div className="flex items-center gap-2 text-xs font-medium text-zinc-200">
                    <Globe className="h-4 w-4 text-blue-400" />
                    Accesso a Internet in tempo reale
                  </div>
                  <p className="text-[11px] text-zinc-400">
                    Cerca informazioni web recenti prima di rispondere.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setSettings({ ...settings, web_search: settings.web_search === 'on' ? 'off' : 'on' })}
                  className={`w-12 h-6 rounded-full transition-colors relative p-0.5 ${
                    settings.web_search === 'on' ? 'bg-blue-600' : 'bg-zinc-800'
                  }`}
                >
                  <div
                    className={`w-5 h-5 rounded-full bg-white transition-transform ${
                      settings.web_search === 'on' ? 'translate-x-6' : 'translate-x-0'
                    }`}
                  />
                </button>
              </div>

              {/* 4-BIS. MODALITÀ AGENTE PC UNIVERSALE */}
              {renderAgentPermissionControls()}

              {/* 5. LIVELLI DI RESTRIZIONE & MODALITÀ */}
              <div className="space-y-1.5">
                <label className="text-xs font-medium text-zinc-200 flex items-center gap-1.5">
                  <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
                  Livello di Restrizione & Modalità
                </label>
                <div className="space-y-2">
                  {[
                    {
                      id: 'uncensored',
                      title: 'Libero / Uncensored (Consigliato per Qwen)',
                      desc: 'Nessun rifiuto morale o censura non necessaria.',
                      icon: Unlock
                    },
                    {
                      id: 'coder',
                      title: 'Senior Coder & Reverse Engineering',
                      desc: 'Focalizzato su architettura software e codice pulito.',
                      icon: Code2
                    },
                    {
                      id: 'helpful',
                      title: 'Assistente Standard',
                      desc: 'Tono amichevole, strutturato e rassicurante.',
                      icon: Lock
                    }
                  ].map(item => {
                    const IconComp = item.icon;
                    return (
                      <div
                        key={item.id}
                        onClick={() => setSettings({ ...settings, restriction_level: item.id as any })}
                        className={`p-3 rounded-xl border cursor-pointer transition-colors flex items-start gap-3 ${
                          settings.restriction_level === item.id
                            ? 'bg-purple-600/15 border-purple-500 text-zinc-100'
                            : 'bg-zinc-950 border-zinc-800 text-zinc-400 hover:text-zinc-200'
                        }`}
                      >
                        <IconComp className={`h-4 w-4 mt-0.5 shrink-0 ${settings.restriction_level === item.id ? 'text-purple-400' : 'text-zinc-500'}`} />
                        <div>
                          <div className="text-xs font-medium text-zinc-200">{item.title}</div>
                          <div className="text-[10px] text-zinc-400">{item.desc}</div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>

              {/* SELEZIONE TARGET ESECUZIONE IBRIDA (SERVER VS TELEFONO) */}
              <div className="space-y-2 pt-2 border-t border-zinc-800/80">
                <label className="text-xs font-semibold text-zinc-300 flex items-center gap-1.5">
                  <Smartphone className="h-4 w-4 text-purple-400" />
                  Target Architettura Ibrida (Edge vs Server):
                </label>
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                  <div
                    onClick={() => setDeviceTarget('server')}
                    className={`p-2.5 rounded-xl border cursor-pointer transition-all flex flex-col justify-between ${
                      deviceTarget === 'server'
                        ? 'bg-purple-600/20 border-purple-500 text-white shadow-xs'
                        : 'bg-zinc-950 border-zinc-800 text-zinc-400 hover:text-zinc-200'
                    }`}
                  >
                    <div className="flex items-center gap-2 mb-1">
                      <Server className="h-4 w-4 text-purple-400" />
                      <span className="text-xs font-semibold">🖥️ Server GPU</span>
                    </div>
                    <span className="text-[10px] text-zinc-400">{serverGpuName} ({serverGpuVram}) per modelli pesanti</span>
                  </div>

                  <div
                    onClick={() => setDeviceTarget('device')}
                    className={`p-2.5 rounded-xl border cursor-pointer transition-all flex flex-col justify-between ${
                      deviceTarget === 'device'
                        ? 'bg-purple-600/20 border-purple-500 text-white shadow-xs'
                        : 'bg-zinc-950 border-zinc-800 text-zinc-400 hover:text-zinc-200'
                    }`}
                  >
                    <div className="flex items-center gap-2 mb-1">
                      <Smartphone className="h-4 w-4 text-emerald-400" />
                      <span className="text-xs font-semibold">📱 {clientDevice.name}</span>
                    </div>
                    <span className="text-[10px] text-zinc-400">100% Offline in RAM (Gemma 4B, Qwen 3B, SDXS)</span>
                  </div>

                  <div
                    onClick={() => setDeviceTarget('hybrid')}
                    className={`p-2.5 rounded-xl border cursor-pointer transition-all flex flex-col justify-between ${
                      deviceTarget === 'hybrid'
                        ? 'bg-purple-600/20 border-purple-500 text-white shadow-xs'
                        : 'bg-zinc-950 border-zinc-800 text-zinc-400 hover:text-zinc-200'
                    }`}
                  >
                    <div className="flex items-center gap-2 mb-1">
                      <Sparkles className="h-4 w-4 text-cyan-400" />
                      <span className="text-xs font-semibold">⚡ Ibrido Intelligente</span>
                    </div>
                    <span className="text-[10px] text-zinc-400">Prompt sul dispositivo, elaborazione pesante su server</span>
                  </div>
                </div>
              </div>

              {/* GESTIONE CARTELLE & AUTO-DISCOVERY MODELLI */}
              <div className="space-y-2 pt-2 border-t border-zinc-800/80">
                <div className="flex items-center justify-between">
                  <label className="text-xs font-semibold text-zinc-300 flex items-center gap-1.5">
                    <HardDrive className="h-4 w-4 text-indigo-400" />
                    Auto-Discovery & Cartelle Modelli:
                  </label>
                  <button
                    type="button"
                    onClick={scanSystemModels}
                    disabled={scanningModels}
                    className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-zinc-200 text-xs font-medium transition-colors disabled:opacity-50"
                  >
                    <RefreshCw className={`h-3 w-3 ${scanningModels ? 'animate-spin text-purple-400' : ''}`} />
                    <span>{scanningModels ? 'Scansione...' : 'Scansiona Dischi'}</span>
                  </button>
                </div>

                <div className="bg-zinc-950 rounded-xl p-3 border border-zinc-800 text-xs space-y-2">
                  <div className="text-[11px] text-zinc-400">
                    💡 <strong className="text-zinc-200">Zero-Config Open Source:</strong> Il sistema scansiona automaticamente Hugging Face Hub, <code className="text-purple-300">MODELS_DIR</code> e <code className="text-purple-300">./models</code>.
                  </div>

                  {scannedModels && (
                    <div className="space-y-1.5 pt-2 border-t border-zinc-800/60">
                      <div className="flex justify-between text-[11px]">
                        <span className="text-zinc-400">Modelli Diffusione (Immagini):</span>
                        <span className="font-semibold text-purple-300">{scannedModels.diffusion_models?.length || 0} trovati</span>
                      </div>
                      <div className="flex justify-between text-[11px]">
                        <span className="text-zinc-400">Modelli Linguistici (LLM GGUF):</span>
                        <span className="font-semibold text-indigo-300">{scannedModels.llm_models?.length || 0} trovati</span>
                      </div>
                      <div className="flex justify-between text-[11px]">
                        <span className="text-zinc-400">VAE & Text Encoders:</span>
                        <span className="font-semibold text-zinc-300">{(scannedModels.vae_models?.length || 0) + (scannedModels.text_encoders?.length || 0)} pronti</span>
                      </div>
                    </div>
                  )}

                  <div className="text-[10px] text-zinc-500 pt-1">
                    📱 <strong className="text-zinc-400">Auto-Scan {clientDevice.short}:</strong> Sul dispositivo puoi posizionare file <code className="text-zinc-400">.gguf</code> nella cartella Download o modelli per usarli direttamente offline.
                  </div>
                </div>
              </div>

              {/* PULSANTI AZIONE MODALE */}
              <div className="flex justify-end gap-2 pt-2 border-t border-zinc-800">
                <button
                  type="button"
                  onClick={() => setSettingsOpen(false)}
                  className="px-4 py-2 rounded-xl text-xs font-medium text-zinc-400 hover:text-zinc-200 hover:bg-zinc-800 transition-colors"
                >
                  Annulla
                </button>
                <button
                  type="button"
                  onClick={() => saveGlobalSettings(settings)}
                  disabled={savingSettings}
                  className="px-4 py-2 rounded-xl bg-purple-600 hover:bg-purple-500 text-white text-xs font-medium transition-colors shadow-xs"
                >
                  {savingSettings ? 'Salvataggio...' : 'Applica a Tutte le Chat'}
                </button>
              </div>
            </div>
          </div>
        )}

        {/* SEZIONE 1: CHAT (GEMINI DESIGN) */}
        {activeTab === 'chat' && (
          <div className="flex-1 flex flex-col h-[calc(100%-4rem)] overflow-hidden bg-[#131314]">
            {/* ULTRA-SLIM GEMINI EXECUTION TARGET BAR */}
            <div className="px-3 sm:px-4 py-1.5 flex items-center justify-center shrink-0">
              <div className="inline-flex items-center p-0.5 bg-[#1e1f20] border border-white/[0.06] rounded-full gap-0.5 text-[11px]">
                <button
                  type="button"
                  onClick={() => {
                    setDeviceTarget('server');
                    const best = pickBestServerModelId(models);
                    if (best) setSelectedModel(best);
                  }}
                  className={`flex items-center gap-1.5 py-1 px-3 rounded-full font-medium transition-all cursor-pointer ${
                    deviceTarget === 'server'
                      ? 'bg-[#282a2c] text-[#e3e3e3] shadow-xs'
                      : 'text-[#8e918f] hover:text-[#c4c7c5]'
                  }`}
                >
                  <Server className="h-3 w-3 text-blue-400" />
                  <span className="truncate max-w-[115px]">{serverGpuName.startsWith('NVIDIA ') ? serverGpuName.replace('NVIDIA ', '') : serverGpuName}</span>
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setDeviceTarget('device');
                    if (deviceModels.length > 0) setSelectedModel(deviceModels[0].id);
                  }}
                  className={`flex items-center gap-1.5 py-1 px-3 rounded-full font-medium transition-all cursor-pointer ${
                    deviceTarget === 'device'
                      ? 'bg-[#282a2c] text-[#e3e3e3] shadow-xs'
                      : 'text-[#8e918f] hover:text-[#c4c7c5]'
                  }`}
                >
                  <Smartphone className="h-3 w-3 text-emerald-400" />
                  <span className="truncate max-w-[95px]">{clientDevice.short}</span>
                </button>
                <button
                  type="button"
                  onClick={() => setDeviceTarget('hybrid')}
                  className={`flex items-center gap-1.5 py-1 px-3 rounded-full font-medium transition-all cursor-pointer ${
                    deviceTarget === 'hybrid'
                      ? 'bg-[#282a2c] text-[#e3e3e3] shadow-xs'
                      : 'text-[#8e918f] hover:text-[#c4c7c5]'
                  }`}
                >
                  <Sparkles className="h-3 w-3 text-purple-400" />
                  <span>Ibrido</span>
                </button>
              </div>
            </div>

            {/* FEED MESSAGGI GEMINI */}
            <div className="flex-1 overflow-y-auto px-3 sm:px-6 py-4 space-y-6 flex flex-col">
              {messages.length === 0 && !isStreaming && (
                <div className="flex flex-col items-start sm:items-center justify-center my-auto max-w-2xl mx-auto w-full py-6 px-2 space-y-6">
                  <div className="space-y-1.5 sm:text-center w-full">
                    <div className="flex sm:justify-center mb-3">
                      <GeminiSparkle size="lg" />
                    </div>
                    <h2 className="text-3xl sm:text-4xl font-semibold tracking-tight gemini-gradient-text">
                      Ciao Matteo
                    </h2>
                    <p className="text-xl sm:text-2xl text-[#8e918f] font-normal">
                      Come posso aiutarti oggi?
                    </p>
                    <p className="text-xs text-[#8e918f]/80 pt-1">
                      {deviceTarget === 'device'
                        ? `${clientDevice.name} (${clientDevice.type}) • Inferenza locale`
                        : `${serverGpuName} • Contesto ${status?.context_size ? Math.round(status.context_size / 1024) : Math.round((settings.context_window || 51200) / 1024)}K token • ${settings.agent_access_level === 'full' ? 'Pieno Potere' : 'Standard'}`}
                    </p>
                  </div>

                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 w-full">
                    {[
                      { label: 'Audit Rete', sub: '/audit sicurezza', cmd: '/audit' },
                      { label: 'Stato PC', sub: '/sys dischi & GPU', cmd: '/sys' },
                      { label: 'Codice', sub: '/coder progetto', cmd: '/coder Verifica lo stato del progetto' },
                      { label: 'Multi-Agente', sub: '/team parallelo', cmd: '/team Analizza sistema e sicurezza della rete' },
                    ].map(card => (
                      <button
                        key={card.label}
                        type="button"
                        onClick={() => handleSendMessage(card.cmd)}
                        className="p-3.5 text-left rounded-2xl bg-[#1e1f20] hover:bg-[#282a2c] active:scale-98 border border-white/[0.06] transition-all cursor-pointer flex flex-col justify-between min-h-[76px]"
                      >
                        <span className="text-xs font-medium text-[#e3e3e3]">{card.label}</span>
                        <span className="text-[11px] text-[#8e918f] font-mono truncate mt-1">{card.sub}</span>
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {/* LISTA MESSAGGI STILE GEMINI */}
              {messages.map(msg => (
                <div
                  key={msg.id}
                  className={`max-w-3xl mx-auto w-full flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}
                >
                  {msg.role === 'user' ? (
                    <div className="max-w-[85%] md:max-w-[75%] rounded-3xl px-5 py-3 text-[15px] leading-relaxed bg-[#282a2c] text-[#e3e3e3] select-text">
                      {msg.content}
                    </div>
                  ) : (
                    <div className="w-full flex items-start gap-3 sm:gap-4 text-[15px] text-[#e3e3e3]">
                      <div className="pt-1 hidden sm:block shrink-0">
                        <GeminiSparkle size="md" />
                      </div>
                      <div className="flex-1 min-w-0">
                        {/* AZIONI PC AGENT ESEGUITE */}
                        {renderToolTrace(msg.tool_events, msg.id)}

                        {/* PILL RAGIONAMENTO (THINKING) */}
                        {settings.reasoning_effort !== 'off' && msg.reasoning_content && (
                          <div className="mb-3 rounded-2xl bg-[#1e1f20] border border-white/[0.06] overflow-hidden text-xs">
                            <button
                              onClick={() => setShowThinking(!showThinking)}
                              className="flex items-center justify-between w-full px-3.5 py-2 text-[#c4c7c5] hover:text-white transition-colors cursor-pointer"
                            >
                              <span className="flex items-center gap-2 font-medium text-[12px]">
                                <GeminiSparkle size="sm" />
                                Mostra pensiero
                              </span>
                              {showThinking ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
                            </button>
                            {showThinking && (
                              <div className="px-3.5 pb-3 text-[#9aa0a6] text-[12px] leading-relaxed border-t border-white/[0.05] whitespace-pre-wrap font-mono">
                                {msg.reasoning_content}
                              </div>
                            )}
                          </div>
                        )}

                        {/* CORPO EDITORIALE GEMINI */}
                        <div className="prose prose-invert max-w-none break-words text-[15px] leading-7 text-[#e3e3e3] select-text">
                          <ReactMarkdown
                            remarkPlugins={[remarkGfm]}
                            components={{
                              code({ node, inline, className, children, ...props }: any) {
                                const match = /language-(\w+)/.exec(className || '');
                                const codeString = String(children).replace(/\n$/, '');
                                if (!inline && match) {
                                  return (
                                    <div className="my-3 rounded-2xl overflow-hidden border border-white/[0.08] bg-[#1e1f20]">
                                      <div className="flex items-center justify-between px-3.5 py-2 bg-[#282a2c]/70 border-b border-white/[0.06] text-[11px] text-[#c4c7c5] font-mono">
                                        <span>{match[1]}</span>
                                        <button
                                          onClick={() => copyToClipboard(codeString, `${msg.id}-${match[1]}`)}
                                          className="flex items-center gap-1 hover:text-white transition-colors cursor-pointer"
                                        >
                                          {copiedId === `${msg.id}-${match[1]}` ? (
                                            <>
                                              <Check className="h-3.5 w-3.5 text-emerald-400" />
                                              <span className="text-emerald-400">Copiato</span>
                                            </>
                                          ) : (
                                            <>
                                              <Copy className="h-3.5 w-3.5" />
                                              <span>Copia codice</span>
                                            </>
                                          )}
                                        </button>
                                      </div>
                                      <pre className="p-3.5 text-xs overflow-x-auto text-[#e3e3e3] font-mono">
                                        <code>{children}</code>
                                      </pre>
                                    </div>
                                  );
                                }
                                return (
                                  <code className="bg-[#282a2c] px-1.5 py-0.5 rounded-md text-[#c2e7ff] font-mono text-[13px]" {...props}>
                                    {children}
                                  </code>
                                );
                              }
                            }}
                          >
                            {msg.content}
                          </ReactMarkdown>
                        </div>

                        {/* BARRA AZIONI & TELEMETRIA (TOK/S + LATENZA) */}
                        <div className="mt-2.5 flex items-center justify-between gap-2 flex-wrap text-[11px] text-[#8e918f]">
                          <div className="flex items-center gap-2">
                            <button
                              type="button"
                              onClick={() => copyToClipboard(msg.content, msg.id)}
                              className="flex items-center gap-1.5 px-2.5 py-1 rounded-full hover:bg-[#1e1f20] hover:text-[#e3e3e3] transition-colors cursor-pointer"
                              title="Copia risposta"
                            >
                              {copiedId === msg.id ? (
                                <>
                                  <Check className="h-3.5 w-3.5 text-emerald-400" />
                                  <span className="text-emerald-400">Copiato</span>
                                </>
                              ) : (
                                <>
                                  <Copy className="h-3.5 w-3.5" />
                                  <span>Copia</span>
                                </>
                              )}
                            </button>
                            {msg.content && (
                              <button
                                type="button"
                                onClick={() => handleSpeakText(msg.id, msg.content)}
                                className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full transition-colors cursor-pointer ${
                                  speakingMsgId === msg.id
                                    ? 'bg-purple-500/20 text-purple-300'
                                    : 'hover:bg-[#1e1f20] hover:text-[#e3e3e3]'
                                }`}
                                title={speakingMsgId === msg.id ? 'Ferma lettura vocale' : 'Ascolta risposta con voce AI'}
                              >
                                {speakingMsgId === msg.id ? (
                                  <>
                                    <Square className="h-3 w-3" />
                                    <span>Stop</span>
                                  </>
                                ) : (
                                  <>
                                    <Volume2 className="h-3.5 w-3.5" />
                                    <span>Ascolta</span>
                                  </>
                                )}
                              </button>
                            )}
                            {msg.model && (
                              <span className="text-[#8e918f]/75 font-mono text-[10px] truncate max-w-[140px] sm:max-w-none">
                                {msg.model.split('\\').pop()?.replace('.gguf', '')}
                              </span>
                            )}
                          </div>

                          {msg.telemetry && (
                            <div className="inline-flex items-center gap-2 px-2.5 py-0.5 rounded-full bg-[#1e1f20] border border-white/[0.06] font-mono text-[10px] text-[#c4c7c5]">
                              <span className="text-emerald-400 font-semibold">
                                ⚡ {msg.telemetry.tokens_per_sec} tok/s
                              </span>
                              <span className="text-[#5f6368]">•</span>
                              <span>{msg.telemetry.duration_s}s</span>
                              <span className="text-[#5f6368]">•</span>
                              <span>{msg.telemetry.completion_tokens} tok</span>
                            </div>
                          )}
                        </div>
                      </div>
                    </div>
                  )}
                </div>
              ))}

              {/* MESSAGGIO IN STREAMING STILE GEMINI */}
              {isStreaming && (
                <div className="max-w-3xl mx-auto w-full flex items-start gap-3 sm:gap-4 text-[15px] text-[#e3e3e3]">
                  <div className="pt-1 hidden sm:block shrink-0">
                    <GeminiSparkle spinning size="md" />
                  </div>
                  <div className="flex-1 min-w-0">
                    {/* STATUS STREAMING */}
                    {webSearchProgress && (
                      <div className="mb-3 rounded-full bg-[#1e1f20] border border-white/[0.08] px-3.5 py-1.5 text-xs text-[#c2e7ff] inline-flex items-center gap-2">
                        <RefreshCw className="h-3.5 w-3.5 animate-spin text-blue-400 shrink-0" />
                        <span className="text-[11px] font-medium">{webSearchProgress}</span>
                      </div>
                    )}

                    {/* AZIONI PC AGENT IN STREAMING */}
                    {renderToolTrace(streamingTools, 'stream')}

                    {/* THOUGHT STREAMING */}
                    {settings.reasoning_effort !== 'off' && streamingReasoning && (
                      <div className="mb-3 rounded-2xl bg-[#1e1f20] border border-white/[0.06] overflow-hidden text-xs">
                        <div className="flex items-center gap-2 px-3.5 py-2 font-medium text-[12px] text-[#c4c7c5]">
                          <GeminiSparkle spinning size="sm" />
                          Sto ragionando...
                        </div>
                        <div className="px-3.5 pb-3 text-[#9aa0a6] text-[12px] leading-relaxed border-t border-white/[0.05] whitespace-pre-wrap font-mono">
                          {streamingReasoning}
                        </div>
                      </div>
                    )}

                    {/* TESTO IN STREAMING */}
                    <div className="prose prose-invert max-w-none break-words text-[15px] leading-7 text-[#e3e3e3] select-text">
                      <ReactMarkdown remarkPlugins={[remarkGfm]}>
                        {streamingContent}
                      </ReactMarkdown>
                    </div>

                    {/* TELEMETRIA LIVE IN STREAMING */}
                    <div className="mt-2.5 flex items-center gap-2 text-[11px] font-mono text-[#8e918f]">
                      <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-[#1e1f20] border border-white/[0.06] text-[#c4c7c5]">
                        <span className="h-1.5 w-1.5 rounded-full bg-blue-400 animate-pulse" />
                        {streamingStats ? (
                          <span>
                            ⚡ {streamingStats.tps} tok/s • {streamingStats.elapsedS}s • ~{streamingStats.estTokens} tok
                          </span>
                        ) : (
                          <span>Elaborazione su {deviceTarget === 'device' ? clientDevice.short : serverGpuName}...</span>
                        )}
                      </span>
                    </div>
                  </div>
                </div>
              )}

              <div ref={messagesEndRef} />
            </div>

            {/* COMPOSER FLOATING PILL STILE GEMINI */}
            <div className="safe-bottom-padding px-3 sm:px-6 pt-2 pb-4 bg-[#131314] relative">
              {(() => {
                const trimmed = inputText.trimStart();
                const autoSlash =
                  trimmed.startsWith('/') &&
                  !trimmed.slice(1).includes(' ') &&
                  !trimmed.includes('\n');
                const showPalette = slashManualOpen || autoSlash;
                if (!showPalette) return null;

                const filterToken = autoSlash ? trimmed.slice(1).toLowerCase() : '';
                const matched = slashCommands.filter(
                  c =>
                    !filterToken ||
                    c.command.toLowerCase().includes(filterToken) ||
                    c.title.toLowerCase().includes(filterToken) ||
                    c.badge.toLowerCase().includes(filterToken)
                );
                if (matched.length === 0) return null;
                const safeIdx = Math.min(slashActiveIdx, matched.length - 1);

                return (
                  <div className="max-w-3xl mx-auto mb-2.5 rounded-3xl border border-white/[0.08] bg-[#1e1f20] shadow-2xl overflow-hidden">
                    <div className="flex items-center justify-between px-4 py-2 border-b border-white/[0.06] text-[11px] text-[#c4c7c5]">
                      <span className="flex items-center gap-2 font-medium">
                        <GeminiSparkle size="sm" />
                        Agenti & Workflow Rapidi (`/`)
                      </span>
                      <button
                        type="button"
                        onClick={() => setSlashManualOpen(false)}
                        className="text-[#8e918f] hover:text-white px-1.5 cursor-pointer"
                      >
                        ✕
                      </button>
                    </div>
                    <div className="max-h-60 overflow-y-auto divide-y divide-white/[0.04]">
                      {matched.map((cmd, i) => (
                        <button
                          key={cmd.command}
                          type="button"
                          onClick={() => {
                            setInputText(`/${cmd.command} `);
                            setSlashManualOpen(false);
                            setSlashActiveIdx(0);
                            setTimeout(() => chatInputRef.current?.focus(), 20);
                          }}
                          className={`w-full px-4 py-2.5 text-left flex items-start justify-between gap-3 transition-colors cursor-pointer ${
                            i === safeIdx
                              ? 'bg-[#282a2c] text-white'
                              : 'hover:bg-[#282a2c]/60 text-[#e3e3e3]'
                          }`}
                        >
                          <div className="min-w-0">
                            <div className="flex items-center gap-2">
                              <span className="font-mono text-xs font-semibold text-[#c2e7ff]">
                                /{cmd.command}
                              </span>
                              <span className="text-xs font-medium text-[#e3e3e3] truncate">
                                {cmd.title}
                              </span>
                            </div>
                            <p className="text-[11px] text-[#8e918f] truncate mt-0.5">
                              {cmd.description}
                            </p>
                          </div>
                          <span className="px-2.5 py-0.5 rounded-full text-[10px] font-medium bg-[#131314] text-[#c4c7c5] shrink-0 border border-white/[0.06]">
                            {cmd.badge}
                          </span>
                        </button>
                      ))}
                    </div>
                  </div>
                );
              })()}

              <form
                onSubmit={e => {
                  e.preventDefault();
                  setSlashManualOpen(false);
                  handleSendMessage();
                }}
                className="max-w-3xl mx-auto bg-[#1e1f20] rounded-[28px] border border-white/[0.08] px-4 pt-3 pb-2.5 focus-within:border-white/20 transition-colors shadow-xl"
              >
                <textarea
                  ref={chatInputRef}
                  value={inputText}
                  onChange={e => {
                    setInputText(e.target.value);
                    setSlashActiveIdx(0);
                    if (slashManualOpen && e.target.value.includes(' ')) {
                      setSlashManualOpen(false);
                    }
                  }}
                  onKeyDown={e => {
                    const trimmed = inputText.trimStart();
                    const autoSlash =
                      trimmed.startsWith('/') &&
                      !trimmed.slice(1).includes(' ') &&
                      !trimmed.includes('\n');
                    const paletteOpen = slashManualOpen || autoSlash;
                    if (paletteOpen) {
                      const filterToken = autoSlash ? trimmed.slice(1).toLowerCase() : '';
                      const matched = slashCommands.filter(
                        c =>
                          !filterToken ||
                          c.command.toLowerCase().includes(filterToken) ||
                          c.title.toLowerCase().includes(filterToken) ||
                          c.badge.toLowerCase().includes(filterToken)
                      );
                      if (matched.length > 0) {
                        if (e.key === 'ArrowDown') {
                          e.preventDefault();
                          setSlashActiveIdx(prev => (prev + 1) % matched.length);
                          return;
                        }
                        if (e.key === 'ArrowUp') {
                          e.preventDefault();
                          setSlashActiveIdx(prev => (prev - 1 + matched.length) % matched.length);
                          return;
                        }
                        if (e.key === 'Tab' || (e.key === 'Enter' && !e.shiftKey && trimmed.length > 0 && !matched.some(m => trimmed === `/${m.command}`))) {
                          e.preventDefault();
                          const chosen = matched[Math.min(slashActiveIdx, matched.length - 1)];
                          setInputText(`/${chosen.command} `);
                          setSlashManualOpen(false);
                          setSlashActiveIdx(0);
                          return;
                        }
                      }
                      if (e.key === 'Escape') {
                        e.preventDefault();
                        setSlashManualOpen(false);
                        return;
                      }
                    }
                    if (e.key === 'Enter' && !e.shiftKey) {
                      e.preventDefault();
                      setSlashManualOpen(false);
                      handleSendMessage();
                    }
                  }}
                  placeholder="Chiedi a OmniLocal (o digita / per gli agenti)..."
                  rows={1}
                  className="w-full bg-transparent border-0 text-[15px] text-[#e3e3e3] placeholder-[#8e918f] focus:outline-none resize-none max-h-36 min-h-[28px] leading-6 select-text"
                />

                <div className="flex items-center justify-between gap-2 pt-2">
                  <div className="flex items-center gap-1.5 flex-wrap">
                    <button
                      type="button"
                      onClick={() => {
                        setSlashManualOpen(v => !v);
                        setSlashActiveIdx(0);
                      }}
                      className={`flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-medium transition-colors cursor-pointer ${
                        slashManualOpen || inputText.trimStart().startsWith('/')
                          ? 'bg-[#004a77]/65 text-[#c2e7ff]'
                          : 'text-[#c4c7c5] hover:bg-[#282a2c]'
                      }`}
                      title="Apri comandi rapidi `/` per invocare agenti specializzati"
                    >
                      <span className="font-mono font-bold">/</span>
                      <span className="hidden sm:inline">Agenti</span>
                    </button>

                    <button
                      type="button"
                      onClick={() => quickToggleSetting({ agent_mode: settings.agent_mode !== 'off' ? 'off' : 'on' })}
                      className={`px-2.5 py-1 rounded-full text-xs font-medium transition-colors cursor-pointer ${
                        settings.agent_mode !== 'off'
                          ? settings.agent_access_level === 'full'
                            ? 'bg-amber-500/15 text-amber-300'
                            : 'bg-emerald-500/15 text-emerald-300'
                          : 'text-[#8e918f] hover:bg-[#282a2c]'
                      }`}
                      title="Attiva/Disattiva accesso Agente Sistema"
                    >
                      {settings.agent_mode !== 'off'
                        ? settings.agent_access_level === 'full'
                          ? '⚡ Full'
                          : '⚡ Agent'
                        : 'Agent Off'}
                    </button>

                    <button
                      type="button"
                      onClick={() => quickToggleSetting({ web_search: settings.web_search === 'on' ? 'off' : 'on' })}
                      className={`px-2.5 py-1 rounded-full text-xs font-medium transition-colors cursor-pointer ${
                        settings.web_search === 'on'
                          ? 'bg-[#004a77]/55 text-[#c2e7ff]'
                          : 'text-[#8e918f] hover:bg-[#282a2c]'
                      }`}
                      title="Attiva/Disattiva ricerca web"
                    >
                      {settings.web_search === 'on' ? '🌐 Web' : 'Offline'}
                    </button>

                    <button
                      type="button"
                      onClick={handleToggleAutoVoice}
                      className={`flex items-center gap-1 px-2.5 py-1 rounded-full text-xs font-medium transition-colors cursor-pointer ${
                        autoVoiceReply
                          ? 'bg-purple-500/20 text-purple-300'
                          : 'text-[#8e918f] hover:bg-[#282a2c]'
                      }`}
                      title="Leggi automaticamente ad alta voce le risposte AI"
                    >
                      {autoVoiceReply ? <Volume2 className="h-3.5 w-3.5" /> : <VolumeX className="h-3.5 w-3.5" />}
                      <span>Voce</span>
                    </button>

                    <span className="hidden sm:inline text-[11px] font-mono text-[#8e918f] px-1.5">
                      {status?.context_size ? `${Math.round(status.context_size / 1024)}K` : `${Math.round((settings.context_window || 51200) / 1024)}K`}
                    </span>
                  </div>

                  <div className="flex items-center gap-1.5">
                    <button
                      type="button"
                      onClick={handleToggleDictation}
                      className={`flex h-9 w-9 items-center justify-center rounded-full shrink-0 transition-all cursor-pointer ${
                        isDictating
                          ? 'bg-red-500/20 text-red-300 border border-red-400/50 animate-pulse'
                          : 'bg-[#282a2c] hover:bg-[#333537] text-[#c4c7c5]'
                      }`}
                      title={isDictating ? 'Ferma dettatura' : 'Detta con microfono'}
                    >
                      <Mic className="h-4 w-4" />
                    </button>

                    <button
                      type="button"
                      onClick={() => {
                        unlockSharedAudioSync();
                        setVoiceLiveOpen(true);
                      }}
                      className="flex h-9 px-3 items-center justify-center gap-1.5 rounded-full bg-gradient-to-r from-[#4285f4]/25 via-[#9b72cb]/25 to-[#d96570]/25 hover:from-[#4285f4]/40 hover:to-[#d96570]/40 border border-blue-400/30 text-[#c2e7ff] text-xs font-medium shrink-0 transition-all cursor-pointer"
                      title="Apri Chat Vocale Live (stile Gemini Live)"
                    >
                      <AudioWaveform className="h-4 w-4" />
                      <span className="hidden sm:inline">Live</span>
                    </button>

                    {isStreaming ? (
                      <button
                        type="button"
                        onClick={handleStopStreaming}
                        className="flex h-9 w-9 items-center justify-center rounded-full bg-red-500 hover:bg-red-400 active:scale-95 text-white shrink-0 transition-all cursor-pointer"
                        title="Interrompi generazione"
                      >
                        <Square className="h-4 w-4" />
                      </button>
                    ) : (
                      <button
                        type="submit"
                        disabled={!inputText.trim()}
                        className="flex h-9 w-9 items-center justify-center rounded-full bg-[#e3e3e3] hover:bg-white disabled:bg-[#282a2c] disabled:text-[#5f6368] text-[#131314] shrink-0 transition-all cursor-pointer"
                        title="Invia messaggio"
                      >
                        <Send className="h-4 w-4" />
                      </button>
                    )}
                  </div>
                </div>
              </form>
              <div className="text-center text-[10px] text-[#8e918f] mt-2">
                OmniLocal può commettere errori: controlla i comandi critici e gli output di sistema.
              </div>
            </div>
          </div>
        )}

        {/* SEZIONE 2: MEDIA STUDIO (QWEN-IMAGE 2.1, FLUX, KREA) */}
        {activeTab === 'media' && (
          <div className="flex-1 p-4 sm:p-6 overflow-y-auto max-w-5xl mx-auto w-full space-y-6">
            {/* CARD 1: SELETTORE MODELLO DI IMMAGINE */}
            <div className="rounded-2xl border border-zinc-800 bg-zinc-900/80 p-5 space-y-4 shadow-lg backdrop-blur-sm">
              <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-zinc-800/80 pb-3">
                <div>
                  <h3 className="text-base font-semibold text-zinc-100 flex items-center gap-2">
                    <Wand2 className="h-5 w-5 text-purple-400" />
                    Studio Generazione Immagini & Arte Locale
                  </h3>
                  <p className="text-xs text-zinc-400 mt-0.5">
                    Genera foto, illustrazioni e concept art con accelerazione nativa su {serverGpuName} ({serverGpuVram}).
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <span className="px-2.5 py-1 rounded-full text-[11px] font-semibold bg-emerald-500/10 text-emerald-400 border border-emerald-500/30 flex items-center gap-1.5">
                    <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse"></span>
                    GPU Arbiter Attivo
                  </span>
                </div>
              </div>

              {/* SELEZIONE MODELLO */}
              <div className="space-y-2">
                <label className="text-xs font-semibold text-zinc-300 uppercase tracking-wider flex items-center justify-between">
                  <span>Scegli il Modello di Generazione:</span>
                  <span className="text-[11px] font-normal text-purple-400">{serverGpuName} ({serverGpuVram})</span>
                </label>

                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
                  {imageModels.map(m => {
                    const isSelected = selectedImageModel === m.id;
                    return (
                      <div
                        key={m.id}
                        onClick={() => {
                          setSelectedImageModel(m.id);
                          setMediaSteps(m.default_steps);
                          setMediaGuidance(m.default_guidance);
                        }}
                        className={`relative rounded-xl p-3.5 border cursor-pointer transition-all duration-200 flex flex-col justify-between ${
                          isSelected
                            ? 'bg-purple-950/30 border-purple-500 ring-1 ring-purple-500/50 shadow-md'
                            : 'bg-zinc-950/70 border-zinc-800/90 hover:border-zinc-700 hover:bg-zinc-900/60'
                        }`}
                      >
                        <div className="space-y-1.5">
                          <div className="flex items-center justify-between">
                            <span className="font-semibold text-sm text-zinc-100">{m.name}</span>
                            {isSelected && (
                              <span className="h-2 w-2 rounded-full bg-purple-400"></span>
                            )}
                          </div>
                          <div className="flex items-center gap-1.5 flex-wrap">
                            <span className="inline-block px-2 py-0.5 rounded text-[10px] font-medium bg-purple-500/15 text-purple-300 border border-purple-500/30">
                              {m.badge}
                            </span>
                            {m.is_cached ? (
                              <span className="inline-block px-2 py-0.5 rounded text-[10px] font-semibold bg-emerald-500/20 text-emerald-300 border border-emerald-500/40">
                                ⚡ Pronto Offline (0s attesa)
                              </span>
                            ) : (m.cached_gb && m.cached_gb > 0) ? (
                              <span className="inline-block px-2 py-0.5 rounded text-[10px] font-semibold bg-cyan-500/20 text-cyan-300 border border-cyan-500/40">
                                💾 {m.cached_gb} GB già su PC (mancano ~{((m.total_gb || 23.2) - m.cached_gb).toFixed(1)} GB)
                              </span>
                            ) : (
                              <span className="inline-block px-2 py-0.5 rounded text-[10px] font-medium bg-amber-500/15 text-amber-300 border border-amber-500/30">
                                🌐 Download Richiesto
                              </span>
                            )}
                          </div>
                          <p className="text-[11px] text-zinc-400 line-clamp-3 leading-relaxed">
                            {m.description}
                          </p>
                        </div>

                        <div className="mt-3 pt-2 border-t border-zinc-800/60 flex items-center justify-between text-[10px] text-zinc-500 font-medium">
                          <span>VRAM: ~{Math.round(m.vram_mb / 1024)} GB • {m.default_steps} Passi</span>
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation();
                              const newS = { ...settings, default_image_model: m.id };
                              setSettings(newS);
                              setSelectedImageModel(m.id);
                              saveGlobalSettings(newS);
                            }}
                            className={`px-2 py-0.5 rounded text-[10px] font-semibold transition-colors cursor-pointer ${
                              (settings.default_image_model || selectedImageModel) === m.id
                                ? 'bg-amber-500/20 text-amber-300 border border-amber-500/40'
                                : 'bg-zinc-800 hover:bg-zinc-700 text-zinc-400 hover:text-zinc-200 border border-zinc-700/60'
                            }`}
                            title="Imposta questo modello come predefinito per tutte le future sessioni"
                          >
                            {(settings.default_image_model || selectedImageModel) === m.id ? '⭐ Predefinito' : 'Imposta Predefinito'}
                          </button>
                        </div>
                      </div>
                    );
                  })}
                </div>

                <div className="pt-2">
                  <ModelDiscoverBar
                    kind="image"
                    getApi={getApi}
                    hwLabel={serverGpuName}
                    onImageModelSelected={(repoId, isTurbo) => {
                      fetchImageModels();
                      setSelectedImageModel(repoId);
                      setMediaSteps(isTurbo ? 4 : 24);
                      setMediaGuidance(isTurbo ? 0.0 : 5.5);
                    }}
                  />
                </div>
              </div>

              {/* CARD 2: PROMPT & ASPECT RATIO & IMAGE-TO-IMAGE */}
              <div className="space-y-4 pt-2">
                {/* SEZIONE FOTO DI PARTENZA (IMAGE EDITING / VARIAZIONE) */}
                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <label className="text-xs font-semibold text-zinc-300 flex items-center gap-1.5">
                      <ImageIcon className="h-4 w-4 text-purple-400" />
                      <span>Foto di Partenza (Image Editing / Variazione):</span>
                    </label>
                    <span className="text-[10px] text-zinc-500 font-medium">Opzionale (Qwen Multimodale)</span>
                  </div>

                  {!inputImage ? (
                    <div
                      onClick={() => fileInputRef.current?.click()}
                      className="border-2 border-dashed border-zinc-800 hover:border-purple-500/50 hover:bg-purple-950/10 rounded-xl p-3 flex flex-col sm:flex-row items-center justify-center gap-3 cursor-pointer transition-all text-center sm:text-left group"
                    >
                      <input
                        ref={fileInputRef}
                        type="file"
                        accept="image/*"
                        className="hidden"
                        onChange={handleImageUpload}
                      />
                      <div className="h-8 w-8 rounded-full bg-zinc-800 group-hover:bg-purple-600/20 text-zinc-400 group-hover:text-purple-300 flex items-center justify-center transition-colors shrink-0">
                        <Upload className="h-4 w-4" />
                      </div>
                      <div>
                        <div className="text-xs font-medium text-zinc-200 group-hover:text-purple-200">
                          Carica una foto dal dispositivo per modificarla con un prompt
                        </div>
                        <div className="text-[10px] text-zinc-500">
                          Oppure clicca "Modifica" su qualsiasi immagine nella galleria locale sotto
                        </div>
                      </div>
                    </div>
                  ) : (
                    <div className="p-3 rounded-xl bg-purple-950/25 border border-purple-500/40 space-y-3">
                      <div className="flex items-center justify-between gap-2">
                        <div className="flex items-center gap-3 min-w-0">
                          <img
                            src={inputImage}
                            alt="Reference"
                            className="h-14 w-14 object-cover rounded-lg border border-purple-500/40 shadow-sm shrink-0"
                          />
                          <div className="space-y-0.5 min-w-0">
                            <div className="flex items-center gap-1.5 flex-wrap">
                              <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-purple-500/20 text-purple-300 border border-purple-500/40">
                                Foto Base Attiva
                              </span>
                              <span className="text-xs font-medium text-zinc-200 truncate">
                                {inputImageName || 'Foto selezionata'}
                              </span>
                            </div>
                            <p className="text-[11px] text-zinc-400 leading-snug">
                              Il modello Qwen3-VL 8B analizzerà questa immagine per applicare le modifiche richieste nel prompt.
                            </p>
                          </div>
                        </div>

                        <button
                          type="button"
                          onClick={clearInputImage}
                          className="p-1.5 rounded-lg text-zinc-400 hover:text-red-400 hover:bg-zinc-800 transition-colors shrink-0"
                          title="Rimuovi foto di partenza"
                        >
                          <X className="h-4 w-4" />
                        </button>
                      </div>

                      {/* SLIDER INTENSITÀ TRASFORMAZIONE (DENOISE) */}
                      <div className="pt-2 border-t border-purple-500/20 space-y-1">
                        <div className="flex justify-between text-xs">
                          <span className="text-zinc-300 font-medium">Intensità Modifica (Denoise):</span>
                          <span className="font-semibold text-purple-300">
                            {Math.round(inputImageDenoise * 100)}% {inputImageDenoise >= 0.95 ? '(Sfondo & Scena nuova col soggetto)' : inputImageDenoise <= 0.5 ? '(Ritocchi minimi alla foto)' : '(Trasformazione parziale)'}
                          </span>
                        </div>
                        <input
                          type="range"
                          min="0.2"
                          max="1.0"
                          step="0.05"
                          value={inputImageDenoise}
                          onChange={e => setInputImageDenoise(parseFloat(e.target.value))}
                          className="w-full accent-purple-500 h-1.5 bg-zinc-800 rounded-lg cursor-pointer"
                        />
                        <p className="text-[10px] text-zinc-400">
                          {inputImageDenoise >= 0.9 ? '💡 Ideale per cambiare completamente ambiente (es. dal divano alla spiaggia) preservando il soggetto.' : '💡 Ideale per piccole modifiche preservando la stanza e la composizione originaria.'}
                        </p>
                      </div>
                    </div>
                  )}
                </div>

                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <label className="text-xs font-semibold text-zinc-300">Prompt Descrittivo:</label>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={handleEnhancePrompt}
                        disabled={!imagePrompt.trim() || isEnhancingPrompt}
                        className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-gradient-to-r from-purple-900/60 to-indigo-900/60 border border-purple-500/40 text-purple-200 hover:text-white hover:border-purple-400 text-[11px] font-semibold transition-all shadow-sm active:scale-95 disabled:opacity-40 disabled:cursor-not-allowed"
                        title="Espandi e arricchisci questo prompt con Qwen 3.8 LLM locale"
                      >
                        <Sparkles className={`h-3 w-3 text-purple-300 ${isEnhancingPrompt ? 'animate-spin' : ''}`} />
                        <span>{isEnhancingPrompt ? 'Miglioramento...' : '✨ Migliora con AI'}</span>
                      </button>
                      <span className="text-zinc-600">•</span>
                      <button
                        type="button"
                        onClick={() =>
                          setImagePrompt(
                            inputImage
                              ? 'Aggiungi occhiali da sole vintage e trasforma lo sfondo in una spiaggia al tramonto con luci dorate'
                              : 'Primo piano cinematografico di un gatto samurai con armatura cyberpunk luminescente sotto la pioggia di Neo-Tokyo, illuminazione volumetrica al neon, 8k raytracing'
                          )
                        }
                        className="text-[10px] text-purple-400 hover:text-purple-300 underline"
                      >
                        {inputImage ? 'Modifica Es. 1' : 'Esempio 1'}
                      </button>
                      <span className="text-zinc-600">•</span>
                      <button
                        type="button"
                        onClick={() =>
                          setImagePrompt(
                            inputImage
                              ? 'Trasforma lo stile in un dipinto a olio impressionista ad alto contrasto con pennellate visibili'
                              : 'Ritratto fotorealistico in stile National Geographic di una ragazza che legge un libro antico in una biblioteca gotica con raggi di sole polverosi, bokeh, 35mm f/1.4'
                          )
                        }
                        className="text-[10px] text-purple-400 hover:text-purple-300 underline"
                      >
                        {inputImage ? 'Modifica Es. 2' : 'Esempio 2'}
                      </button>
                    </div>
                  </div>
                  <textarea
                    value={imagePrompt}
                    onChange={e => setImagePrompt(e.target.value)}
                    placeholder={
                      inputImage
                        ? "Descrivi le modifiche da applicare alla foto... es: Cambia il colore del vestito in verde smeraldo, aggiungi illuminazione soffusa da candele..."
                        : "Descrivi nei dettagli cosa vuoi creare... es: Paesaggio montano al tramonto con lago cristallino che riflette le cime innevate, atmosfera mistica..."
                    }
                    rows={3}
                    className="w-full bg-zinc-950 border border-zinc-800 rounded-xl p-3 text-sm text-zinc-100 placeholder-zinc-500 focus:outline-none focus:border-purple-500 focus:ring-1 focus:ring-purple-500/40"
                  />
                </div>

                {/* ASPECT RATIO */}
                <div className="space-y-2">
                  <label className="text-xs font-semibold text-zinc-300">Formato & Proporzioni:</label>
                  <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
                    {[
                      { id: '1:1', label: '1:1 Quadrato', desc: '1024x1024 (Post / Avatar)' },
                      { id: '16:9', label: '16:9 Orizzontale', desc: '1280x720 (Desktop / Cinema)' },
                      { id: '9:16', label: '9:16 Verticale', desc: '720x1280 (Stories / Mobile)' },
                      { id: '4:3', label: '4:3 Classico', desc: '1152x864 (Fotografia)' },
                      { id: '3:4', label: '3:4 Ritratto', desc: '864x1152 (Poster)' }
                    ].map(ar => (
                      <button
                        key={ar.id}
                        type="button"
                        onClick={() => setAspectRatio(ar.id as any)}
                        className={`p-2.5 rounded-xl border text-left transition-all ${
                          aspectRatio === ar.id
                            ? 'bg-purple-950/40 border-purple-500 text-purple-200 ring-1 ring-purple-500/40'
                            : 'bg-zinc-950/70 border-zinc-800 text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200'
                        }`}
                      >
                        <div className="font-semibold text-xs text-zinc-200">{ar.label}</div>
                        <div className="text-[10px] text-zinc-500 mt-0.5">{ar.desc}</div>
                      </button>
                    ))}
                  </div>
                </div>

                {/* PARAMETRI AVANZATI COLLAPSIBLE */}
                <div>
                  <button
                    type="button"
                    onClick={() => setShowAdvancedMedia(!showAdvancedMedia)}
                    className="flex items-center gap-1.5 text-xs text-zinc-400 hover:text-zinc-200 font-medium py-1"
                  >
                    <SlidersHorizontal className="h-3.5 w-3.5 text-purple-400" />
                    <span>Parametri Avanzati (Passi, Guidance, Seed)</span>
                    <ChevronDown className={`h-3.5 w-3.5 transition-transform ${showAdvancedMedia ? 'rotate-180' : ''}`} />
                  </button>

                  {showAdvancedMedia && (
                    <div className="mt-2.5 p-3.5 rounded-xl bg-zinc-950/90 border border-zinc-800 grid grid-cols-1 sm:grid-cols-3 gap-4">
                      <div className="space-y-1">
                        <div className="flex justify-between text-xs text-zinc-300">
                          <span>Passi (Steps):</span>
                          <span className="font-semibold text-purple-400">{mediaSteps}</span>
                        </div>
                        <input
                          type="range"
                          min="4"
                          max="60"
                          step="1"
                          value={mediaSteps}
                          onChange={e => setMediaSteps(parseInt(e.target.value))}
                          className="w-full accent-purple-500 h-1.5 bg-zinc-800 rounded-lg cursor-pointer"
                        />
                      </div>

                      <div className="space-y-1">
                        <div className="flex justify-between text-xs text-zinc-300">
                          <span>Guidance Scale:</span>
                          <span className="font-semibold text-purple-400">{mediaGuidance.toFixed(1)}</span>
                        </div>
                        <input
                          type="range"
                          min="0"
                          max="10"
                          step="0.5"
                          value={mediaGuidance}
                          onChange={e => setMediaGuidance(parseFloat(e.target.value))}
                          className="w-full accent-purple-500 h-1.5 bg-zinc-800 rounded-lg cursor-pointer"
                        />
                      </div>

                      <div className="space-y-1">
                        <div className="flex justify-between text-xs text-zinc-300">
                          <span>Seed (Casuale se vuoto):</span>
                        </div>
                        <input
                          type="text"
                          placeholder="es: 42 o lascia vuoto"
                          value={mediaSeed}
                          onChange={e => setMediaSeed(e.target.value)}
                          className="w-full bg-zinc-900 border border-zinc-800 rounded-lg px-2.5 py-1 text-xs text-zinc-200 placeholder-zinc-600 focus:outline-none focus:border-purple-500"
                        />
                      </div>

                      <div className="sm:col-span-3 pt-2 border-t border-zinc-800/70 grid grid-cols-1 sm:grid-cols-3 gap-3 items-end">
                        <div className="sm:col-span-2 space-y-1">
                          <label className="text-xs text-zinc-300 block">LoRA Opzionale ({loras.length} trovate in loras/):</label>
                          <select
                            value={selectedLora}
                            onChange={e => setSelectedLora(e.target.value)}
                            className="w-full bg-zinc-900 border border-zinc-800 rounded-lg px-2.5 py-1.5 text-xs text-zinc-200 focus:outline-none focus:border-purple-500"
                          >
                            <option value="">Nessuna LoRA</option>
                            {loras.map(l => (
                              <option key={l.id} value={l.id}>
                                {l.name} ({l.size_mb} MB)
                              </option>
                            ))}
                          </select>
                        </div>
                        <div className="space-y-1">
                          <div className="flex justify-between text-xs text-zinc-300">
                            <span>Peso LoRA:</span>
                            <span className="font-semibold text-purple-400">{loraScale.toFixed(2)}</span>
                          </div>
                          <input
                            type="range"
                            min="0.1"
                            max="1.5"
                            step="0.05"
                            disabled={!selectedLora}
                            value={loraScale}
                            onChange={e => setLoraScale(parseFloat(e.target.value))}
                            className="w-full accent-purple-500 h-1.5 bg-zinc-800 rounded-lg cursor-pointer disabled:opacity-40"
                          />
                        </div>
                      </div>
                    </div>
                  )}
                </div>

                {/* NOTA SWAP VRAM SERVER GPU */}
                <div className="p-3 rounded-xl bg-zinc-950/90 border border-zinc-800/80 text-xs text-zinc-400 flex items-start gap-2.5">
                  <Cpu className="h-4 w-4 text-purple-400 shrink-0 mt-0.5" />
                  <div className="text-[11px] leading-relaxed">
                    <span className="font-semibold text-zinc-200">Scambio Intelligente di Memoria: </span>
                    Dato che i modelli LLM occupano gran parte della VRAM della GPU, durante la generazione di immagini il motore esegue lo swap dinamico della VRAM per caricare il modello di diffusione (Qwen-Image / FLUX) e restituire la chat al termine, preservando l'integrità del sistema.
                  </div>
                </div>

                {/* PULSANTE GENERA */}
                <div className="pt-2">
                  <button
                    onClick={handleGenerateImage}
                    disabled={!imagePrompt.trim() || ['swapping_vram', 'downloading', 'loading_model', 'generating'].includes(mediaJob.status)}
                    className={`w-full py-3 px-4 rounded-xl font-medium text-sm flex items-center justify-center gap-2 shadow-lg transition-all ${
                      !imagePrompt.trim() || ['swapping_vram', 'downloading', 'loading_model', 'generating'].includes(mediaJob.status)
                        ? 'bg-zinc-800 text-zinc-500 cursor-not-allowed border border-zinc-800'
                        : 'bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white active:scale-[0.99] border border-purple-400/30'
                    }`}
                  >
                    <Wand2 className="h-4 w-4" />
                    <span>
                      {['swapping_vram', 'downloading', 'loading_model', 'generating'].includes(mediaJob.status)
                        ? 'Generazione / Download in corso sulla GPU...'
                        : inputImage
                        ? `Modifica Foto con ${imageModels.find(m => m.id === selectedImageModel)?.name || 'Qwen-Image 2.1'}`
                        : `Genera Immagine con ${imageModels.find(m => m.id === selectedImageModel)?.name || 'Modello'}`}
                    </span>
                  </button>
                </div>
              </div>
            </div>

            {/* CARD 3: BANNER STATO LIVE & PROGRESS BAR CON ANNULLA */}
            {['swapping_vram', 'downloading', 'loading_model', 'generating'].includes(mediaJob.status) && (
              <div className="rounded-2xl border border-purple-500/40 bg-purple-950/30 p-5 space-y-3.5 shadow-md">
                <div className="flex items-center justify-between text-xs">
                  <div className="flex items-center gap-2">
                    <RefreshCw className="h-4 w-4 text-purple-400 animate-spin" />
                    <span className="font-semibold text-purple-200">
                      {mediaJob.message || 'Elaborazione in corso...'}
                    </span>
                    {mediaJob.status === 'swapping_vram' && (
                      <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-500/20 text-amber-300 border border-amber-500/40">
                        🔄 Switch Modello
                      </span>
                    )}
                    {mediaJob.status === 'downloading' && (
                      <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-cyan-500/20 text-cyan-300 border border-cyan-500/40">
                        📥 Download Pesi
                      </span>
                    )}
                    {mediaJob.status === 'loading_model' && (
                      <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-purple-500/20 text-purple-300 border border-purple-500/40">
                        ⚙️ Allocazione VRAM
                      </span>
                    )}
                    {mediaJob.status === 'generating' && (
                      <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-500/20 text-emerald-300 border border-emerald-500/40">
                        ✨ Campionamento
                      </span>
                    )}
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="font-bold text-purple-300 text-sm">{mediaJob.progress_pct}%</span>
                    <button
                      onClick={handleCancelMedia}
                      className="px-2.5 py-1 rounded-lg bg-red-950/60 hover:bg-red-900 border border-red-500/50 text-red-200 text-[11px] font-medium transition-colors"
                    >
                      Annulla
                    </button>
                  </div>
                </div>

                <div className="w-full bg-zinc-900 rounded-full h-2.5 overflow-hidden border border-purple-900/40">
                  <div
                    className="bg-gradient-to-r from-purple-500 to-indigo-500 h-2.5 rounded-full transition-all duration-300"
                    style={{ width: `${mediaJob.progress_pct}%` }}
                  />
                </div>

                {/* DETTAGLI DOWNLOAD SE ATTIVO */}
                {mediaJob.download_info && (
                  <div className="flex items-center justify-between text-[11px] text-cyan-300 bg-cyan-950/30 border border-cyan-800/40 px-3 py-1.5 rounded-lg">
                    <span>Avanzamento download: <strong>{mediaJob.download_info.downloaded_gb} GB</strong> di <strong>{mediaJob.download_info.total_gb} GB</strong></span>
                    <span>{mediaJob.download_info.pct}% scaricato</span>
                  </div>
                )}

                {/* DETTAGLI PASSI SE IN GENERAZIONE */}
                {mediaJob.step_info && (
                  <div className="flex items-center justify-between text-[11px] text-emerald-300 bg-emerald-950/30 border border-emerald-800/40 px-3 py-1.5 rounded-lg">
                    <span>Passo di denoising: <strong>{mediaJob.step_info.current_step}</strong> / <strong>{mediaJob.step_info.total_steps}</strong></span>
                    {mediaJob.step_info.eta_seconds !== null && mediaJob.step_info.eta_seconds !== undefined && (
                      <span>Tempo stimato: ~{mediaJob.step_info.eta_seconds.toFixed(1)}s</span>
                    )}
                  </div>
                )}

                {/* CONSOLE DEI LOG TECNICI IN TEMPO REALE */}
                {mediaJob.logs && mediaJob.logs.length > 0 && (
                  <div className="rounded-xl border border-zinc-800 bg-zinc-950/90 p-3 space-y-2 text-[11px] font-mono shadow-inner">
                    <div className="flex items-center justify-between text-zinc-400 border-b border-zinc-800/60 pb-1.5">
                      <span className="flex items-center gap-1.5 font-semibold text-zinc-200">
                        <Terminal className="h-3.5 w-3.5 text-purple-400" />
                        Log Motore & Eventi Switch GPU
                      </span>
                      <span className="text-[10px] text-zinc-500">{mediaJob.logs.length} eventi</span>
                    </div>
                    <div className="max-h-32 overflow-y-auto space-y-1 pr-1 custom-scrollbar">
                      {mediaJob.logs.map((logLine, idx) => (
                        <div key={idx} className="leading-tight text-zinc-400">
                          {logLine.includes('❌') ? (
                            <span className="text-red-400">{logLine}</span>
                          ) : logLine.includes('✅') || logLine.includes('🎉') ? (
                            <span className="text-emerald-400">{logLine}</span>
                          ) : logLine.includes('🔄') ? (
                            <span className="text-amber-300 font-semibold">{logLine}</span>
                          ) : logLine.includes('📥') ? (
                            <span className="text-cyan-300">{logLine}</span>
                          ) : (
                            <span>{logLine}</span>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {mediaJob.status === 'downloading' && (
                  <p className="text-[11px] text-zinc-400 leading-normal">
                    💡 <span className="text-zinc-300 font-medium">Suggerimento:</span> Se il download dei pesi richiede troppo tempo sulla tua connessione, puoi cliccare <span className="text-red-300 font-medium">Annulla</span> e scegliere un modello già segnato con <span className="text-emerald-300 font-medium">⚡ Pronto in locale</span> oppure un modello leggero come <span className="text-purple-300 font-medium">SDXL Turbo / Realistic Vision</span>.
                  </p>
                )}
              </div>
            )}

            {mediaJob.status === 'error' && (
              <div className="rounded-2xl border border-red-500/40 bg-red-950/30 p-4 text-xs text-red-200 space-y-3 shadow-lg select-text">
                <div className="flex items-center justify-between border-b border-red-500/20 pb-2">
                  <div className="flex items-center gap-2 font-semibold text-red-300">
                    <span className="text-sm">⚠️</span>
                    <span>Dettagli Errore Generazione</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={async () => {
                        const errText = mediaJob.error || mediaJob.message || 'Errore sconosciuto';
                        const ok = await copyTextUniversal(errText);
                        if (ok) {
                          setCopiedError(true);
                          setTimeout(() => setCopiedError(false), 2500);
                        }
                      }}
                      className="flex items-center gap-1 px-2.5 py-1 rounded-lg bg-red-900/60 hover:bg-red-800 text-red-100 text-[11px] font-medium border border-red-500/40 transition-colors active:scale-95 cursor-pointer"
                      title="Copia l'intero errore negli appunti per incollarlo in chat"
                    >
                      {copiedError ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
                      <span>{copiedError ? 'Copiato!' : 'Copia Errore'}</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => setMediaJob({ status: 'idle', progress_pct: 0, message: '' })}
                      className="px-2.5 py-1 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-zinc-300 text-[11px] font-medium transition-colors cursor-pointer"
                    >
                      Chiudi
                    </button>
                  </div>
                </div>
                <div className="max-h-52 overflow-y-auto p-3 rounded-xl bg-black/60 border border-red-500/20 font-mono text-[11px] text-red-300 whitespace-pre-wrap break-all select-all leading-relaxed">
                  {mediaJob.error || mediaJob.message || 'Errore durante la generazione dell\'immagine.'}
                </div>
                <p className="text-[10px] text-zinc-400">
                  💡 <em>Puoi cliccare su <strong>"Copia Errore"</strong> o selezionare direttamente il testo qui sopra per fare copia e incolla senza dover inviare screenshot.</em>
                </p>
              </div>
            )}

            {/* CARD 4: GALLERIA IMMAGINI GENERATE */}
            <div className="rounded-2xl border border-zinc-800 bg-zinc-900/70 p-5 space-y-4 shadow-md">
              <div className="flex items-center justify-between border-b border-zinc-800/80 pb-3">
                <div className="flex items-center gap-2">
                  <Layers className="h-5 w-5 text-purple-400" />
                  <h3 className="text-base font-semibold text-zinc-100">Galleria Locale</h3>
                  <span className="text-xs text-zinc-400 bg-zinc-800 px-2 py-0.5 rounded-full">
                    {gallery.length} creazioni
                  </span>
                </div>
                <button
                  onClick={fetchGallery}
                  disabled={loadingGallery}
                  className="p-1.5 rounded-lg text-zinc-400 hover:text-zinc-200 hover:bg-zinc-800 transition-colors"
                  title="Aggiorna galleria"
                >
                  <RefreshCw className={`h-4 w-4 ${loadingGallery ? 'animate-spin' : ''}`} />
                </button>
              </div>

              {gallery.length === 0 ? (
                <div className="py-12 text-center space-y-2">
                  <div className="flex justify-center">
                    <ImageIcon className="h-10 w-10 text-zinc-600" />
                  </div>
                  <p className="text-xs text-zinc-400">Nessuna immagine generata ancora.</p>
                  <p className="text-[11px] text-zinc-500">
                    Scrivi un prompt sopra e sperimenta con Qwen-Image 2.1 o FLUX per iniziare la tua collezione.
                  </p>
                </div>
              ) : (
                <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-4">
                  {gallery.map(item => (
                    <div
                      key={item.id}
                      onClick={() => setSelectedGalleryItem(item)}
                      className="group relative rounded-xl overflow-hidden border border-zinc-800 bg-zinc-950 hover:border-purple-500/50 cursor-pointer transition-all duration-200 shadow-md flex flex-col"
                    >
                      {/* IMMAGINE */}
                      <div className="aspect-square w-full bg-zinc-900 overflow-hidden relative">
                        <img
                          src={getApi(item.url)}
                          alt={item.prompt}
                          loading="lazy"
                          className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
                        />
                        <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-transparent to-transparent opacity-0 group-hover:opacity-100 transition-opacity flex items-end justify-between p-3">
                          <button
                            onClick={e => {
                              e.stopPropagation();
                              useImageAsReference(item);
                            }}
                            className="text-[10px] text-zinc-100 bg-purple-600/90 hover:bg-purple-500 px-2.5 py-1 rounded-lg backdrop-blur-xs flex items-center gap-1 transition-colors shadow-md"
                            title="Usa come foto di partenza per modificarla"
                          >
                            <Wand2 className="h-3 w-3" /> Modifica
                          </button>
                          <a
                            href={getApi(item.url)}
                            download={item.filename}
                            onClick={e => e.stopPropagation()}
                            className="p-1.5 rounded-lg bg-zinc-800/90 text-zinc-100 hover:bg-purple-600 transition-colors"
                            title="Scarica HD"
                          >
                            <Download className="h-3.5 w-3.5" />
                          </a>
                        </div>
                      </div>

                      {/* METADATI CARD */}
                      <div className="p-3 space-y-1.5 flex-1 flex flex-col justify-between">
                        <div className="space-y-1">
                          <div className="flex items-center justify-between">
                            <span className="px-1.5 py-0.5 rounded text-[9px] font-semibold bg-purple-500/15 text-purple-300 border border-purple-500/30">
                              {item.model_name || 'Diffuser'}
                            </span>
                            <span className="text-[10px] text-zinc-500">
                              {item.width}x{item.height}
                            </span>
                          </div>
                          <p className="text-xs text-zinc-300 line-clamp-2 leading-relaxed" title={item.prompt}>
                            {item.prompt}
                          </p>
                        </div>

                        <div className="flex items-center justify-between pt-2 border-t border-zinc-800/60 text-[10px] text-zinc-500">
                          <span>{new Date(item.created_at).toLocaleDateString()}</span>
                          <button
                            onClick={e => handleDeleteGalleryItem(item.id, e)}
                            className="text-zinc-500 hover:text-red-400 p-1 rounded hover:bg-zinc-800 transition-colors"
                            title="Elimina immagine"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* LIGHTBOX MODALE A SCHERMO INTERO */}
            {selectedGalleryItem && (
              <div
                className="fixed inset-0 z-50 bg-black/90 backdrop-blur-md flex items-center justify-center p-4 sm:p-6"
                onClick={() => setSelectedGalleryItem(null)}
              >
                <div
                  className="relative max-w-4xl w-full bg-zinc-950 border border-zinc-800 rounded-2xl overflow-hidden shadow-2xl flex flex-col max-h-[90dvh]"
                  onClick={e => e.stopPropagation()}
                >
                  {/* HEADER MODALE */}
                  <div className="p-4 border-b border-zinc-800 flex items-center justify-between">
                    <div className="flex items-center gap-2">
                      <span className="px-2 py-0.5 rounded text-xs font-semibold bg-purple-500/15 text-purple-300 border border-purple-500/30">
                        {selectedGalleryItem.model_name}
                      </span>
                      <span className="text-xs text-zinc-400">
                        {selectedGalleryItem.width} × {selectedGalleryItem.height} px
                      </span>
                    </div>
                    <button
                      onClick={() => setSelectedGalleryItem(null)}
                      className="p-1 rounded-lg text-zinc-400 hover:text-zinc-100 hover:bg-zinc-800"
                    >
                      <X className="h-5 w-5" />
                    </button>
                  </div>

                  {/* IMMAGINE DISPLAY */}
                  <div className="flex-1 overflow-auto flex items-center justify-center p-4 bg-black/50">
                    <img
                      src={getApi(selectedGalleryItem.url)}
                      alt={selectedGalleryItem.prompt}
                      className="max-h-[60dvh] max-w-full rounded-lg object-contain shadow-2xl"
                    />
                  </div>

                  {/* FOOTER DETTAGLI & AZIONI */}
                  <div className="p-4 border-t border-zinc-800 bg-zinc-900/80 space-y-3">
                    <div className="space-y-1">
                      <span className="text-[11px] font-semibold uppercase text-zinc-500">Prompt:</span>
                      <p className="text-xs text-zinc-200 leading-relaxed max-h-20 overflow-y-auto">
                        {selectedGalleryItem.prompt}
                      </p>
                    </div>

                    <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-zinc-800/60 text-xs">
                      <div className="flex items-center gap-3 text-[11px] text-zinc-400">
                        <span>Passi: <strong className="text-zinc-200">{selectedGalleryItem.steps}</strong></span>
                        <span>CFG: <strong className="text-zinc-200">{selectedGalleryItem.guidance}</strong></span>
                        {selectedGalleryItem.seed && (
                          <span>Seed: <strong className="text-zinc-200">{selectedGalleryItem.seed}</strong></span>
                        )}
                      </div>

                      <div className="flex items-center gap-2">
                        <button
                          onClick={() => useImageAsReference(selectedGalleryItem)}
                          className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs text-white font-medium flex items-center gap-1.5 transition-colors shadow-md"
                          title="Usa questa foto come base per modificarla"
                        >
                          <Wand2 className="h-3.5 w-3.5" />
                          Modifica Foto
                        </button>
                        <button
                          onClick={() => copyToClipboard(selectedGalleryItem.prompt, 'modal-prompt')}
                          className="px-3 py-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-xs text-zinc-200 flex items-center gap-1.5 transition-colors"
                        >
                          {copiedId === 'modal-prompt' ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
                          Copia Prompt
                        </button>
                        <a
                          href={getApi(selectedGalleryItem.url)}
                          download={selectedGalleryItem.filename}
                          className="px-3 py-1.5 rounded-lg bg-purple-600 hover:bg-purple-500 text-xs text-white font-medium flex items-center gap-1.5 transition-colors shadow-md"
                        >
                          <Download className="h-3.5 w-3.5" />
                          Scarica HD
                        </a>
                      </div>
                    </div>
                  </div>
                </div>
              </div>
            )}
          </div>
        )}

        {/* SEZIONE 3: PROGETTI & AGENTE - MULTI-DISPOSITIVO & WORKSPACE HUB */}
        {activeTab === 'projects' && (
          <div className="flex-1 p-4 sm:p-6 pb-28 safe-bottom-padding overflow-y-auto max-w-6xl mx-auto w-full space-y-6">
            {/* 1. BANNER TELEMETRIA RETE & MULTI-DISPOSITIVO */}
            <div className="rounded-2xl border border-zinc-800 bg-linear-to-r from-purple-950/40 via-zinc-900/80 to-blue-950/30 p-5 shadow-lg backdrop-blur-sm space-y-4">
              <div className="flex flex-col md:flex-row md:items-center justify-between gap-4 border-b border-zinc-800/80 pb-4">
                <div className="flex items-center gap-3">
                  <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-purple-600/20 text-purple-400 border border-purple-500/30 shrink-0">
                    <FolderGit2 className="h-6 w-6" />
                  </div>
                  <div>
                    <h2 className="text-lg font-bold text-zinc-100 flex items-center gap-2">
                      Workspace Progetti Multi-Dispositivo
                      <span className="hidden sm:inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-medium bg-emerald-500/10 text-emerald-400 border border-emerald-500/30">
                        <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse"></span>
                        LAN & Tailscale Attivi
                      </span>
                    </h2>
                    <p className="text-xs text-zinc-400 mt-0.5">
                      Accedi a tutti i tuoi progetti da qualsiasi dispositivo (telefoni, tablet, laptop e workstation) ed esegui modifiche con l'Agente AI.
                    </p>
                  </div>
                </div>

                {/* Pulsanti Azione Header */}
                <div className="flex items-center gap-2 self-start md:self-auto">
                  <button
                    type="button"
                    onClick={() => fetchProjects(true)}
                    disabled={projectsLoading}
                    className="flex items-center gap-1.5 px-3 py-2 rounded-xl bg-zinc-800 hover:bg-zinc-700 text-zinc-200 text-xs font-semibold border border-zinc-700/60 shadow-sm transition-all cursor-pointer disabled:opacity-50"
                    title="Esegui una nuova scansione delle cartelle progetti sul disco"
                  >
                    <RefreshCw className={`h-3.5 w-3.5 ${projectsLoading ? 'animate-spin text-purple-400' : ''}`} />
                    <span>{projectsLoading ? 'Scansione...' : 'Riscansiona'}</span>
                  </button>

                  <button
                    type="button"
                    onClick={() => setConnectModalOpen(true)}
                    className="flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-purple-600 hover:bg-purple-500 text-white text-xs font-semibold shadow-md shadow-purple-900/30 transition-all cursor-pointer"
                  >
                    <Plus className="h-4 w-4" />
                    <span>Collega Progetto</span>
                  </button>
                </div>
              </div>

              {/* Coordinate di Accesso Multi-Dispositivo (LAN & Tailscale) */}
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
                <div className="p-3 rounded-xl bg-zinc-950/60 border border-zinc-800/80 flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <Monitor className="h-4 w-4 text-purple-400 shrink-0" />
                    <div>
                      <div className="text-[10px] uppercase font-semibold text-zinc-500">Host Server</div>
                      <div className="font-mono text-zinc-200 text-xs font-medium">{networkInfo?.host_name || 'Workstation Host'}</div>
                    </div>
                  </div>
                  <span className="text-[10px] bg-purple-500/10 text-purple-300 px-2 py-0.5 rounded border border-purple-500/20 font-mono">
                    {serverGpuName}
                  </span>
                </div>

                <div className="p-3 rounded-xl bg-zinc-950/60 border border-zinc-800/80 flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <Wifi className="h-4 w-4 text-emerald-400 shrink-0" />
                    <div>
                      <div className="text-[10px] uppercase font-semibold text-zinc-500">Rete Locale (LAN)</div>
                      <div className="font-mono text-zinc-200 text-xs font-medium">{networkInfo?.lan_url || (status?.lan_ip ? `http://${status.lan_ip}:8000` : 'http://127.0.0.1:8000')}</div>
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => copyToClipboard(networkInfo?.lan_url || (status?.lan_ip ? `http://${status.lan_ip}:8000` : 'http://127.0.0.1:8000'), 'lan-url')}
                    className="text-zinc-500 hover:text-zinc-200 p-1"
                    title="Copia URL LAN"
                  >
                    {copiedId === 'lan-url' ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
                  </button>
                </div>

                <div className="p-3 rounded-xl bg-zinc-950/60 border border-zinc-800/80 flex items-center justify-between">
                  <div className="flex items-center gap-2.5">
                    <Radio className="h-4 w-4 text-blue-400 shrink-0" />
                    <div>
                      <div className="text-[10px] uppercase font-semibold text-zinc-500">Tailscale (Da ovunque)</div>
                      <div className="font-mono text-zinc-200 text-xs font-medium">{networkInfo?.tailscale_url || (status?.tailscale_ip ? `http://${status.tailscale_ip}:8000` : 'Non rilevato')}</div>
                    </div>
                  </div>
                  { (networkInfo?.tailscale_url || status?.tailscale_ip) && (
                  <button
                    type="button"
                    onClick={() => copyToClipboard(networkInfo?.tailscale_url || `http://${status?.tailscale_ip}:8000`, 'ts-url')}
                    className="text-zinc-500 hover:text-zinc-200 p-1"
                    title="Copia URL Tailscale"
                  >
                    {copiedId === 'ts-url' ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
                  </button>
                  )}
                </div>
              </div>
            </div>

            {/* 2. BARRA DI RICERCA & FILTRI */}
            <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3">
              {/* Ricerca per nome, stack o percorso */}
              <div className="relative flex-1">
                <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 h-4 w-4 text-zinc-500" />
                <input
                  type="text"
                  value={projectSearch}
                  onChange={e => setProjectSearch(e.target.value)}
                  placeholder="Cerca progetti per nome, stack (es. React, Python, FastAPI)..."
                  className="w-full bg-zinc-900 border border-zinc-800 rounded-xl pl-10 pr-4 py-2.5 text-xs text-zinc-200 placeholder-zinc-500 focus:outline-none focus:border-purple-500 transition-colors"
                />
                {projectSearch && (
                  <button
                    type="button"
                    onClick={() => setProjectSearch('')}
                    className="absolute right-3 top-1/2 -translate-y-1/2 text-zinc-500 hover:text-zinc-300"
                  >
                    <X className="h-3.5 w-3.5" />
                  </button>
                )}
              </div>

              {/* Filtri Tipo */}
              <div className="flex items-center gap-1.5 overflow-x-auto pb-1 sm:pb-0 shrink-0">
                <button
                  type="button"
                  onClick={() => setProjectFilter('all')}
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors cursor-pointer ${
                    projectFilter === 'all'
                      ? 'bg-purple-600 text-white shadow-xs'
                      : 'bg-zinc-900 text-zinc-400 hover:text-zinc-200 border border-zinc-800'
                  }`}
                >
                  Tutti ({projects.length})
                </button>
                <button
                  type="button"
                  onClick={() => setProjectFilter('fav')}
                  className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors cursor-pointer ${
                    projectFilter === 'fav'
                      ? 'bg-amber-600 text-white shadow-xs'
                      : 'bg-zinc-900 text-zinc-400 hover:text-zinc-200 border border-zinc-800'
                  }`}
                >
                  <Star className="h-3 w-3 fill-current text-amber-400" />
                  Preferiti ({projects.filter(p => p.is_favorite).length})
                </button>
                <button
                  type="button"
                  onClick={() => setProjectFilter('git')}
                  className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-colors cursor-pointer ${
                    projectFilter === 'git'
                      ? 'bg-blue-600 text-white shadow-xs'
                      : 'bg-zinc-900 text-zinc-400 hover:text-zinc-200 border border-zinc-800'
                  }`}
                >
                  <GitBranch className="h-3 w-3" />
                  Git Repos ({projects.filter(p => p.git_url || p.git_branch).length})
                </button>
                <button
                  type="button"
                  onClick={() => setProjectFilter('local')}
                  className={`px-3 py-1.5 rounded-lg text-xs font-medium transition-colors cursor-pointer ${
                    projectFilter === 'local'
                      ? 'bg-zinc-700 text-white shadow-xs'
                      : 'bg-zinc-900 text-zinc-400 hover:text-zinc-200 border border-zinc-800'
                  }`}
                >
                  Locali ({projects.filter(p => p.type === 'local').length})
                </button>
              </div>
            </div>

            {/* 3. GRIGLIA SCHEDE PROGETTO */}
            {projectsLoading && projects.length === 0 ? (
              <div className="flex flex-col items-center justify-center p-16 rounded-2xl border border-zinc-800 bg-zinc-900/40 text-center space-y-3">
                <RefreshCw className="h-8 w-8 text-purple-400 animate-spin" />
                <p className="text-sm font-medium text-zinc-300">Scansione e indicizzazione progetti in corso...</p>
                <p className="text-xs text-zinc-500">Rilevamento stack tecnologico, branch Git e file di configurazione.</p>
              </div>
            ) : projects.length === 0 ? (
              <div className="flex flex-col items-center justify-center p-16 rounded-2xl border border-dashed border-zinc-800 bg-zinc-900/30 text-center space-y-3">
                <FolderGit2 className="h-10 w-10 text-zinc-600" />
                <h4 className="text-sm font-semibold text-zinc-300">Nessun progetto trovato</h4>
                <p className="text-xs text-zinc-500 max-w-md">
                  Non sono stati rilevati progetti nelle cartelle predefinite. Clicca su "Collega Progetto" per aggiungere una directory locale, una share di rete o un repository Git.
                </p>
                <button
                  type="button"
                  onClick={() => setConnectModalOpen(true)}
                  className="px-4 py-2 rounded-xl bg-purple-600 hover:bg-purple-500 text-white text-xs font-semibold shadow-md transition-colors"
                >
                  Collega il tuo primo progetto
                </button>
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                {projects
                  .filter(p => {
                    if (projectFilter === 'fav' && !p.is_favorite) return false;
                    if (projectFilter === 'git' && !p.git_url && !p.git_branch) return false;
                    if (projectFilter === 'local' && p.type === 'git') return false;
                    if (projectSearch.trim()) {
                      const q = projectSearch.toLowerCase();
                      const matchName = p.name.toLowerCase().includes(q);
                      const matchPath = p.path.toLowerCase().includes(q);
                      const matchStack = p.tech_stack?.some(t => t.toLowerCase().includes(q));
                      const matchDesc = p.description?.toLowerCase().includes(q);
                      return matchName || matchPath || matchStack || matchDesc;
                    }
                    return true;
                  })
                  .map(project => {
                    const hasGit = !!project.git_branch || !!project.git_info;
                    return (
                      <div
                        key={project.id}
                        className="group relative rounded-2xl border border-zinc-800/90 bg-zinc-900/80 hover:bg-zinc-900 hover:border-purple-500/40 p-4 transition-all duration-200 shadow-md hover:shadow-purple-950/20 flex flex-col justify-between space-y-3"
                      >
                        {/* Header Carta: Nome, Stella Preferito & Badge Origine */}
                        <div className="space-y-2">
                          <div className="flex items-start justify-between gap-2">
                            <div className="flex items-center gap-2 overflow-hidden">
                              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-purple-600/15 text-purple-400 border border-purple-500/20 shrink-0">
                                {project.type === 'git' ? (
                                  <GitBranch className="h-4 w-4" />
                                ) : (
                                  <Folder className="h-4 w-4" />
                                )}
                              </div>
                              <div className="overflow-hidden">
                                <h4 className="text-sm font-semibold text-zinc-100 truncate group-hover:text-purple-300 transition-colors" title={project.name}>
                                  {project.name}
                                </h4>
                                <div className="flex items-center gap-1.5 text-[10px] text-zinc-500 font-mono truncate">
                                  <span>{project.device_origin}</span>
                                </div>
                              </div>
                            </div>

                            {/* Tasti Preferito & Rimuovi */}
                            <div className="flex items-center gap-1 shrink-0">
                              <button
                                type="button"
                                onClick={e => handleToggleFavorite(project.id, e)}
                                className={`p-1.5 rounded-lg transition-colors ${
                                  project.is_favorite
                                    ? 'text-amber-400 bg-amber-400/10'
                                    : 'text-zinc-600 hover:text-amber-300 hover:bg-zinc-800'
                                }`}
                                title={project.is_favorite ? 'Rimuovi dai preferiti' : 'Aggiungi ai preferiti'}
                              >
                                <Star className={`h-4 w-4 ${project.is_favorite ? 'fill-current' : ''}`} />
                              </button>
                              <button
                                type="button"
                                onClick={e => handleDeleteProject(project.id, e)}
                                className="p-1.5 rounded-lg text-zinc-600 hover:text-red-400 hover:bg-zinc-800 transition-colors"
                                title="Rimuovi dal workspace"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </button>
                            </div>
                          </div>

                          {/* Descrizione / README */}
                          <p className="text-[11px] text-zinc-400 line-clamp-2 leading-relaxed">
                            {project.description || 'Nessuna descrizione disponibile.'}
                          </p>
                        </div>

                        {/* Badge Tecnologici & Git Branch */}
                        <div className="space-y-2.5 pt-1">
                          {/* Tech Stack */}
                          <div className="flex flex-wrap gap-1">
                            {project.tech_stack?.slice(0, 4).map(tech => (
                              <span
                                key={tech}
                                className="px-2 py-0.5 rounded-md text-[10px] font-medium bg-zinc-800 text-zinc-300 border border-zinc-700/50"
                              >
                                {tech}
                              </span>
                            ))}
                            {project.tech_stack?.length > 4 && (
                              <span className="px-1.5 py-0.5 rounded-md text-[10px] text-zinc-500 bg-zinc-800/60">
                                +{project.tech_stack.length - 4}
                              </span>
                            )}
                          </div>

                          {/* Git Status Badge se disponibile */}
                          {hasGit && (
                            <div className="flex items-center justify-between text-[10px] font-mono p-1.5 rounded-lg bg-zinc-950/70 border border-zinc-800/80">
                              <span className="flex items-center gap-1 text-blue-300 truncate">
                                <GitBranch className="h-3 w-3 shrink-0" />
                                <span className="truncate">{project.git_branch || project.git_info?.branch || 'main'}</span>
                              </span>
                              {project.git_info?.is_clean ? (
                                <span className="text-emerald-400 text-[9px] font-sans px-1.5 rounded bg-emerald-500/10">Pulito</span>
                              ) : project.git_info?.modified_count ? (
                                <span className="text-amber-400 text-[9px] font-sans px-1.5 rounded bg-amber-500/10">
                                  {project.git_info.modified_count} mod
                                </span>
                              ) : null}
                            </div>
                          )}

                          {/* Percorso Disco */}
                          <div className="flex items-center justify-between gap-1 text-[10px] text-zinc-500 font-mono pt-1 border-t border-zinc-800/60">
                            <span className="truncate" title={project.path}>{project.path}</span>
                            <button
                              type="button"
                              onClick={e => {
                                e.stopPropagation();
                                copyToClipboard(project.path, `path-${project.id}`);
                              }}
                              className="text-zinc-500 hover:text-zinc-200 shrink-0 p-1"
                              title="Copia percorso"
                            >
                              {copiedId === `path-${project.id}` ? (
                                <Check className="h-3 w-3 text-emerald-400" />
                              ) : (
                                <Copy className="h-3 w-3" />
                              )}
                            </button>
                          </div>

                          {/* Azioni Card */}
                          <div className="grid grid-cols-2 gap-2 pt-1">
                            <button
                              type="button"
                              onClick={() => handleOpenProjectExplorer(project)}
                              className="flex items-center justify-center gap-1.5 py-2 px-2.5 rounded-xl bg-zinc-800 hover:bg-zinc-700 text-zinc-200 text-xs font-semibold transition-colors cursor-pointer"
                              title="Esplora cartelle e file di codice sorgente"
                            >
                              <FileCode className="h-3.5 w-3.5 text-blue-400" />
                              <span>Esplora Codice</span>
                            </button>

                            <button
                              type="button"
                              onClick={() => handleStartProjectChat(project)}
                              className="flex items-center justify-center gap-1.5 py-2 px-2.5 rounded-xl bg-purple-600/90 hover:bg-purple-600 text-white text-xs font-semibold shadow-xs transition-colors cursor-pointer"
                              title="Apri una sessione chat con l'Agente AI su questo progetto"
                            >
                              <Sparkles className="h-3.5 w-3.5" />
                              <span>Chiedi ad AI</span>
                            </button>
                          </div>
                        </div>
                      </div>
                    );
                  })}
              </div>
            )}

            {/* 4. MODALE EXPLORER FILE & CODICE SORGENTE */}
            {selectedProject && (
              <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-sm p-2 sm:p-4 animate-in fade-in duration-200">
                <div className="flex flex-col h-[90dvh] w-full max-w-5xl rounded-2xl border border-zinc-800 bg-zinc-950 shadow-2xl overflow-hidden">
                  {/* Header Explorer */}
                  <div className="flex items-center justify-between px-4 py-3 border-b border-zinc-800 bg-zinc-900/90 shrink-0">
                    <div className="flex items-center gap-2.5 overflow-hidden">
                      <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-purple-600/20 text-purple-400 border border-purple-500/30 shrink-0">
                        <FolderGit2 className="h-4 w-4" />
                      </div>
                      <div className="overflow-hidden">
                        <div className="flex items-center gap-2">
                          <h3 className="text-sm font-bold text-zinc-100 truncate">{selectedProject.name}</h3>
                          <span className="text-[10px] text-zinc-400 bg-zinc-800 px-2 py-0.5 rounded font-mono">
                            {selectedProject.device_origin}
                          </span>
                        </div>
                        <div className="text-[10px] text-zinc-500 font-mono truncate">{selectedProject.path}</div>
                      </div>
                    </div>

                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        onClick={() => handleStartProjectChat(selectedProject)}
                        className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-purple-600 hover:bg-purple-500 text-white text-xs font-semibold shadow-md transition-colors"
                      >
                        <Sparkles className="h-3.5 w-3.5" />
                        <span>Apri Chat con Agente AI</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => { setSelectedProject(null); setSelectedFile(null); }}
                        className="p-1.5 rounded-lg text-zinc-400 hover:text-zinc-100 hover:bg-zinc-800"
                      >
                        <X className="h-5 w-5" />
                      </button>
                    </div>
                  </div>

                  {/* Body: Split View Albero File (Sinistra) + Visualizzatore Codice (Destra) */}
                  <div className="flex-1 flex flex-col md:flex-row overflow-hidden">
                    {/* Pannello Sinistro: Albero Cartelle & File */}
                    <div className="w-full md:w-72 border-r border-zinc-800 bg-zinc-950/70 p-3 overflow-y-auto shrink-0 flex flex-col">
                      <div className="flex items-center justify-between pb-2 mb-2 border-b border-zinc-800/80 text-[11px] font-semibold text-zinc-400 uppercase tracking-wider">
                        <span>File Progetto</span>
                        <span className="text-[10px] text-zinc-600 font-mono">{fileTree.length} elementi</span>
                      </div>

                      {loadingTree ? (
                        <div className="flex flex-col items-center justify-center py-10 space-y-2">
                          <RefreshCw className="h-5 w-5 text-purple-400 animate-spin" />
                          <span className="text-xs text-zinc-500">Lettura albero directory...</span>
                        </div>
                      ) : fileTree.length === 0 ? (
                        <div className="text-center py-8 text-xs text-zinc-500">
                          Nessun file accessibile in questa directory.
                        </div>
                      ) : (
                        <div className="space-y-0.5 text-xs">
                          {(() => {
                            const renderTreeNodes = (nodes: FileTreeItem[], level = 0): React.ReactNode => {
                              return nodes.map(node => {
                                if (node.type === 'directory') {
                                  const isExp = !!expandedFolders[node.path];
                                  return (
                                    <div key={node.path} style={{ paddingLeft: `${level * 10}px` }}>
                                      <button
                                        type="button"
                                        onClick={() => toggleFolder(node.path)}
                                        className="w-full flex items-center gap-1.5 py-1 px-1.5 rounded text-xs text-zinc-300 hover:bg-zinc-800/60 hover:text-white transition-colors text-left"
                                      >
                                        {isExp ? (
                                          <ChevronDown className="h-3 w-3 text-zinc-400 shrink-0" />
                                        ) : (
                                          <ChevronRight className="h-3 w-3 text-zinc-500 shrink-0" />
                                        )}
                                        <Folder className="h-3.5 w-3.5 text-purple-400 shrink-0" />
                                        <span className="truncate font-medium">{node.name}</span>
                                      </button>
                                      {isExp && node.children && node.children.length > 0 && (
                                        <div className="border-l border-zinc-800/80 ml-2 pl-1">
                                          {renderTreeNodes(node.children, level + 1)}
                                        </div>
                                      )}
                                    </div>
                                  );
                                } else {
                                  const isSel = selectedFile?.path === node.path;
                                  return (
                                    <button
                                      key={node.path}
                                      type="button"
                                      onClick={() => handleSelectFile(node.path)}
                                      style={{ paddingLeft: `${level * 10 + 14}px` }}
                                      className={`w-full flex items-center justify-between py-1 px-1.5 rounded text-xs transition-colors text-left ${
                                        isSel
                                          ? 'bg-purple-600/20 text-purple-200 font-medium border border-purple-500/30'
                                          : 'text-zinc-400 hover:bg-zinc-800/50 hover:text-zinc-200'
                                      }`}
                                    >
                                      <div className="flex items-center gap-1.5 truncate">
                                        <FileCode className="h-3 w-3 text-blue-400 shrink-0" />
                                        <span className="truncate">{node.name}</span>
                                      </div>
                                      {node.size !== undefined && (
                                        <span className="text-[10px] text-zinc-500 font-mono shrink-0 ml-1">
                                          {node.size > 1024 ? `${(node.size / 1024).toFixed(0)}k` : `${node.size}b`}
                                        </span>
                                      )}
                                    </button>
                                  );
                                }
                              });
                            };
                            return renderTreeNodes(fileTree);
                          })()}
                        </div>
                      )}
                    </div>

                    {/* Pannello Destro: Visualizzatore Codice / File */}
                    <div className="flex-1 flex flex-col bg-zinc-950 overflow-hidden">
                      {loadingFile ? (
                        <div className="flex-1 flex flex-col items-center justify-center space-y-2">
                          <RefreshCw className="h-6 w-6 text-purple-400 animate-spin" />
                          <span className="text-xs text-zinc-500">Caricamento contenuto file...</span>
                        </div>
                      ) : selectedFile ? (
                        <div className="flex-1 flex flex-col overflow-hidden">
                          {/* File Header */}
                          <div className="flex items-center justify-between px-4 py-2 border-b border-zinc-800/80 bg-zinc-900/50 text-xs">
                            <div className="flex items-center gap-2 overflow-hidden">
                              <FileCode className="h-4 w-4 text-blue-400 shrink-0" />
                              <span className="font-mono text-zinc-200 font-medium truncate">{selectedFile.path}</span>
                              <span className="text-[10px] text-zinc-500 font-mono shrink-0">
                                ({Math.round((selectedFile.size || 0) / 1024)} KB)
                              </span>
                            </div>

                            <div className="flex items-center gap-2">
                              <button
                                type="button"
                                onClick={() => handleDiscussFileWithAI(selectedProject, selectedFile)}
                                className="flex items-center gap-1 px-2.5 py-1 rounded-lg bg-purple-600/20 hover:bg-purple-600/30 text-purple-300 border border-purple-500/30 text-[11px] font-semibold transition-colors"
                              >
                                <Sparkles className="h-3 w-3" />
                                <span>Chiedi ad AI su questo file</span>
                              </button>
                              <button
                                type="button"
                                onClick={() => copyToClipboard(selectedFile.content, 'file-content')}
                                className="flex items-center gap-1 px-2.5 py-1 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-zinc-300 text-[11px] transition-colors"
                              >
                                {copiedId === 'file-content' ? <Check className="h-3 w-3 text-emerald-400" /> : <Copy className="h-3 w-3" />}
                                <span>Copia</span>
                              </button>
                            </div>
                          </div>

                          {/* Code Content */}
                          <div className="flex-1 overflow-auto p-4 font-mono text-xs leading-relaxed bg-zinc-950 text-zinc-300 selection:bg-purple-600/40">
                            {selectedFile.is_binary ? (
                              <div className="flex flex-col items-center justify-center h-full text-zinc-500 space-y-2">
                                <HardDrive className="h-8 w-8 text-zinc-600" />
                                <span>{selectedFile.content}</span>
                              </div>
                            ) : (
                              <pre className="whitespace-pre">
                                <code>{selectedFile.content}</code>
                              </pre>
                            )}
                          </div>
                        </div>
                      ) : (
                        <div className="flex-1 flex flex-col items-center justify-center p-8 text-center text-zinc-500 space-y-2">
                          <FileCode className="h-10 w-10 text-zinc-700" />
                          <p className="text-xs">Seleziona un file dall'albero a sinistra per visualizzarne il codice sorgente o analizzarlo con l'AI.</p>
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              </div>
            )}

            {/* 5. MODALE COLLEGA PROGETTO O REPOSITORY GIT */}
            {connectModalOpen && (
              <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80 backdrop-blur-sm p-4 animate-in fade-in duration-200">
                <div className="w-full max-w-lg rounded-2xl border border-zinc-800 bg-zinc-900 p-6 shadow-2xl space-y-4">
                  <div className="flex items-center justify-between border-b border-zinc-800 pb-3">
                    <div className="flex items-center gap-2.5">
                      <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-purple-600/20 text-purple-400 border border-purple-500/30">
                        <FolderGit2 className="h-5 w-5" />
                      </div>
                      <div>
                        <h3 className="text-base font-bold text-zinc-100">Collega Progetto o Git</h3>
                        <p className="text-xs text-zinc-400">Aggiungi una cartella locale, share di rete o repo Git.</p>
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => { setConnectModalOpen(false); setConnectError(null); }}
                      className="p-1 rounded-lg text-zinc-400 hover:text-zinc-100 hover:bg-zinc-800"
                    >
                      <X className="h-5 w-5" />
                    </button>
                  </div>

                  {connectError && (
                    <div className="p-3 rounded-xl bg-red-950/40 border border-red-500/30 text-red-300 text-xs flex items-center gap-2">
                      <AlertCircle className="h-4 w-4 shrink-0" />
                      <span>{connectError}</span>
                    </div>
                  )}

                  <form onSubmit={handleConnectProjectSubmit} className="space-y-4">
                    <div className="space-y-1.5">
                      <label className="text-xs font-semibold text-zinc-300">Percorso o URL Repository Git</label>
                      <input
                        type="text"
                        required
                        value={newProjectPath}
                        onChange={e => setNewProjectPath(e.target.value)}
                        placeholder="Es: C:\progetti\mio-app oppure https://github.com/utente/repo.git"
                        className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3.5 py-2.5 text-xs text-zinc-200 placeholder-zinc-500 focus:outline-none focus:border-purple-500 font-mono"
                      />
                      <span className="text-[10px] text-zinc-500">
                        Supporta percorsi assoluti, cartelle condivise di rete (\\server\share) o link HTTPS Git.
                      </span>
                    </div>

                    <div className="space-y-1.5">
                      <label className="text-xs font-semibold text-zinc-300">Nome Progetto (Opzionale)</label>
                      <input
                        type="text"
                        value={newProjectName}
                        onChange={e => setNewProjectName(e.target.value)}
                        placeholder="Viene dedotto automaticamente se lasciato vuoto"
                        className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3.5 py-2.5 text-xs text-zinc-200 placeholder-zinc-500 focus:outline-none focus:border-purple-500"
                      />
                    </div>

                    <div className="space-y-1.5">
                      <label className="text-xs font-semibold text-zinc-300">Etichetta Dispositivo / Origine</label>
                      <input
                        type="text"
                        value={newProjectDevice}
                        onChange={e => setNewProjectDevice(e.target.value)}
                        placeholder="Es: Workstation V100, PC Laptop, Server Linux..."
                        className="w-full bg-zinc-950 border border-zinc-800 rounded-xl px-3.5 py-2.5 text-xs text-zinc-200 placeholder-zinc-500 focus:outline-none focus:border-purple-500"
                      />
                    </div>

                    <div className="flex items-center justify-end gap-2 pt-2 border-t border-zinc-800">
                      <button
                        type="button"
                        onClick={() => { setConnectModalOpen(false); setConnectError(null); }}
                        className="px-4 py-2 rounded-xl bg-zinc-800 hover:bg-zinc-700 text-zinc-300 text-xs font-semibold transition-colors"
                      >
                        Annulla
                      </button>
                      <button
                        type="submit"
                        disabled={connectingProject || !newProjectPath.trim()}
                        className="flex items-center gap-2 px-4 py-2 rounded-xl bg-purple-600 hover:bg-purple-500 text-white text-xs font-semibold shadow-md transition-colors disabled:opacity-50"
                      >
                        {connectingProject ? (
                          <>
                            <RefreshCw className="h-3.5 w-3.5 animate-spin" />
                            <span>Connessione in corso...</span>
                          </>
                        ) : (
                          <>
                            <Check className="h-3.5 w-3.5" />
                            <span>Collega e Salva</span>
                          </>
                        )}
                      </button>
                    </div>
                  </form>
                </div>
              </div>
            )}
          </div>
        )}

        {/* SEZIONE 4: IMPOSTAZIONI & MODELLI PREDEFINITI (TAB DEDICATO) */}
        {activeTab === 'settings' && (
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
                      Configura i modelli predefiniti, la selezione manuale e l'architettura ibrida {clientDevice.short} / {serverGpuName}.
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={handleDownloadApk}
                    className="flex items-center gap-1.5 px-3 py-2 rounded-xl bg-blue-600 hover:bg-blue-500 active:scale-95 text-white text-xs font-semibold shadow-md transition-all cursor-pointer"
                    title="Scarica e installa l'ultimo APK direttamente dal server"
                  >
                    <Download className="h-4 w-4" />
                    <span className="hidden sm:inline">Aggiorna APK</span>
                    <span className="sm:hidden">APK</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => saveGlobalSettings(settings)}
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
                    Se il download non si avvia, tocca "Apri nel Browser" o incolla l'indirizzo nel browser del tuo dispositivo:
                  </p>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <button
                    type="button"
                    onClick={handleDownloadApk}
                    className="px-3 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-500 active:scale-95 text-white font-medium text-xs shadow-sm transition-colors cursor-pointer"
                  >
                    Apri nel Browser
                  </button>
                  <button
                    type="button"
                    onClick={() => copyToClipboard(getApi('/omnilocal-ai.apk'), 'apk-link')}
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
                          {deviceTarget === 'device' ? `Acceleratore On-Device • ${clientDevice.name}` : `Acceleratore Neurale & Compute Engine`}
                        </h3>
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-mono font-medium border flex items-center gap-1 ${
                          deviceTarget === 'device'
                            ? 'bg-blue-500/10 text-blue-400 border-blue-500/20'
                            : 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20'
                        }`}>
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
                          deviceTarget === 'device'
                            ? 'bg-blue-600 text-white shadow-sm'
                            : 'text-zinc-400 hover:text-zinc-200'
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
                          deviceTarget === 'server'
                            ? 'bg-purple-600 text-white shadow-sm'
                            : 'text-zinc-400 hover:text-zinc-200'
                        }`}
                      >
                        🖥️ {serverGpuName}
                      </button>
                    </div>

                    <button
                      type="button"
                      onClick={() => fetchModels()}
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
                          fetchModels();
                        }}
                        className="px-2.5 py-1.5 rounded-lg bg-red-950/40 hover:bg-red-900/60 border border-red-500/30 text-red-300 text-xs font-medium transition-colors"
                        title="Scarica il modello dalla VRAM per liberare tutta la memoria"
                      >
                        Libera VRAM
                      </button>
                    )}
                  </div>
                </div>

                {/* 4 APPLE GAUGES */}
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  {/* Gauge 1: RAM / VRAM Allocata */}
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
                          width: `${deviceTarget === 'device' ? phoneRam.pct : Math.min(100, Math.max(5, ((gpuTelemetry?.vram_used_mb || 0) / (status?.gpu?.memory_total_mb || 32768)) * 100))}%`
                        }}
                      />
                    </div>
                    <span className="text-[10px] text-zinc-400 block text-right font-mono">
                      {deviceTarget === 'device'
                        ? `Modello: ~${phoneRam.modelGb} GB (${phoneRam.pct}%)`
                        : `${Math.round(((gpuTelemetry?.vram_used_mb || 0) / (status?.gpu?.memory_total_mb || 32768)) * 100)}% Utilizzato`}
                    </span>
                  </div>

                  {/* Gauge 2: Temperatura */}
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

                  {/* Gauge 3: Consumo Energetico */}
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

                  {/* Gauge 4: Modello Attivo */}
                  <div className="p-3 rounded-xl bg-white/[0.02] border border-white/[0.05] space-y-1">
                    <span className="text-[11px] text-zinc-400 block">
                      {deviceTarget === 'device' ? 'Modello in RAM' : 'Modello in VRAM'}
                    </span>
                    <span className="text-xs font-semibold text-zinc-200 block truncate" title={deviceTarget === 'device' ? (selectedModel || 'Gemma 2 4B') : (activeModelInfo?.current_model || 'Qwen 3.8 27B Vision')}>
                      {deviceTarget === 'device' ? (selectedModel || 'Gemma 2 4B') : (activeModelInfo?.current_model || 'Qwen 3.8 27B Vision')}
                    </span>
                    <span className={`text-[10px] font-medium flex items-center gap-1 ${
                      deviceTarget === 'device' || activeModelInfo?.status === 'ready' ? 'text-emerald-400' : 'text-amber-400'
                    }`}>
                      <span className={`h-1.5 w-1.5 rounded-full ${
                        deviceTarget === 'device' || activeModelInfo?.status === 'ready' ? 'bg-emerald-400' : 'bg-amber-400 animate-pulse'
                      }`} />
                      {deviceTarget === 'device' ? '100% In-Memory' : (activeModelInfo?.status_message || 'Pronto su GPU')}
                    </span>
                  </div>
                </div>
              </div>

              {/* CARD 1: SELEZIONE MODELLI & CARICAMENTO ISTANTANEO (APPLE STUDIO STYLE) */}
              <div className="space-y-4 p-5 rounded-2xl bg-zinc-900/80 border border-white/[0.06] shadow-lg backdrop-blur-xl">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-zinc-800 pb-3">
                  <div>
                    <h3 className="text-sm font-bold text-zinc-100 flex items-center gap-2">
                      <Zap className="h-4 w-4 text-purple-400" />
                      Catalogo Modelli & Switch Istantaneo su {serverGpuName}
                    </h3>
                    <p className="text-xs text-zinc-400 mt-0.5">
                      Tocca "Carica su GPU" per trasferire qualsiasi modello nella memoria della GPU ({serverGpuName}) in tempo reale.
                    </p>
                  </div>
                  <span className="text-xs text-purple-300 font-medium bg-purple-950/60 border border-purple-500/30 px-2.5 py-1 rounded-full">
                    {models.length} Modelli Disponibili
                  </span>
                </div>

                {/* MODELLI CARDS INTERATTIVE */}
                {models.length === 0 ? (
                  <div className="p-4 rounded-xl border border-zinc-800 bg-zinc-950/80 text-center space-y-3">
                    <div className="text-zinc-400 text-xs">
                      {serverOnline ? 'Nessun modello LLM trovato o scansione in corso...' : 'Server PC non connesso. Connettiti via Tailscale o usa i modelli locali del dispositivo:'}
                    </div>
                    <div className="flex flex-wrap items-center justify-center gap-2">
                      <button
                        type="button"
                        onClick={() => autoDetectServer()}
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
                                <span className="text-xs font-bold text-zinc-100">
                                  {m.name.split('(')[0]}
                                </span>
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
                              <span className="text-[10px] text-zinc-400 font-mono shrink-0">
                                ~{Math.round(m.vram_mb / 1024)} GB VRAM
                              </span>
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

                        {/* PULSANTI DI AZIONE */}
                        <div className="flex items-center gap-2 pt-1 border-t border-zinc-800/60">
                          {isActive ? (
                            <div className="flex-1 text-center py-1.5 rounded-lg bg-emerald-500/10 border border-emerald-500/20 text-emerald-300 text-xs font-semibold flex items-center justify-center gap-1.5">
                              <CheckCircle2 className="h-3.5 w-3.5" />
                              <span>In Esecuzione su GPU</span>
                            </div>
                          ) : (
                            <button
                              type="button"
                              onClick={() => handleLoadModelToGpu(m.id, m.id)}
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
                              saveGlobalSettings({ ...settings, default_chat_model: m.id });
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

                {/* MODELLI IMMAGINI PREDEFINITI */}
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
                      deviceTarget === 'server'
                        ? 'bg-purple-600/20 border-purple-500 text-white shadow-xs'
                        : 'bg-zinc-900 border-zinc-800 text-zinc-400 hover:text-zinc-200'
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
                      deviceTarget === 'device'
                        ? 'bg-emerald-600/20 border-emerald-500 text-white shadow-xs'
                        : 'bg-zinc-900 border-zinc-800 text-zinc-400 hover:text-zinc-200'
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
                      deviceTarget === 'hybrid'
                        ? 'bg-cyan-600/20 border-cyan-500 text-white shadow-xs'
                        : 'bg-zinc-900 border-zinc-800 text-zinc-400 hover:text-zinc-200'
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

              {/* CARD DEDICATA: MODELLI LOCALI ON-DEVICE (GEMMA 4B / FILE GGUF DISPOSITIVO) */}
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

                {/* PULSANTE IMPORTA FILE GGUF DA MEMORIA TELEFONO */}
                <input
                  type="file"
                  ref={localModelFileInputRef}
                  onChange={handleSelectLocalModelFile}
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
                        Tocca per sfogliare la cartella Download o l'archivio interno del tuo dispositivo.
                      </span>
                    </div>
                  </div>
                  <span className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold shrink-0">
                    Sfoglia File
                  </span>
                </div>

                {/* GUIDA EDGE GALLERY & DOWNLOAD DIRETTO */}
                <div className="p-3.5 rounded-xl bg-zinc-950/80 border border-zinc-800 text-xs space-y-2">
                  <div className="flex items-center gap-2 text-zinc-300 font-semibold">
                    <span className="text-amber-400">💡</span>
                    <span>Perché Edge Gallery non mostra il file nelle altre app?</span>
                  </div>
                  <p className="text-[11px] text-zinc-400 leading-relaxed">
                    L'app <strong>AI Edge Gallery</strong> salva i modelli nella sua sandbox privata protetta (<code className="text-zinc-300">/data/data/com.google.ai.edge.gallery/files/</code>) in formato proprietario LiteRT (<code className="text-zinc-300">.litertlm</code>). Per motivi di sicurezza, Android impedisce alle altre app di leggere direttamente quella cartella privata.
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
                    I file scaricati tramite browser finiscono nella cartella <strong>Download</strong> del dispositivo e possono essere selezionati all'istante con il tasto "Sfoglia File"!
                  </p>
                </div>

                {/* LISTA MODELLI LOCALI DISPOSITIVO */}
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                  {deviceModels.map(dm => {
                    const isSelected = selectedModel === dm.id && deviceTarget === 'device';
                    return (
                      <div
                        key={dm.id}
                        className={`p-3.5 rounded-xl border transition-all flex flex-col justify-between space-y-2.5 ${
                          isSelected
                            ? 'bg-emerald-950/30 border-emerald-500/60 shadow-md ring-1 ring-emerald-500/30'
                            : 'bg-zinc-950 border-zinc-800/80 hover:border-zinc-700'
                        }`}
                      >
                        <div>
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-xs font-bold text-zinc-100 truncate">
                              {dm.name}
                            </span>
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
                              isSelected
                                ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40'
                                : 'bg-zinc-800 hover:bg-zinc-700 text-zinc-200'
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
                    onClick={scanSystemModels}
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

              {/* CARD 4: CONNESSIONE SERVER (PER TELEFONO E DESKTOP) */}
              <div className="space-y-3 p-4 rounded-xl bg-zinc-950 border border-zinc-800">
                <div className="flex items-center justify-between">
                  <label className="text-xs font-semibold text-zinc-200 flex items-center gap-2">
                    <Server className="h-4 w-4 text-emerald-400" />
                    Indirizzo Endpoint Server PC (Tailscale VPN / Wi-Fi)
                  </label>
                  <span className={`text-[10px] px-2 py-0.5 rounded-full font-semibold ${
                    serverOnline ? 'bg-emerald-500/10 text-emerald-400 border border-emerald-500/20' : 'bg-red-500/10 text-red-400 border border-red-500/20'
                  }`}>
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
                    onClick={() => autoDetectServer(serverUrl)}
                    className="px-3 py-2 rounded-xl bg-purple-600 hover:bg-purple-500 text-xs text-white font-semibold cursor-pointer shrink-0"
                  >
                    Testa
                  </button>
                </div>

                {/* PULSANTI RAPIDI 1-TOUCH */}
                <div className="flex flex-wrap items-center gap-2 pt-1">
                  {status?.tailscale_ip && (
                    <button
                      type="button"
                      onClick={() => autoDetectServer(`http://${status.tailscale_ip}:8000`)}
                      className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-purple-950/40 hover:bg-purple-900/50 border border-purple-500/30 text-purple-200 text-xs font-medium transition-colors cursor-pointer"
                    >
                      <Globe className="h-3.5 w-3.5 text-purple-400" />
                      <span>🌐 Usa Tailscale ({status.tailscale_ip})</span>
                    </button>
                  )}
                  {status?.lan_ip && (
                    <button
                      type="button"
                      onClick={() => autoDetectServer(`http://${status.lan_ip}:8000`)}
                      className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-zinc-900 hover:bg-zinc-800 border border-zinc-700 text-zinc-300 text-xs font-medium transition-colors cursor-pointer"
                    >
                      <Server className="h-3.5 w-3.5 text-zinc-400" />
                      <span>🏠 Usa LAN ({status.lan_ip})</span>
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => autoDetectServer()}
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
                  <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${
                    status?.llama_engine?.installed
                      ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30'
                      : 'bg-amber-500/15 text-amber-300 border border-amber-500/30'
                  }`}>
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
                        setTimeout(fetchStatus, 1200);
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
                    <span className="text-[11px] text-amber-300 font-mono">
                      {status.llama_engine.progress_pct}%
                    </span>
                  )}
                </div>

                {/* CATALOGO MODELLI GGUF STARTER */}
                {ggufCatalog.length > 0 && (
                  <div className="pt-2 border-t border-zinc-800/70 space-y-2">
                    <div className="flex items-center justify-between text-[11px] text-zinc-300 font-medium">
                      <span>Modelli Chat GGUF (Download automatico):</span>
                      <button
                        type="button"
                        onClick={fetchGgufCatalog}
                        className="text-[10px] text-emerald-400 hover:underline"
                      >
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
                                        fetchGgufCatalog();
                                        fetchModels();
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

                {/* BARRA DI RICERCA LIVE HUGGING FACE HUB + FIT HARDWARE */}
                <div className="pt-2 border-t border-zinc-800/70">
                  <ModelDiscoverBar
                    kind="llm"
                    getApi={getApi}
                    hwLabel={serverGpuName}
                    onLlmDownloaded={() => {
                      fetchGgufCatalog();
                      fetchModels();
                      scanSystemModels();
                    }}
                  />
                </div>

                {/* INFO DISPOSITIVO CLIENT & HTTPS WEBGPU */}
                <div className="pt-2 border-t border-zinc-800/70 space-y-1 text-[11px] text-zinc-400">
                  <div>
                    📱 Dispositivo rilevato: <strong className="text-zinc-200">{clientDevice.name}</strong> ({clientDevice.ramGb} GB RAM • {clientDevice.webgpuSupported ? 'WebGPU attivo' : 'WebGPU richiede HTTPS'})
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
                  <span className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${
                    status?.media_engine?.installed
                      ? 'bg-emerald-500/15 text-emerald-300 border border-emerald-500/30'
                      : 'bg-amber-500/15 text-amber-300 border border-amber-500/30'
                  }`}>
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
                        setTimeout(fetchStatus, 1500);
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
                    <span className="text-[11px] text-purple-300 font-mono">
                      {status?.media_engine?.progress_pct || 0}%
                    </span>
                  )}
                </div>
              </div>

              {/* CARD COMMUNITY GPU MESH & COMPUTE POINTS (E2EE) */}
              <MeshPanel getApi={getApi} />

              {/* CARD 5: PARAMETRI DI INFERENZA & RAGIONAMENTO */}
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

                {/* Livello Ragionamento */}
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

                {/* Finestra di Contesto */}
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

                {/* Web Search */}
                <div className="flex items-center justify-between pt-2 border-t border-zinc-800/60">
                  <div className="space-y-0.5">
                    <div className="flex items-center gap-2 text-xs font-semibold text-zinc-200">
                      <Globe className="h-4 w-4 text-blue-400" />
                      Ricerca Web in tempo reale
                    </div>
                    <p className="text-[11px] text-zinc-400">
                      Cerca informazioni web recenti prima di rispondere.
                    </p>
                  </div>
                  <button
                    type="button"
                    onClick={() => setSettings({ ...settings, web_search: settings.web_search === 'on' ? 'off' : 'on' })}
                    className={`w-12 h-6 rounded-full transition-colors relative p-0.5 cursor-pointer ${
                      settings.web_search === 'on' ? 'bg-blue-600' : 'bg-zinc-800'
                    }`}
                  >
                    <div
                      className={`w-5 h-5 rounded-full bg-white transition-transform ${
                        settings.web_search === 'on' ? 'translate-x-6' : 'translate-x-0'
                      }`}
                    />
                  </button>
                </div>

                {/* TOGGLE AGENTE SISTEMA UNIVERSALE NELLA SEZIONE IMPOSTAZIONI */}
                {renderAgentPermissionControls()}

                {/* MOTORE LLM, GPU A RIPOSO ALL'AVVIO & PROVIDER API (STRATA / OPENROUTER / CUSTOM) */}
                <div className="pt-3 border-t border-zinc-800/60 space-y-3">
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <div className="flex items-center gap-2 text-xs font-semibold text-zinc-200">
                      <Server className="h-4 w-4 text-sky-400" />
                      Motore Chat & Fornitori API (GPU / Strata / OpenRouter)
                    </div>
                    <button
                      type="button"
                      onClick={handleUnloadGpuAll}
                      className="text-[11px] px-2.5 py-1 rounded-lg bg-red-950/60 hover:bg-red-900/70 text-red-300 border border-red-500/20 cursor-pointer"
                    >
                      Scarica tutta la VRAM ora
                    </button>
                  </div>

                  {/* Toggle Autoload GPU all'avvio */}
                  <div className="flex items-center justify-between gap-3 bg-[#131314] border border-white/[0.08] rounded-xl p-3">
                    <div className="space-y-0.5">
                      <div className="text-xs font-medium text-zinc-200">Pre-carica modello in GPU all'avvio</div>
                      <p className="text-[11px] text-zinc-400">
                        Consigliato <strong>Spento</strong>: all'avvio OmniLocal lascia la GPU a riposo (`0 MB`) e carichi/usi solo ciò che decidi tu.
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => quickToggleSetting({ autoload_on_startup: settings.autoload_on_startup === 'on' ? 'off' : 'on' })}
                      className={`w-12 h-6 rounded-full transition-colors relative p-0.5 cursor-pointer shrink-0 ${
                        settings.autoload_on_startup === 'on' ? 'bg-purple-600' : 'bg-zinc-800'
                      }`}
                    >
                      <div
                        className={`w-5 h-5 rounded-full bg-white transition-transform ${
                          settings.autoload_on_startup === 'on' ? 'translate-x-6' : 'translate-x-0'
                        }`}
                      />
                    </button>
                  </div>

                  {/* Selezione 3 modalità */}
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
                          (settings.llm_provider || 'local') === tab.id
                            ? 'bg-sky-500/15 border-sky-500/50 text-sky-200'
                            : 'bg-[#131314] border-white/10 text-zinc-400 hover:text-zinc-200'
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
                        onClick={() => handleActivateProvider('local', { unload_gpu: false })}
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
                          onClick={fetchProvidersStatus}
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
                                onClick={() => handleActivateProvider('strata', { model_id: inst.model_id, unload_gpu: true })}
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
                          onClick={() => handleTestProvider('strata')}
                          disabled={testingProvider}
                          className="px-3 py-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-xs text-zinc-200 cursor-pointer"
                        >
                          {testingProvider ? 'Test in corso...' : 'Testa Connessione Strata'}
                        </button>
                        <button
                          type="button"
                          onClick={() => handleActivateProvider('strata', { model_id: settings.strata_model || undefined, unload_gpu: true })}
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
                          onClick={() => handleTestProvider('api')}
                          disabled={testingProvider}
                          className="px-3 py-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-xs text-zinc-200 cursor-pointer"
                        >
                          {testingProvider ? 'Verifica...' : 'Testa & Carica Modelli'}
                        </button>
                        <button
                          type="button"
                          onClick={() => handleActivateProvider('api', { model_id: settings.api_model, unload_gpu: true })}
                          className="px-3 py-1.5 rounded-lg bg-sky-600 hover:bg-sky-500 text-xs font-semibold text-white cursor-pointer"
                        >
                          Salva e Attiva Provider API (libera VRAM)
                        </button>
                      </div>
                    </div>
                  )}

                  {providerTestMsg && (
                    <div className="text-xs px-3 py-1.5 rounded-lg bg-zinc-900 border border-white/10 text-zinc-200">
                      {providerTestMsg}
                    </div>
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
                        handleSpeakText('test-voice-preview', sampleMap[langCode] || sampleMap.it);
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
                        const nextVoice = keepQwen3 ? settings.tts_voice : (matchingEdge?.id || settings.tts_voice);
                        const nextOmniSpk = keepOmniQwen3 ? settings.omni_speaker : (matchingEdge?.id || settings.omni_speaker);
                        quickToggleSetting({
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
                        quickToggleSetting({ tts_voice: vid });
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

                {/* MEMORIA PERSISTENTE GLOBALE CROSS-CHAT & CROSS-PROGETTO */}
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
                      <div
                        className={`w-5 h-5 rounded-full bg-white transition-transform ${
                          settings.memory_enabled !== 'off' ? 'translate-x-6' : 'translate-x-0'
                        }`}
                      />
                    </button>
                  </div>

                  <div className="bg-[#131314] border border-white/[0.08] rounded-xl p-3 space-y-2.5">
                    <div className="flex items-center justify-between gap-2 flex-wrap">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-[11px] font-medium text-zinc-300">
                          {loadingMemories ? 'Caricamento memoria...' : `${memories.length} ricordi • ${memorySummaries.length} sessioni`}
                        </span>
                        <span className={`text-[10px] px-1.5 py-0.5 rounded font-mono ${
                          vectorStatus?.neural_ready ? 'bg-emerald-500/15 text-emerald-300' : 'bg-blue-500/15 text-blue-300'
                        }`}>
                          {vectorStatus?.neural_ready ? `Vettori: ${vectorStatus.neural_model} (384d)` : 'Vettori: Ibrido Multilingua'}
                        </span>
                      </div>
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={handleReindexProjectsMemory}
                          disabled={reindexingProjects}
                          className="text-[11px] px-2 py-1 rounded-lg bg-purple-900/50 hover:bg-purple-800/60 text-purple-200 cursor-pointer flex items-center gap-1 disabled:opacity-50"
                        >
                          <FolderGit2 className="h-3 w-3" />
                          {reindexingProjects ? 'Indicizzo...' : 'Indicizza Progetti'}
                        </button>
                        <button
                          type="button"
                          onClick={fetchMemories}
                          className="text-[11px] px-2 py-1 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-zinc-300 cursor-pointer flex items-center gap-1"
                        >
                          <RefreshCw className="h-3 w-3" />
                          Aggiorna
                        </button>
                        {memories.length > 0 && (
                          <button
                            type="button"
                            onClick={handleClearMemories}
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
                        onKeyDown={e => { if (e.key === 'Enter') { e.preventDefault(); handleAddMemory(); } }}
                        placeholder="Aggiungi un ricordo permanente (es. Mi chiamo Matteo, usa porte alte...)"
                        className="flex-1 bg-[#1e1f20] border border-white/10 rounded-lg px-2.5 py-1.5 text-xs text-zinc-200 placeholder-zinc-500 focus:outline-none focus:border-purple-400"
                      />
                      <button
                        type="button"
                        onClick={handleAddMemory}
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
                                <span className="text-[10px] uppercase tracking-wider px-1.5 py-0.5 rounded bg-purple-500/15 text-purple-300 font-medium">
                                  {m.category}
                                </span>
                                <span className="text-[10px] px-1.5 py-0.5 rounded bg-zinc-800 text-zinc-400">
                                  {m.project_name ? `Progetto: ${m.project_name}` : 'Globale'}
                                </span>
                              </div>
                              <p className="text-xs text-zinc-200 break-words">{m.content}</p>
                            </div>
                            <button
                              type="button"
                              onClick={() => handleDeleteMemory(m.id)}
                              title="Elimina ricordo"
                              className="p-1 text-zinc-500 hover:text-red-400 cursor-pointer shrink-0"
                            >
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
                  onClick={() => saveGlobalSettings(settings)}
                  disabled={savingSettings}
                  className="w-full py-3 rounded-xl bg-purple-600 hover:bg-purple-500 active:scale-98 text-white font-semibold text-sm shadow-lg transition-all flex items-center justify-center gap-2 cursor-pointer disabled:opacity-50"
                >
                  <Check className="h-4 w-4" />
                  <span>{savingSettings ? 'Salvataggio in corso...' : 'Salva Tutte le Impostazioni'}</span>
                </button>
              </div>
            </div>
          </div>
        )}
      </main>
      <VoiceLiveModal
        open={voiceLiveOpen}
        onClose={() => setVoiceLiveOpen(false)}
        apiBase={getApi}
        conversationId={activeConvId}
        ensureConversationId={ensureActiveConversation}
        selectedModel={
          (settings.llm_provider === 'strata' || settings.llm_provider === 'api')
            ? (status?.active_model || selectedModel)
            : selectedModel
        }
        webSearch={settings.web_search === 'on'}
        agentMode={settings.agent_mode !== 'off'}
        agentAccessLevel={settings.agent_access_level || 'full'}
        reasoningEffort={settings.reasoning_effort || 'medium'}
        ttsVoice={settings.tts_voice || 'edge:it-IT-IsabellaNeural'}
        onChangeTtsVoice={vid => quickToggleSetting({ tts_voice: vid })}
        voiceLanguage={settings.voice_language || 'it'}
        onChangeVoiceLanguage={(lang, nextVoice, nextOmniSpk) => {
          quickToggleSetting({
            voice_language: lang,
            ...(nextVoice ? { tts_voice: nextVoice } : {}),
            ...(nextOmniSpk ? { omni_speaker: nextOmniSpk } : {}),
          });
        }}
        voiceEngine={settings.voice_engine === 'qwen_omni' ? 'qwen_omni' : 'pipeline'}
        omniModel={settings.omni_model || 'Qwen/Qwen2.5-Omni-3B'}
        omniSpeaker={settings.omni_speaker || 'edge:it-IT-IsabellaNeural'}
        onChangeVoiceEngine={eng => quickToggleSetting({ voice_engine: eng })}
        onChangeOmniModel={mid => quickToggleSetting({ omni_model: mid })}
        onChangeOmniSpeaker={spk => quickToggleSetting({ omni_speaker: spk })}
        tailscaleDns={status?.tailscale_dns}
        onTurnComplete={handleVoiceTurnComplete}
      />
    </div>
  );
}
