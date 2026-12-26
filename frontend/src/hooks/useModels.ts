import React, { useEffect, useMemo, useRef, useState } from 'react';
import type { GlobalSettings, LocalEngineItem, ModelItem, ServerStatus, SlashCommandSpec } from '../types';
import {
  WEBLLM_DEVICE_MODELS,
  type ClientHardwareInfo,
} from '../lib/webllm';
import type { ApiUrlResolver } from '../lib/api';
import { getRememberedServerUrls, rememberServerAddresses, scanLocalNetworkForServer, isCapacitorNative } from '../lib/server';

export const DEFAULT_SLASH_COMMANDS: SlashCommandSpec[] = [
  { command: 'plan', title: 'Planner & Architetto', badge: 'Pianifica', description: 'Ispeziona file e progetta un piano operativo passo-passo.', placeholder: 'obiettivo o feature da progettare...' },
  { command: 'audit', title: 'Security & Network Auditor', badge: 'Sicurezza', description: 'Analizza porte aperte, firewall OS, Tailscale e sicurezza rete.', placeholder: 'ambito da verificare (opzionale)...' },
  { command: 'coder', title: 'Full-Stack Code Agent', badge: 'Codice', description: 'Scrive, modifica codice ed esegue build e test reali.', placeholder: 'modifica o feature da implementare...' },
  { command: 'team', title: 'Multi-Agent Swarm', badge: 'Sub-Agenti', description: 'Coordina sotto-agenti specializzati (Analyst, Coder, Verifier).', placeholder: 'task complesso multi-agente...' },
  { command: 'sys', title: 'SysAdmin & Hardware', badge: 'Sistema', description: 'Diagnostica OS, dischi, GPU/processi e dispositivi ADB.', placeholder: 'controllo hardware/processi (opzionale)...' },
  { command: 'fix', title: 'Bug Hunter & Auto-Fix', badge: 'Debug', description: 'Trova errori nei file/log, applica la patch e verifica.', placeholder: 'errore o bug da risolvere...' },
  { command: 'research', title: 'Deep Web Researcher', badge: 'Web Search', description: 'Cerca fonti e documentazione online aggiornata con URL reali.', placeholder: 'argomento o docs da cercare...' },
  { command: 'terminal', title: 'Direct Shell Executor', badge: 'Shell', description: 'Esegue comandi reali PowerShell/Bash e spiega l’output.', placeholder: 'comando da eseguire...' },
  { command: 'loop', title: 'Task Autonomo Supervisionato', badge: 'Worker+Sup', description: 'Worker locale supervisionato automaticamente da API esterna o agente CLI/Inbox.', placeholder: '[--openrouter | --inbox] obiettivo da completare...' },
  { command: 'salute', title: 'Assistente Salute (100% Locale)', badge: 'Salute', description: 'Referti medici, esami e salute in modalità 100% locale e isolata.', placeholder: 'domanda sui tuoi esami o allega un referto...' },
  { command: 'coach', title: 'Personal Trainer & Fitness', badge: 'Coach', description: 'Schede allenamento, progressioni, recupero e obiettivi fisici.', placeholder: 'obiettivo o allenamento di oggi...' },
  { command: 'casa', title: 'Controllo Casa & Domotica', badge: 'Casa', description: 'Dispositivi smart home, stanze e routine domestiche.', placeholder: 'comando o controllo per la casa...' },
  { command: 'mail', title: 'Segretario Email & Agenda', badge: 'Mail', description: 'Email, scadenze e bozze (sempre locale, conferma invio).', placeholder: 'cerca email, riassumi messaggi o prepara bozza...' },
];

export function useModels(deps: {
  getApi: ApiUrlResolver;
  serverUrl: string;
  setServerUrl: (url: string) => void;
  settings: GlobalSettings;
  setSettings: React.Dispatch<React.SetStateAction<GlobalSettings>>;
  refreshPhoneAccess: () => void;
  onDiffusionModelsScanned?: (list: any[]) => void;
}) {
  const { getApi, serverUrl, setServerUrl, settings, setSettings, refreshPhoneAccess, onDiffusionModelsScanned } = deps;

  const [status, setStatus] = useState<ServerStatus | null>(null);
  const [serverOnline, setServerOnline] = useState<boolean>(true);
  const [models, setModels] = useState<ModelItem[]>([]);
  const [selectedModel, setSelectedModel] = useState<string>('LFM2.5-24B-A2B-UD-Q4_K_XL.gguf');
  const [gpuTelemetry, setGpuTelemetry] = useState<any>(null);
  const [activeModelInfo, setActiveModelInfo] = useState<any>(null);
  const [isLoadingModel, setIsLoadingModel] = useState<boolean>(false);
  const [modelLoadingMessage, setModelLoadingMessage] = useState<string>('');
  const [deviceTarget, setDeviceTarget] = useState<'server' | 'device' | 'hybrid'>('server');
  const [scannedModels, setScannedModels] = useState<any>(null);
  const [scanningModels, setScanningModels] = useState(false);
  const [installingLlama, setInstallingLlama] = useState(false);
  const [installingMedia, setInstallingMedia] = useState(false);
  const [ggufCatalog, setGgufCatalog] = useState<any[]>([]);
  const [ggufDownload, setGgufDownload] = useState<any>(null);
  const localModelFileInputRef = useRef<HTMLInputElement | null>(null);

  const [hostCaps, setHostCaps] = useState<{
    os: string;
    arch: string;
    shell: string;
    workspace_root: string;
    worker_blocked: boolean;
    commands?: SlashCommandSpec[];
  } | null>(null);
  const [slashCommands, setSlashCommands] = useState<SlashCommandSpec[]>(DEFAULT_SLASH_COMMANDS);

  const [providerPresets, setProviderPresets] = useState<Array<{ id: string; name: string; base_url: string; sample_model: string }>>([
    { id: 'openrouter', name: 'OpenRouter', base_url: 'https://openrouter.ai/api/v1', sample_model: 'qwen/qwen3-32b' },
    { id: 'openai', name: 'OpenAI', base_url: 'https://api.openai.com/v1', sample_model: 'gpt-4o-mini' },
    { id: 'groq', name: 'Groq', base_url: 'https://api.groq.com/openai/v1', sample_model: 'llama-3.3-70b-versatile' },
    { id: 'deepseek', name: 'DeepSeek', base_url: 'https://api.deepseek.com/v1', sample_model: 'deepseek-chat' },
    { id: 'together', name: 'Together AI', base_url: 'https://api.together.xyz/v1', sample_model: 'Qwen/Qwen2.5-72B-Instruct-Turbo' },
    { id: 'ollama', name: 'Ollama Locale', base_url: 'http://127.0.0.1:11434/v1', sample_model: 'qwen2.5:14b' },
    { id: 'lmstudio', name: 'LM Studio Locale', base_url: 'http://127.0.0.1:1234/v1', sample_model: 'local-model' },
    { id: 'magnitude', name: 'Magnitude (GPU+RAM+SSD / :10100)', base_url: 'http://127.0.0.1:10100/v1', sample_model: 'qwen3.8-flash-next' },
    { id: 'ninfer_v100', name: 'ninfer-v100 (CUDA sm_70 / :8080)', base_url: 'http://127.0.0.1:8080/v1', sample_model: 'qwen4-35b-a3b' },
    { id: 'vllm', name: 'vLLM / SGLang Locale (:8001)', base_url: 'http://127.0.0.1:8001/v1', sample_model: 'Qwen/Qwen3-32B' },
    { id: 'custom', name: 'Endpoint Custom (OpenAI API)', base_url: '', sample_model: '' },
  ]);
  const [strataInstances, setStrataInstances] = useState<NonNullable<ServerStatus['strata_instances']>>([]);
  const [localEngines, setLocalEngines] = useState<LocalEngineItem[]>([]);
  const [apiKeyDraft, setApiKeyDraft] = useState('');
  const [apiShowKey, setApiShowKey] = useState(false);
  const [providerModelsList, setProviderModelsList] = useState<Array<{ id: string; name: string; context_length?: number }>>([]);
  const [testingProvider, setTestingProvider] = useState(false);
  const [providerTestMsg, setProviderTestMsg] = useState<string | null>(null);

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
      recommended: true,
    };

    setDeviceModels(prev => {
      const updated = [newModel, ...prev.filter(m => m.name !== newModel.name)];
      localStorage.setItem('omnilocal_device_models', JSON.stringify(updated));
      return updated;
    });

    setSelectedModel(newModel.id);
    setDeviceTarget('device');
  };

  const getSelectedDeviceModel = () => deviceModels.find(m => m.id === selectedModel) || deviceModels[0];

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
      pct,
    };
  };

  const phoneRam = getPhoneRamStats();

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

  const scanSystemModels = async () => {
    setScanningModels(true);
    try {
      const res = await fetch(getApi('/api/system/models-scan'));
      if (res.ok) {
        const data = await res.json();
        setScannedModels(data);

        if (data.diffusion_models && Array.isArray(data.diffusion_models)) {
          onDiffusionModelsScanned?.(data.diffusion_models);
        }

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
                context_tokens: 8192,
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

  // Ricorda LAN/Tailscale del server da ogni /api/status riuscito (generico:
  // nessun IP hardcodato, vale per qualunque installazione/utente).
  const rememberLanFromStatus = (data: any) => rememberServerAddresses(data);

  const fetchStatus = async () => {
    try {
      const res = await fetch(getApi('/api/status'));
      if (res.ok) {
        const data = await res.json();
        setStatus(data);
        rememberLanFromStatus(data);
        if (Array.isArray(data.strata_instances)) {
          setStrataInstances(data.strata_instances);
        }
        if (data.engine_loading) {
          setIsLoadingModel(true);
          setModelLoadingMessage(data.active_model || 'Caricamento modello in corso...');
        } else if (data.engine_online) {
          setIsLoadingModel(false);
          setModelLoadingMessage('');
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
        refreshPhoneAccess();
      } else {
        if (typeof document === 'undefined' || document.visibilityState !== 'hidden') {
          setServerOnline(false);
        }
      }
    } catch {
      // Su Android/mobile una fetch in background fallisce per sospensione OS:
      // non mostrare il banner "Server non connesso" finche' l'app non e' visibile.
      if (typeof document === 'undefined' || document.visibilityState !== 'hidden') {
        setServerOnline(false);
      }
    }
  };

  // Al rientro dal background o ritorno online, aggiorna subito lo stato server
  // così il banner giallo sparisce istantaneamente senza attendere il polling.
  useEffect(() => {
    const onResume = () => {
      if (typeof document !== 'undefined' && document.visibilityState === 'hidden') return;
      window.setTimeout(() => { void fetchStatus(); }, 250);
    };
    document.addEventListener('visibilitychange', onResume);
    window.addEventListener('focus', onResume);
    window.addEventListener('online', onResume);
    return () => {
      document.removeEventListener('visibilitychange', onResume);
      window.removeEventListener('focus', onResume);
      window.removeEventListener('online', onResume);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [getApi]);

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
            m => m.id === selectedModel || m.id.endsWith(`/${selectedModel}`) || m.id.endsWith(`\\${selectedModel}`),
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

  const autoDetectServer = async (manualTarget?: string, onDiscovered?: () => void) => {
    if (manualTarget) {
      try {
        const controller = new AbortController();
        const timeout = setTimeout(() => controller.abort(), 2500);
        const res = await fetch(`${manualTarget.replace(/\/+$/, '')}/api/status`, { signal: controller.signal });
        clearTimeout(timeout);
        if (res.ok) {
          const data = await res.json();
          if (data && (data.engine_online !== undefined || data.status)) {
            setServerUrl(manualTarget);
            localStorage.setItem('omnilocal_server_url', manualTarget);
            setStatus(data);
            rememberLanFromStatus(data);
            setServerOnline(true);
            fetchModels();
            onDiscovered?.();
            return manualTarget;
          }
        }
      } catch {
        console.warn('Target manuale non raggiungibile:', manualTarget);
      }
    }

    const nativeApp = isCapacitorNative();
    const currentOrigin =
      typeof window !== 'undefined' &&
      !nativeApp &&
      window.location.protocol.startsWith('http') &&
      window.location.port !== '5173' &&
      window.location.port !== '4173'
        ? window.location.origin
        : '';

    const tailscaleCandidate = status?.tailscale_ip ? `http://${status.tailscale_ip}:8000` : '';
    const lanCandidate = status?.lan_ip ? `http://${status.lan_ip}:8000` : '';
    const remembered = getRememberedServerUrls();
    const safeServerUrl = nativeApp && /^https?:\/\/localhost(:\d+)?$/i.test(serverUrl) ? '' : serverUrl;

    const candidates = Array.from(
      new Set([
        currentOrigin,
        safeServerUrl,
        tailscaleCandidate,
        lanCandidate,
        remembered.lan,
        remembered.tailscale,
        'http://127.0.0.1:8000',
        'http://10.0.2.2:8000',
      ]),
    ).filter(Boolean);

    const probe = async (url: string, timeoutMs = 2400): Promise<string> => {
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), timeoutMs);
      try {
        const res = await fetch(`${url.replace(/\/+$/, '')}/api/status`, { signal: controller.signal });
        clearTimeout(timeout);
        if (res.ok) {
          const data = await res.json();
          if (data && (data.engine_online !== undefined || data.status)) {
            setStatus(data);
            rememberLanFromStatus(data);
            return url;
          }
        }
      } catch {}
      clearTimeout(timeout);
      throw new Error(`Unreachable: ${url}`);
    };

    // Se la web UI e' servita dal server stesso (currentOrigin valido, non Vite dev e non APK),
    // resta SEMPRE same-origin: dirottare verso un altro host/porta (:8000) verrebbe bloccato
    // dal CORS del backend e causerebbe "Failed to fetch" su Hub Modelli e tutte le API.
    if (currentOrigin) {
      setServerUrl(currentOrigin);
      localStorage.setItem('omnilocal_server_url', currentOrigin);
      try {
        const sameOriginOk = await probe(currentOrigin, 6500);
        if (sameOriginOk) {
          setServerOnline(true);
          fetchModels();
          scanSystemModels();
          onDiscovered?.();
          return sameOriginOk;
        }
      } catch {
        setServerOnline(false);
        return null;
      }
    }

    try {
      const fallbackCandidates = candidates.filter(u => u !== currentOrigin);
      const winner = await Promise.any((fallbackCandidates.length ? fallbackCandidates : candidates).map(url => probe(url)));
      if (winner) {
        setServerUrl(winner);
        localStorage.setItem('omnilocal_server_url', winner);
        setServerOnline(true);
        fetchModels();
        scanSystemModels();
        onDiscovered?.();
        return winner;
      }
    } catch {
      // Ultima istanza (solo app nativa su WiFi, es. Tailscale spento e IP
      // cambiato): scansione delle sottoreti private piu' comuni. Generica,
      // nessun indirizzo personale e' codificato.
      if (nativeApp) {
        try {
          const found = await scanLocalNetworkForServer(remembered.lan || lanCandidate);
          if (found) {
            setStatus(found.data);
            rememberLanFromStatus(found.data);
            setServerUrl(found.url);
            localStorage.setItem('omnilocal_server_url', found.url);
            setServerOnline(true);
            fetchModels();
            scanSystemModels();
            onDiscovered?.();
            return found.url;
          }
        } catch {}
      }
      setServerOnline(false);
    }
    return null;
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
        body: JSON.stringify({ model_id: modelId, model_path: modelPath }),
      });

      if (res.ok) {
        const data = await res.json();
        const loadedPath = data.model_path || modelId;
        const loadedFile = String(loadedPath).split(/[/\\]/).pop() || '';
        setSelectedModel(loadedPath);
        setSettings(prev => ({
          ...prev,
          llm_provider: 'local',
          ...(loadedFile ? { default_chat_model: loadedFile } : {}),
        }));
        setModelLoadingMessage(data.message || 'Inizializzazione VRAM in corso...');

        let attempts = 0;
        const interval = setInterval(async () => {
          attempts++;
          const elapsedSec = Math.round(attempts * 1.5);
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
                fetchStatus();
                fetchModels();
              } else if (st.status === 'error' || st.status === 'stopped') {
                clearInterval(interval);
                setIsLoadingModel(false);
                setModelLoadingMessage(st.status_message || 'Errore');
              } else {
                const baseMsg = st.status_message || 'Caricamento pesi VRAM...';
                setModelLoadingMessage(elapsedSec >= 15 ? `${baseMsg} (${elapsedSec}s)` : baseMsg);
              }
            }
          } catch (e) {
            console.error('Polling status error:', e);
          }

          if (attempts > 250) {
            clearInterval(interval);
            setIsLoadingModel(false);
            setModelLoadingMessage('Timeout attesa caricamento su GPU');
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

  const fetchProvidersStatus = async () => {
    try {
      const r = await fetch(getApi('/api/providers/status'));
      if (r.ok) {
        const d = await r.json();
        if (Array.isArray(d.presets) && d.presets.length) setProviderPresets(d.presets);
        if (Array.isArray(d.strata_instances)) setStrataInstances(d.strata_instances);
        if (Array.isArray(d.local_engines)) setLocalEngines(d.local_engines);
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
          base_url: prov === 'strata' ? settings.strata_url || undefined : settings.api_base_url,
          api_key: prov === 'strata' ? settings.strata_api_key || undefined : apiKeyDraft || settings.api_key || undefined,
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
    opts?: {
      model_id?: string;
      unload_gpu?: boolean;
      api_provider_preset?: string;
      api_base_url?: string;
      strata_url?: string;
    },
  ) => {
    try {
      const nextPreset = opts?.api_provider_preset ?? settings.api_provider_preset;
      const nextApiUrl = opts?.api_base_url ?? settings.api_base_url;
      const nextStrataUrl = opts?.strata_url ?? settings.strata_url;
      const res = await fetch(getApi('/api/providers/select'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          llm_provider: prov,
          model_id: opts?.model_id,
          api_provider_preset: nextPreset,
          api_base_url: nextApiUrl,
          api_key: apiKeyDraft || settings.api_key || undefined,
          strata_url: nextStrataUrl ?? undefined,
          strata_api_key: settings.strata_api_key ?? undefined,
          unload_gpu: Boolean(opts?.unload_gpu ?? prov !== 'local'),
        }),
      });
      if (res.ok) {
        const d = await res.json();
        const s = d.settings || {};
        setSettings(prev => ({
          ...prev,
          llm_provider: prov,
          api_provider_preset: s.api_provider_preset ?? nextPreset ?? prev.api_provider_preset,
          api_base_url: s.api_base_url ?? nextApiUrl ?? prev.api_base_url,
          strata_url: s.strata_url ?? nextStrataUrl ?? prev.strata_url,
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

  const handleUnloadGpuAll = async (includeExternal = true) => {
    try {
      await fetch(getApi(`/api/models/unload?include_external=${includeExternal ? 'true' : 'false'}`), { method: 'POST' });
      await new Promise(r => setTimeout(r, 450));
      fetchStatus();
      fetchModels();
    } catch {}
  };

  return {
    status,
    setStatus,
    serverOnline,
    setServerOnline,
    models,
    setModels,
    selectedModel,
    setSelectedModel,
    gpuTelemetry,
    activeModelInfo,
    isLoadingModel,
    modelLoadingMessage,
    deviceTarget,
    setDeviceTarget,
    clientDevice,
    setClientDevice,
    deviceModels,
    localModelFileInputRef,
    handleSelectLocalModelFile,
    getSelectedDeviceModel,
    phoneRam,
    serverGpuName,
    serverGpuVram,
    scannedModels,
    scanningModels,
    scanSystemModels,
    installingLlama,
    setInstallingLlama,
    installingMedia,
    setInstallingMedia,
    ggufCatalog,
    ggufDownload,
    setGgufDownload,
    fetchGgufCatalog,
    hostCaps,
    slashCommands,
    providerPresets,
    strataInstances,
    localEngines,
    apiKeyDraft,
    setApiKeyDraft,
    apiShowKey,
    setApiShowKey,
    providerModelsList,
    setProviderModelsList,
    testingProvider,
    providerTestMsg,
    setProviderTestMsg,
    fetchProvidersStatus,
    handleTestProvider,
    handleActivateProvider,
    handleUnloadGpuAll,
    fetchStatus,
    fetchModels,
    pickBestServerModelId,
    autoDetectServer,
    handleLoadModelToGpu,
    getEffectiveChatModel,
  };
}
