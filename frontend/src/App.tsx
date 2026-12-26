import { useCallback, useState, useEffect, useMemo, useRef } from 'react';
import { detectClientHardware } from './lib/webllm';
import { notifyCompletion } from './lib/notifications';
import { canOpenModelPicker, getNavBackTarget, isAppTab, validateTabNavigation } from './lib/navigation';
import { registerBackHandler, triggerAppBack } from './lib/backNavigation';
import { useBackGesture } from './hooks/useBackGesture';
import { VoiceLiveModal } from './components/VoiceLiveModal';
import type { StreamingTtsQueue } from './lib/ttsPlayer';
import type { AppTab, GlobalSettings } from './types';
import { copyTextUniversal } from './lib/clipboard';
import { useSettings } from './hooks/useSettings';
import { splitSettingsPatch } from './lib/settingsRegistry';
import { useMemories } from './hooks/useMemories';
import { useModels, DEFAULT_SLASH_COMMANDS } from './hooks/useModels';
import { useAuthGuard } from './hooks/useAuthGuard';
import { useMediaStudio } from './hooks/useMediaStudio';
import { useVoice } from './hooks/useVoice';
import { useChat } from './hooks/useChat';
import { useProjects } from './hooks/useProjects';
import { OfflineBanner } from './components/OfflineBanner';
import { ApkUpdateBanner } from './components/ApkUpdateBanner';
import { Sidebar } from './components/Sidebar';
import { HeaderBar } from './components/HeaderBar';
import { BottomNav } from './components/BottomNav';
import { SettingsModal } from './components/SettingsModal';
import { ModelPickerSheet } from './components/ModelPickerSheet';
import { SearchPaletteModal } from './components/SearchPaletteModal';
import { ChatView } from './views/ChatView';
import { AppsView } from './views/AppsView';
import { ModelHubView } from './views/ModelHubView';
import { MediaStudioView } from './views/MediaStudioView';
import { ProjectsView } from './views/ProjectsView';
import { AgentsView } from './views/AgentsView';
import { SettingsView } from './views/SettingsView';
import { PantryView } from './views/PantryView';
import { HealthView } from './views/HealthView';
import { DashboardView } from './views/DashboardView';
import { ProgramsView } from './views/ProgramsView';
import { ProFeatureGate } from './components/ProFeatureGate';
import { useI18n } from './lib/i18n';

export { DEFAULT_SLASH_COMMANDS };

export default function App() {
  const { lang } = useI18n();
  const [activeTab, setActiveTab] = useState<AppTab>('chat');
  const [navNotice, setNavNotice] = useState('');
  const [modelSheetOpen, setModelSheetOpen] = useState(false);
  const [searchPaletteOpen, setSearchPaletteOpen] = useState(false);
  const [autoOpenExpense, setAutoOpenExpense] = useState(false);
  const [autoOpenWebApp, setAutoOpenWebApp] = useState<any>(null);
  const [settingsInitialCategory, setSettingsInitialCategory] = useState<string>('tutto');
  const [agentUnreadCount, setAgentUnreadCount] = useState<number>(0);
  const notifiedAgentRunsRef = useRef<Set<string> | null>(null);
  const [convReadMap, setConvReadMap] = useState<Record<string, string>>(() => {
    try {
      const raw = localStorage.getItem('omnilocal_conv_read_ts');
      return raw ? JSON.parse(raw) : {};
    } catch {
      return {};
    }
  });
  const activeTabRef = useRef<AppTab>('chat');
  activeTabRef.current = activeTab;

  const navigateToTab = useCallback((target: unknown, fallback: AppTab = 'chat') => {
    const res = validateTabNavigation(target, fallback);
    setModelSheetOpen(false);
    if (res.ok) {
      setNavNotice('');
      if (res.tab !== activeTabRef.current) {
        try {
          window.history.pushState({ tab: res.tab }, '');
        } catch {
          /* ignore */
        }
      }
      setActiveTab(res.tab);
    } else {
      setNavNotice(res.message);
      setActiveTab(res.tab);
    }
  }, []);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  // Finestra staccata: ?detached=1&conv=<id> apre solo la chat in una finestra
  // separata (senza sidebar/header), cosi' le richieste di autorizzazione
  // restano sempre visibili e si puo' approvare/rifiutare subito.
  const detachedParams = new URLSearchParams(window.location.search);
  const isDetached = detachedParams.get('detached') === '1';
  const detachedConvId = isDetached ? detachedParams.get('conv') : null;
  const [agentsEditorRequest, setAgentsEditorRequest] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const settingsState = useSettings();
  const {
    settingsOpen,
    setSettingsOpen,
    serverUrl,
    setServerUrl,
    getApi,
    settings,
    setSettings,
    hasUnsavedChanges,
    saveError,
    discardUnsavedSettings,
    savingSettings,
    phoneFullAccess,
    setPhoneFullAccess,
    refreshPhoneAccess,
    getChatSettings,
    setChatOverride,
    clearChatOverrides,
    promoteDraftChatOverrides,
  } = settingsState;

  const diffusionScanRef = useRef<(list: any[]) => void>(() => {});
  const modelState = useModels({
    getApi,
    serverUrl,
    setServerUrl,
    settings,
    setSettings,
    refreshPhoneAccess,
    onDiffusionModelsScanned: list => diffusionScanRef.current(list),
  });
  const {
    status,
    serverOnline,
    models,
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
    handleLoadModelToGpu,
    getEffectiveChatModel,
  } = modelState;

  const authFailed = useAuthGuard(getApi);

  const mediaState = useMediaStudio(getApi, serverGpuName, setActiveTab);
  const {
    imageModels,
    selectedImageModel,
    setSelectedImageModel,
    mediaJob,
    fetchImageModels,
    fetchGallery,
    pollMediaStatus,
  } = mediaState;

  const memoryState = useMemories(getApi);
  const { fetchMemories } = memoryState;

  const voiceBridgeRef = useRef<{
    autoVoiceReply: boolean;
    chatTtsRef: React.MutableRefObject<StreamingTtsQueue | null>;
    setSpeakingMsgId: React.Dispatch<React.SetStateAction<string | null>>;
  }>({
    autoVoiceReply: false,
    chatTtsRef: { current: null },
    setSpeakingMsgId: () => {},
  });

  const chatState = useChat({
    getApi,
    settings,
    getChatSettings,
    onConversationCreated: promoteDraftChatOverrides,
    selectedModel,
    setSelectedModel,
    getEffectiveChatModel,
    deviceTarget,
    clientDevice,
    status,
    serverGpuName,
    setSidebarOpen,
    initialConversationId: detachedConvId,
    voiceBridgeRef,
    fetchStatus,
  });
  const {
    conversations,
    activeConvId,
    messages,
    inputText,
    setInputText,
    isStreaming,
    streamingContent,
    streamingReasoning,
    streamingTools,
    streamingStats,
    expandedTools,
    setExpandedTools,
    setWebSearchProgress,
    pendingApprovals,
    resolveApproval,
    showThinking,
    setShowThinking,
    editingTitleId,
    setEditingTitleId,
    editTitleValue,
    setEditTitleValue,
    slashManualOpen,
    setSlashManualOpen,
    slashActiveIdx,
    setSlashActiveIdx,
    chatInputRef,
    messagesEndRef,
    fetchConversations,
    loadConversation,
    handleNewChat,
    handleNewChatForPersona,
    handleDeleteConversation,
    handleSaveTitle,
    ensureActiveConversation,
    handleVoiceTurnComplete,
    handleSendMessage,
    queuedMessages,
    removeQueuedMessage,
    injectedNotes,
    btwOpen,
    setBtwOpen,
    btwMessages,
    btwStreamingContent,
    btwStreaming,
    sendBtwMessage,
    stopBtwStreaming,
    handleStopStreaming,
    handleRegenerate,
    handleEditMessage,
    handleDeleteMessage,
    handleExportChat,
  } = chatState;

  const effectiveChatSettings = getChatSettings(activeConvId);

  // Click su un agente (sidebar/Agenti): riprende la chat piu' recente gia'
  // esistente con quel persona (cosi' non perdi la cronologia precedente),
  // oppure ne crea una nuova solo se non ne esiste ancora nessuna.
  const handleOpenPersonaInChat = async (personaId: string) => {
    chatState.clearLastTurnAgentMeta();
    const personaSpec = (status?.personas || []).find(p => p.id === personaId);
    const labelClean = (personaSpec?.label || '').replace(/^[^\p{L}\p{N}]+/u, '').trim().toLowerCase();
    const mentionTag = `@${personaId.toLowerCase()}`;
    const existing = conversations.find(c => {
      if (!c?.id) return false;
      const ovPersona = getChatSettings(c.id).persona;
      if (ovPersona === personaId) return true;
      const titleLow = String(c.title || '').toLowerCase();
      if (titleLow.includes(mentionTag)) return true;
      if (labelClean && labelClean.length >= 4 && titleLow.includes(labelClean)) return true;
      return false;
    });
    if (existing) {
      await loadConversation(existing.id);
      setChatOverride(existing.id, { persona: personaId });
      setActiveTab('chat');
    } else if (messages.length === 0 && activeConvId) {
      setChatOverride(activeConvId, { persona: personaId });
      setActiveTab('chat');
    } else {
      const created = await handleNewChatForPersona(personaId, personaSpec?.label);
      setChatOverride(created?.id ?? null, { persona: personaId });
      setActiveTab('chat');
    }
    setTimeout(() => chatInputRef.current?.focus(), 80);
  };

  const handleEditProgramWithJarvis = async (prog: any) => {
    chatState.clearLastTurnAgentMeta();
    const progName = String(prog?.name || prog?.id || 'Programma').trim();
    const urlMatch = String(prog?.target_url || '').match(/\/apps\/([^/]+)/);
    const slug = urlMatch ? decodeURIComponent(urlMatch[1]) : String(prog?.target_tab || '').trim();
    const ctxTag = slug
      ? `@jarvis [App: ${progName} · slug=${slug}] `
      : `@jarvis [Programma: ${progName} · id=${String(prog?.id || '')}] `;
    if (messages.length === 0 && activeConvId) {
      setChatOverride(activeConvId, { persona: 'jarvis' });
      setActiveTab('chat');
    } else {
      const created = await handleNewChatForPersona('jarvis', `Modifica: ${progName}`);
      setChatOverride(created?.id ?? null, { persona: 'jarvis' });
      setActiveTab('chat');
    }
    setInputText(ctxTag);
    setTimeout(() => {
      const el = chatInputRef.current;
      if (el) {
        el.focus();
        el.setSelectionRange(ctxTag.length, ctxTag.length);
      }
    }, 90);
  };

  const voiceState = useVoice({
    getApi,
    settings,
    setInputText,
    chatInputRef,
    setWebSearchProgress,
  });
  const {
    voiceLiveOpen,
    setVoiceLiveOpen,
    isDictating,
    autoVoiceReply,
    speakingMsgId,
    setSpeakingMsgId,
    chatTtsRef,
    availableVoices,
    availableLanguages,
    fetchVoicesCatalog,
    handleToggleDictation,
    handleSpeakText,
    handleToggleAutoVoice,
  } = voiceState;

  const projectState = useProjects(serverUrl, {
    fetchConversations,
    loadConversation,
    setActiveTab,
    setInputText,
  });
  const { fetchProjects } = projectState;

  useEffect(() => {
    diffusionScanRef.current = mediaState.mergeScannedDiffusionModels;
  }, [mediaState.mergeScannedDiffusionModels]);

  useEffect(() => {
    voiceBridgeRef.current = { autoVoiceReply, chatTtsRef, setSpeakingMsgId };
  }, [autoVoiceReply, chatTtsRef, setSpeakingMsgId]);

  const fetchSettings = () =>
    settingsState.fetchSettings({
      setSelectedModel,
      setSelectedImageModel,
      setDeviceTarget,
    });

  const saveGlobalSettings = (newSettings: GlobalSettings) =>
    settingsState.saveGlobalSettings(newSettings, {
      selectedModel,
      selectedImageModel,
      deviceTarget,
      setSelectedModel,
      setSelectedImageModel,
      setDeviceTarget,
      onAfterSave: () => {
        setApiKeyDraft('');
        fetchStatus();
      },
    });

  const quickToggleSetting = (patch: Partial<GlobalSettings>) => {
    const { chatPatch, globalPatch } = splitSettingsPatch(patch);
    if (Object.keys(chatPatch).length > 0) {
      setChatOverride(activeConvId, chatPatch);
    }
    if (Object.keys(globalPatch).length > 0) {
      return settingsState.quickToggleSetting(globalPatch, {
        selectedModel,
        selectedImageModel,
        deviceTarget,
      });
    }
    return Promise.resolve();
  };

  // "Nuova chat" parte sempre con il profilo Predefinita, non con l'ultima
  // persona usata (es. Personal Trainer).
  const handleNewChatDefault = async () => {
    clearChatOverrides(null);
    const created = await handleNewChat();
    if ((settings.persona || 'default') !== 'default') {
      setChatOverride(created?.id ?? null, { persona: 'default' });
    }
  };

  const autoDetectServer = (manualTarget?: string) =>
    modelState.autoDetectServer(manualTarget, () => {
      fetchSettings();
      fetchImageModels();
      fetchGallery();
      fetchConversations();
    });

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

  const handleDetachChat = () => {
    try {
      const base = `${window.location.origin}${window.location.pathname}`;
      const params = new URLSearchParams({ detached: '1' });
      if (activeConvId) params.set('conv', activeConvId);
      const url = `${base}?${params.toString()}`;
      const win = window.open(
        url,
        'omnilocal_detached_chat',
        'popup=yes,width=620,height=920,resizable=yes,scrollbars=yes',
      );
      win?.focus();
    } catch {
      // popup bloccato dal browser: nessun problema, la chat resta nella finestra principale
    }
  };

  useEffect(() => {
    if (activeTab === 'projects') {
      fetchProjects(false);
    } else if (activeTab === 'settings') {
      fetchMemories();
    }
    // serverUrl nei deps: changing address re-fetches the projects list immediately
  }, [activeTab, serverUrl]);

  useEffect(() => {
    detectClientHardware().then(setClientDevice).catch(() => {});
    fetchStatus();
    fetchModels();
    fetchSettings();
    fetchMemories();
    fetchVoicesCatalog();
    fetchProvidersStatus();
    fetchConversations();
    fetchProjects(false);
    fetchImageModels();
    fetchGgufCatalog();
    fetchGallery();
    scanSystemModels();
    autoDetectServer();
    const interval = setInterval(fetchStatus, 8000);
    const onShortcut = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault();
        setSearchPaletteOpen(prev => {
          const next = !prev;
          if (next) void fetchProjects(false);
          return next;
        });
      }
    };
    window.addEventListener('keydown', onShortcut);
    return () => {
      clearInterval(interval);
      window.removeEventListener('keydown', onShortcut);
    };
  }, []);

  // Android Share Intent bridge: riceve foto/PDF di referti o export Samsung Health
  useEffect(() => {
    const processSharedPayload = async (rawPayload: any) => {
      try {
        const parsed = typeof rawPayload === 'string' ? JSON.parse(rawPayload) : rawPayload;
        const items: any[] = Array.isArray(parsed?.files) ? parsed.files : [];
        if (items.length === 0) return;

        const healthFiles: File[] = [];
        const chatFiles: File[] = [];
        for (const it of items) {
          const fname = String(it?.name || 'shared_file');
          const mime = String(it?.mime || 'application/octet-stream');
          let fileObj: File;
          if (it?.base64) {
            const bin = atob(String(it.base64));
            const bytes = new Uint8Array(bin.length);
            for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
            fileObj = new File([bytes], fname, { type: mime });
          } else {
            fileObj = new File([String(it?.textContent || '')], fname, { type: mime || 'text/plain' });
          }
          if (/\.(zip|csv)$/i.test(fname) && /(shealth|samsung|pedometer|sleep|heart|health)/i.test(fname)) {
            healthFiles.push(fileObj);
          } else {
            chatFiles.push(fileObj);
          }
        }

        for (const hf of healthFiles) {
          const fd = new FormData();
          fd.append('file', hf);
          await fetch(getApi('/api/integrations/health/import'), { method: 'POST', body: fd }).catch(() => {});
        }
        if (healthFiles.length > 0 && chatFiles.length === 0) {
          setActiveTab('settings');
          setTimeout(() => document.getElementById('sec-connessioni')?.scrollIntoView({ behavior: 'smooth' }), 120);
          return;
        }
        if (chatFiles.length > 0) {
          chatState.addAttachments(chatFiles);
          setActiveTab('chat');
          setTimeout(() => chatInputRef.current?.focus(), 100);
        }
      } catch {
        // ignore malformed payload
      }
    };

    const bridge = (window as any).OmniLocalDevice;
    if (bridge?.consumePendingShare) {
      try {
        const pending = bridge.consumePendingShare();
        if (pending) void processSharedPayload(pending);
      } catch {
        // ignore
      }
    }
    const onShared = (e: any) => {
      if (e?.detail) void processSharedPayload(e.detail);
    };
    window.addEventListener('omnilocal-shared-files', onShared);
    return () => window.removeEventListener('omnilocal-shared-files', onShared);
  }, [getApi]);

  // Auto-sync silenzioso Android Health Connect (intervallo configurabile, default 15 min)
  useEffect(() => {
    const bridge = (window as any).OmniLocalDevice;
    if (!bridge?.syncHealthConnect || !bridge?.checkHealthConnectStatus) return;

    let syncInFlight = false;
    const getIntervalMs = (): number => {
      try {
        const mins = Number(localStorage.getItem('omnilocal_hc_sync_minutes') || '15');
        if ([5, 15, 60, 360].includes(mins)) return mins * 60 * 1000;
      } catch {}
      return 15 * 60 * 1000;
    };

    const maybeTriggerSync = () => {
      if (syncInFlight) return;
      let enabled = true;
      let mins = 15;
      try {
        enabled = localStorage.getItem('omnilocal_hc_autosync') !== 'off';
        const rawM = Number(localStorage.getItem('omnilocal_hc_sync_minutes') || '15');
        if ([5, 15, 60, 360].includes(rawM)) mins = rawM;
      } catch {}
      try {
        if (bridge.configureBackgroundHealthSync) {
          const base = getApi('').replace(/\/+$/, '');
          const tok = localStorage.getItem('omnilocal_api_token') || '';
          bridge.configureBackgroundHealthSync(base, tok, enabled, Math.max(15, mins));
        }
      } catch {}
      if (!enabled) return;
      try {
        const lastTs = Number(localStorage.getItem('omnilocal_hc_last_autosync') || '0');
        if (Date.now() - lastTs < getIntervalMs()) return;
      } catch {
        return;
      }
      syncInFlight = true;
      try {
        bridge.checkHealthConnectStatus();
      } catch {
        syncInFlight = false;
      }
    };

    const onStatus = (e: any) => {
      if (!syncInFlight) return;
      const det = e?.detail || {};
      const granted = Boolean(det.hasPermissions || (det.grantedCount && det.grantedCount > 0));
      if (!granted) {
        syncInFlight = false;
        return;
      }
      try {
        localStorage.setItem('omnilocal_hc_last_autosync', String(Date.now()));
        bridge.syncHealthConnect(7);
      } catch {
        syncInFlight = false;
      }
    };
    const onData = async (e: any) => {
      if (!syncInFlight) return;
      syncInFlight = false;
      const records = Array.isArray(e?.detail?.records) ? e.detail.records : [];
      if (records.length === 0) return;
      try {
        await fetch(getApi('/api/integrations/health/sync'), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ source: 'health_connect', records }),
        });
      } catch {
        // silent background sync
      }
    };
    const onVisible = () => {
      if (document.visibilityState === 'visible') maybeTriggerSync();
    };

    window.addEventListener('omnilocal-hc-status', onStatus);
    window.addEventListener('omnilocal-hc-data', onData as EventListener);
    document.addEventListener('visibilitychange', onVisible);
    maybeTriggerSync();
    const timer = window.setInterval(maybeTriggerSync, 60 * 1000);
    return () => {
      window.clearInterval(timer);
      window.removeEventListener('omnilocal-hc-status', onStatus);
      window.removeEventListener('omnilocal-hc-data', onData as EventListener);
      document.removeEventListener('visibilitychange', onVisible);
    };
  }, [getApi]);

  useEffect(() => {
    const active = ['swapping_vram', 'downloading', 'loading_model', 'generating'].includes(mediaJob.status);
    if (!active) return;

    let cancelled = false;
    let timer: ReturnType<typeof setTimeout> | null = null;

    const scheduleNext = () => {
      if (cancelled) return;
      timer = setTimeout(async () => {
        if (cancelled) return;
        await pollMediaStatus();
        scheduleNext();
      }, 1500);
    };

    scheduleNext();
    return () => {
      cancelled = true;
      if (timer) clearTimeout(timer);
    };
  }, [mediaJob.status, mediaJob.job_id, getApi]);

  const pollAgentNotifications = useCallback(async () => {
    if (!serverOnline) return;
    try {
      const res = await fetch(getApi('/api/agents/notifications'));
      if (!res.ok) return;
      const data = await res.json();
      setAgentUnreadCount(Number(data?.total_unread || 0));
      const recentRuns: Array<{
        id: string;
        agent_name: string;
        status: string;
        trigger: string;
        finished_at: string;
        preview: string;
      }> = Array.isArray(data?.recent_runs) ? data.recent_runs : [];

      if (notifiedAgentRunsRef.current === null) {
        const seeded = new Set<string>();
        try {
          const saved = JSON.parse(localStorage.getItem('omnilocal_notified_agent_runs') || '[]');
          if (Array.isArray(saved)) saved.forEach((id: string) => seeded.add(String(id)));
        } catch {}
        // Al primo caricamento della sessione segna come gia' visti i run storici per evitare spam.
        recentRuns.forEach(r => seeded.add(r.id));
        notifiedAgentRunsRef.current = seeded;
        try {
          localStorage.setItem('omnilocal_notified_agent_runs', JSON.stringify(Array.from(seeded).slice(-100)));
        } catch {}
        return;
      }

      let changed = false;
      for (const r of recentRuns) {
        if (!notifiedAgentRunsRef.current.has(r.id)) {
          notifiedAgentRunsRef.current.add(r.id);
          changed = true;
          const title = `${r.agent_name} · ${r.status === 'ok' ? 'Report pronto' : 'Errore esecuzione'}`;
          const body = r.preview || 'Apri la chat dell’agente per leggere il report completo.';
          void notifyCompletion(title, body);
        }
      }
      if (changed) {
        try {
          localStorage.setItem(
            'omnilocal_notified_agent_runs',
            JSON.stringify(Array.from(notifiedAgentRunsRef.current).slice(-100)),
          );
        } catch {}
      }
    } catch {
      // silent background polling
    }
  }, [getApi, serverOnline]);

  useEffect(() => {
    if (!serverOnline) return;
    void pollAgentNotifications();
    const id = window.setInterval(() => {
      void pollAgentNotifications();
    }, 25000);
    return () => window.clearInterval(id);
  }, [pollAgentNotifications, serverOnline]);

  // Traccia lettura conversazioni principali (pallino non letto per nuove chat / digest in background)
  const convReadInitRef = useRef(false);
  useEffect(() => {
    if (!conversations.length) return;
    if (!convReadInitRef.current) {
      convReadInitRef.current = true;
      setConvReadMap(prev => {
        const next = { ...prev };
        let mutated = false;
        for (const c of conversations) {
          if (!next[c.id]) {
            next[c.id] = c.updated_at || new Date().toISOString();
            mutated = true;
          }
        }
        if (mutated) {
          try {
            localStorage.setItem('omnilocal_conv_read_ts', JSON.stringify(next));
          } catch {}
          return next;
        }
        return prev;
      });
    }
  }, [conversations]);

  useEffect(() => {
    if (!activeConvId) return;
    const conv = conversations.find(c => c.id === activeConvId);
    const ts = conv?.updated_at || new Date().toISOString();
    setConvReadMap(prev => {
      if (prev[activeConvId] && prev[activeConvId] >= ts) return prev;
      const next = { ...prev, [activeConvId]: ts };
      try {
        localStorage.setItem('omnilocal_conv_read_ts', JSON.stringify(next));
      } catch {}
      return next;
    });
  }, [activeConvId, conversations, messages.length]);

  const unreadConvIds = useMemo(() => {
    const s = new Set<string>();
    for (const c of conversations) {
      if (c.id === activeConvId) continue;
      const seenTs = convReadMap[c.id];
      if (seenTs && c.updated_at && c.updated_at > seenTs) {
        s.add(c.id);
      }
    }
    return s;
  }, [conversations, activeConvId, convReadMap]);

  useBackGesture({
    onRootLeftEdgeSwipe: useCallback(() => {
      setSidebarOpen(true);
    }, []),
  });

  // Auto-aggiornamento UI su Desktop (.exe / WebView2) e Browser:
  // rileva quando frontend/dist viene ricompilato (es. da Jarvis o da modifiche)
  // e ricarica automaticamente la pagina appena non c'e' streaming attivo.
  const isStreamingRef = useRef(false);
  isStreamingRef.current = isStreaming;
  useEffect(() => {
    const isNative = Boolean((window as any).Capacitor?.isNativePlatform?.());
    if (isNative) return;
    let initialHash: string | null = null;
    let disposed = false;
    const checkUiBuild = async () => {
      if (disposed || isStreamingRef.current) return;
      try {
        const res = await fetch(getApi('/api/version'), { cache: 'no-store' });
        if (!res.ok) return;
        const d = await res.json();
        const h = typeof d?.ui_hash === 'string' ? d.ui_hash : '';
        if (!h) return;
        if (initialHash === null) {
          initialHash = h;
          return;
        }
        if (h !== initialHash && !isStreamingRef.current) {
          try {
            if ('serviceWorker' in navigator) {
              const regs = await navigator.serviceWorker.getRegistrations();
              await Promise.all(regs.map(r => r.unregister()));
            }
            if ('caches' in window) {
              const keys = await caches.keys();
              await Promise.all(keys.map(k => caches.delete(k)));
            }
          } catch {}
          window.location.reload();
        }
      } catch {}
    };
    void checkUiBuild();
    const timer = window.setInterval(checkUiBuild, 12000);
    return () => {
      disposed = true;
      window.clearInterval(timer);
    };
  }, [getApi]);

  useEffect(() => {
    const unregisterBase = registerBackHandler(20, () => {
      if (searchPaletteOpen) {
        setSearchPaletteOpen(false);
        return true;
      }
      if (modelSheetOpen) {
        setModelSheetOpen(false);
        return true;
      }
      if (settingsOpen) {
        setSettingsOpen(false);
        return true;
      }
      if (voiceLiveOpen) {
        setVoiceLiveOpen(false);
        return true;
      }
      if (sidebarOpen) {
        setSidebarOpen(false);
        return true;
      }
      const parent = getNavBackTarget(activeTabRef.current);
      if (parent) {
        setActiveTab(parent);
        return true;
      }
      if (activeTabRef.current !== 'chat') {
        setActiveTab('chat');
        return true;
      }
      return false;
    });

    const onPopState = (ev: PopStateEvent) => {
      const next = (ev.state as any)?.tab;
      if (triggerAppBack()) return;
      setModelSheetOpen(false);
      if (isAppTab(next)) {
        setActiveTab(next);
      }
    };
    const onBackButton = (ev: Event) => {
      if (triggerAppBack()) {
        ev?.preventDefault?.();
      }
    };
    window.addEventListener('popstate', onPopState);
    document.addEventListener('backbutton', onBackButton);
    return () => {
      unregisterBase();
      window.removeEventListener('popstate', onPopState);
      document.removeEventListener('backbutton', onBackButton);
    };
  }, [searchPaletteOpen, modelSheetOpen, settingsOpen, voiceLiveOpen, sidebarOpen, setSettingsOpen, setVoiceLiveOpen]);

  useEffect(() => {
    if (activeTab === 'media') {
      fetchImageModels();
      fetchGallery();
      void pollMediaStatus();
    }
  }, [activeTab, getApi]);

  return (
    <div className={`flex h-[100dvh] w-screen overflow-hidden bg-[#FBFAF7] text-[#18181B] font-sans select-none relative${isDetached ? ' detached-window' : ''}`}>
      <ApkUpdateBanner />

      <Sidebar
        sidebarOpen={sidebarOpen}
        setSidebarOpen={setSidebarOpen}
        activeTab={activeTab}
        setActiveTab={navigateToTab}
        status={status}
        settings={settings}
        serverOnline={serverOnline}
        deviceTarget={deviceTarget}
        setDeviceTarget={setDeviceTarget}
        deviceModels={deviceModels}
        models={models}
        setSelectedModel={setSelectedModel}
        pickBestServerModelId={pickBestServerModelId}
        clientDevice={clientDevice}
        phoneRam={phoneRam}
        serverGpuName={serverGpuName}
        serverGpuVram={serverGpuVram}
        getApi={getApi}
        conversations={conversations}
        activeConvId={activeConvId}
        editingTitleId={editingTitleId}
        setEditingTitleId={setEditingTitleId}
        editTitleValue={editTitleValue}
        setEditTitleValue={setEditTitleValue}
        onNewChat={handleNewChatDefault}
        onLoadConversation={id => {
          void loadConversation(id);
          setActiveTab('chat');
          setSidebarOpen(false);
        }}
        onSaveTitle={handleSaveTitle}
        onDeleteConversation={handleDeleteConversation}
        onOpenPersonaInChat={handleOpenPersonaInChat}
        onOpenSettingsModal={() => setSettingsOpen(true)}
        onManagePersona={personaId => {
          navigateToTab('agents');
          setAgentsEditorRequest(personaId);
        }}
        onOpenExpenseTracker={() => {
          setAutoOpenExpense(true);
          navigateToTab('apps');
        }}
        onOpenWebApp={prog => {
          setAutoOpenWebApp(prog);
          navigateToTab('apps');
        }}
        onNavigationWarning={msg => setNavNotice(msg)}
        onOpenSearch={() => {
          void fetchProjects(false);
          setSearchPaletteOpen(true);
        }}
        onAddProject={() => {
          void fetchProjects(false);
          navigateToTab('projects');
          projectState.setConnectModalOpen(true);
        }}
        agentUnreadCount={agentUnreadCount}
        unreadConvIds={unreadConvIds}
      />

      <main className="flex-1 min-w-0 flex flex-col h-full overflow-hidden bg-[#FBFAF7] relative pb-14 md:pb-0">
        <HeaderBar
          activeTab={activeTab}
          setActiveTab={navigateToTab}
          setSidebarOpen={setSidebarOpen}
          setSettingsOpen={setSettingsOpen}
          settings={settings}
          status={status}
          strataInstances={strataInstances}
          selectedModel={selectedModel}
          models={models}
          deviceTarget={deviceTarget}
          isLoadingModel={isLoadingModel}
          modelLoadingMessage={modelLoadingMessage}
          activeModelInfo={activeModelInfo}
          gpuTelemetry={gpuTelemetry}
          onUnloadGpuAll={handleUnloadGpuAll}
          getApi={getApi}
          onOpenSearch={() => {
            void fetchProjects(false);
            setSearchPaletteOpen(true);
          }}
          onOpenConversation={async (convId: string) => {
            await loadConversation(convId);
            navigateToTab('chat');
            setTimeout(() => chatInputRef.current?.focus(), 120);
          }}
        />

        <OfflineBanner
          serverOnline={serverOnline}
          serverUrl={serverUrl}
          status={status}
          onAutoDetect={autoDetectServer}
          authFailed={authFailed}
          onOpenSettings={() => {
            setSettingsInitialCategory('connessione');
            navigateToTab('settings');
          }}
        />

        <SettingsModal
          settingsOpen={settingsOpen}
          setSettingsOpen={setSettingsOpen}
          activeConvId={activeConvId}
          chatSettings={effectiveChatSettings}
          globalSettings={settings}
          personas={status?.personas}
          serverUrl={serverUrl}
          onSaveChatOverrides={patch => setChatOverride(activeConvId, patch)}
          onResetChatOverrides={() => clearChatOverrides(activeConvId)}
          onOpenGlobalSettings={() => navigateToTab('settings')}
        />

        {navNotice && (
          <div className="mx-3 mt-2 rounded-xl border border-amber-300 bg-amber-50 px-3.5 py-2 text-xs text-amber-900 flex items-center justify-between gap-3">
            <span>{navNotice}</span>
            <div className="flex items-center gap-2 shrink-0">
              <button type="button" onClick={() => { setNavNotice(''); navigateToTab('chat'); }} className="font-semibold underline cursor-pointer">
                Torna a Chat
              </button>
              <button type="button" onClick={() => setNavNotice('')} className="text-amber-700 cursor-pointer" aria-label="Chiudi avviso">
                ✕
              </button>
            </div>
          </div>
        )}

        {activeTab === 'chat' && (
          <ChatView
            getApi={getApi}
            activeConvId={activeConvId}
            activeProjectName={conversations.find(c => c.id === activeConvId)?.project_name ?? null}
            onProjectLinked={() => { void fetchConversations(); }}
            onDetachChat={handleDetachChat}
            isDetached={isDetached}
            deviceTarget={deviceTarget}
            setDeviceTarget={setDeviceTarget}
            models={models}
            deviceModels={deviceModels}
            setSelectedModel={setSelectedModel}
            pickBestServerModelId={pickBestServerModelId}
            serverGpuName={serverGpuName}
            clientDevice={clientDevice}
            status={status}
            settings={effectiveChatSettings}
            quickToggleSetting={quickToggleSetting}
            messages={messages}
            isStreaming={isStreaming}
            streamingContent={streamingContent}
            streamingReasoning={streamingReasoning}
            streamingTools={streamingTools}
            streamingPlanSteps={chatState.streamingPlanSteps}
            streamingStats={streamingStats}
            streamingAgentMeta={chatState.streamingAgentMeta}
            lastTurnAgentMeta={chatState.lastTurnAgentMeta}
            onClearLastTurnAgentMeta={chatState.clearLastTurnAgentMeta}
            webSearchProgress={chatState.webSearchProgress}
            pendingApprovals={pendingApprovals}
            resolveApproval={resolveApproval}
            expandedTools={expandedTools}
            setExpandedTools={setExpandedTools}
            showThinking={showThinking}
            setShowThinking={setShowThinking}
            copiedId={copiedId}
            onCopy={copyToClipboard}
            speakingMsgId={speakingMsgId}
            onSpeakText={handleSpeakText}
            messagesEndRef={messagesEndRef}
            inputText={inputText}
            setInputText={setInputText}
            slashCommands={slashCommands}
            slashManualOpen={slashManualOpen}
            setSlashManualOpen={setSlashManualOpen}
            slashActiveIdx={slashActiveIdx}
            setSlashActiveIdx={setSlashActiveIdx}
            chatInputRef={chatInputRef}
            autoVoiceReply={autoVoiceReply}
            onToggleAutoVoice={handleToggleAutoVoice}
            isDictating={isDictating}
            onToggleDictation={handleToggleDictation}
            onOpenVoiceLive={() => setVoiceLiveOpen(true)}
            onSendMessage={handleSendMessage}
            queuedMessages={queuedMessages}
            onRemoveQueuedMessage={removeQueuedMessage}
            injectedNotes={injectedNotes}
            btwOpen={btwOpen}
            setBtwOpen={setBtwOpen}
            btwMessages={btwMessages}
            btwStreamingContent={btwStreamingContent}
            btwStreaming={btwStreaming}
            onSendBtw={sendBtwMessage}
            onStopBtw={stopBtwStreaming}
            onStopStreaming={handleStopStreaming}
            attachments={chatState.attachments}
            onAddFiles={chatState.addAttachments}
            onRemoveAttachment={chatState.removeAttachment}
            extensionClip={chatState.extensionClip}
            onAttachExtensionClip={chatState.attachExtensionClip}
            onDismissExtensionClip={chatState.dismissExtensionClip}
            onRegenerate={handleRegenerate}
            onEditMessage={handleEditMessage}
            onDeleteMessage={handleDeleteMessage}
            onExportChat={handleExportChat}
            routePreview={chatState.routePreview}
            pendingRouteConfirm={chatState.pendingRouteConfirm}
            routeBlockedNotice={chatState.routeBlockedNotice}
            onConfirmPendingRoute={chatState.confirmPendingRoute}
            onCancelPendingRoute={chatState.cancelPendingRoute}
            onDismissRouteBlockedNotice={chatState.dismissRouteBlockedNotice}
            modelBadgeLabel={(() => {
              const prov = settings.llm_provider || 'local';
              if (prov === 'strata') return 'Strata';
              if (prov === 'api') return (settings.api_provider_preset || 'API').replace(/^./, c => c.toUpperCase());
              const raw = (deviceTarget === 'device' ? deviceModels : models).find(m => m.id === selectedModel)?.name.split('(')[0].trim()
                || (status?.active_model && !status.active_model.startsWith('Nessuno') ? status.active_model.split(/[/\\]/).pop()?.replace(/\.gguf$/i, '') : '')
                || (lang === 'en' ? 'Model' : 'Modello');
              return raw.replace(/-00001-of-\d+$/i, '');
            })()}
            onOpenModelPicker={() => {
              if (canOpenModelPicker('chat')) setModelSheetOpen(true);
            }}
            onOpenAppearanceSettings={() => {
              setSettingsInitialCategory('aspetto');
              navigateToTab('settings');
            }}
          />
        )}

        {activeTab === 'apps' && (
          status?.pro && !status.pro.modules?.apps ? (
            <ProFeatureGate feature="apps" onBackToChat={() => navigateToTab('chat')} />
          ) : (
            <AppsView
              getApi={getApi}
              onOpenTab={navigateToTab}
              autoOpenExpense={autoOpenExpense}
              onAutoOpenConsumed={() => setAutoOpenExpense(false)}
              autoOpenWebApp={autoOpenWebApp}
              onAutoOpenWebAppConsumed={() => setAutoOpenWebApp(null)}
              onEditWithJarvis={prog => { void handleEditProgramWithJarvis(prog); }}
            />
          )
        )}

        {activeTab === 'media' && (
          status?.pro && !status.pro.modules?.media ? (
            <ProFeatureGate feature="media" onBackToChat={() => navigateToTab('chat')} />
          ) : (
            <MediaStudioView
            getApi={getApi}
            serverGpuName={serverGpuName}
            serverGpuVram={serverGpuVram}
            imageModels={imageModels}
            selectedImageModel={selectedImageModel}
            setSelectedImageModel={setSelectedImageModel}
            setMediaSteps={mediaState.setMediaSteps}
            setMediaGuidance={mediaState.setMediaGuidance}
            settings={settings}
            setSettings={setSettings}
            onSaveGlobalSettings={saveGlobalSettings}
            onFetchImageModels={fetchImageModels}
            imagePrompt={mediaState.imagePrompt}
            setImagePrompt={mediaState.setImagePrompt}
            aspectRatio={mediaState.aspectRatio}
            setAspectRatio={mediaState.setAspectRatio}
            mediaSteps={mediaState.mediaSteps}
            mediaGuidance={mediaState.mediaGuidance}
            mediaSeed={mediaState.mediaSeed}
            setMediaSeed={mediaState.setMediaSeed}
            mediaJob={mediaJob}
            setMediaJob={mediaState.setMediaJob}
            gallery={mediaState.gallery}
            selectedGalleryItem={mediaState.selectedGalleryItem}
            setSelectedGalleryItem={mediaState.setSelectedGalleryItem}
            showAdvancedMedia={mediaState.showAdvancedMedia}
            setShowAdvancedMedia={mediaState.setShowAdvancedMedia}
            loadingGallery={mediaState.loadingGallery}
            inputImage={mediaState.inputImage}
            inputImageName={mediaState.inputImageName}
            inputImageDenoise={mediaState.inputImageDenoise}
            setInputImageDenoise={mediaState.setInputImageDenoise}
            maskImage={mediaState.maskImage}
            maskImageName={mediaState.maskImageName}
            maskInputRef={mediaState.maskInputRef}
            onMaskUpload={mediaState.handleMaskUpload}
            onClearMaskImage={mediaState.clearMaskImage}
            isEnhancingPrompt={mediaState.isEnhancingPrompt}
            copiedError={mediaState.copiedError}
            setCopiedError={mediaState.setCopiedError}
            loras={mediaState.loras}
            selectedLora={mediaState.selectedLora}
            setSelectedLora={mediaState.setSelectedLora}
            loraScale={mediaState.loraScale}
            setLoraScale={mediaState.setLoraScale}
            fileInputRef={mediaState.fileInputRef}
            copiedId={copiedId}
            onCopy={copyToClipboard}
            onFetchGallery={fetchGallery}
            onImageUpload={mediaState.handleImageUpload}
            onClearInputImage={mediaState.clearInputImage}
            onApplyImageAsReference={mediaState.applyImageAsReference}
            onEnhancePrompt={mediaState.handleEnhancePrompt}
            onGenerateImage={mediaState.handleGenerateImage}
            onCancelMedia={mediaState.handleCancelMedia}
            onViewActiveJob={mediaState.handleViewActiveJob}
            busyNotice={mediaState.busyNotice}
            onDismissBusyNotice={() => mediaState.setBusyNotice(null)}
            requestError={mediaState.requestError}
            onDismissRequestError={() => mediaState.setRequestError(null)}
            onDeleteGalleryItem={mediaState.handleDeleteGalleryItem}
          />
          )
        )}

        {activeTab === 'projects' && (
          status?.pro && !status.pro.modules?.projects ? (
            <ProFeatureGate feature="projects" onBackToChat={() => navigateToTab('chat')} />
          ) : (
            <ProjectsView
            projects={projectState.projects}
            projectsLoading={projectState.projectsLoading}
            projectSearch={projectState.projectSearch}
            setProjectSearch={projectState.setProjectSearch}
            projectFilter={projectState.projectFilter}
            setProjectFilter={projectState.setProjectFilter}
            networkInfo={projectState.networkInfo}
            status={status}
            serverGpuName={serverGpuName}
            copiedId={copiedId}
            onCopy={copyToClipboard}
            onFetchProjects={fetchProjects}
            connectModalOpen={projectState.connectModalOpen}
            setConnectModalOpen={projectState.setConnectModalOpen}
            newProjectPath={projectState.newProjectPath}
            setNewProjectPath={projectState.setNewProjectPath}
            newProjectName={projectState.newProjectName}
            setNewProjectName={projectState.setNewProjectName}
            newProjectDevice={projectState.newProjectDevice}
            setNewProjectDevice={projectState.setNewProjectDevice}
            connectingProject={projectState.connectingProject}
            connectError={projectState.connectError}
            setConnectError={projectState.setConnectError}
            projectsError={projectState.projectsError}
            newProjectToken={projectState.newProjectToken}
            setNewProjectToken={projectState.setNewProjectToken}
            onOpenServerSettings={() => setActiveTab('settings')}
            onConnectProjectSubmit={projectState.handleConnectProjectSubmit}
            selectedProject={projectState.selectedProject}
            setSelectedProject={projectState.setSelectedProject}
            fileTree={projectState.fileTree}
            loadingTree={projectState.loadingTree}
            selectedFile={projectState.selectedFile}
            setSelectedFile={projectState.setSelectedFile}
            loadingFile={projectState.loadingFile}
            expandedFolders={projectState.expandedFolders}
            onToggleFolder={projectState.toggleFolder}
            onToggleFavorite={projectState.handleToggleFavorite}
            onDeleteProject={projectState.handleDeleteProject}
            onOpenProjectExplorer={projectState.handleOpenProjectExplorer}
            onSelectFile={projectState.handleSelectFile}
            onStartProjectChat={projectState.handleStartProjectChat}
            onDiscussFileWithAI={projectState.handleDiscussFileWithAI}
          />
          )
        )}

        {activeTab === 'agents' && (
          status?.pro && !status.pro.modules?.agents ? (
            <ProFeatureGate feature="agents" onBackToChat={() => navigateToTab('chat')} />
          ) : (
            <AgentsView
            getApi={getApi}
            personas={status?.personas}
            onRefreshPersonas={() => { void fetchStatus(); }}
            onOpenPersonaInChat={handleOpenPersonaInChat}
            onOpenConnections={() => {
              setActiveTab('settings');
              setTimeout(() => document.getElementById('sec-connessioni')?.scrollIntoView({ behavior: 'smooth' }), 80);
            }}
            editorRequestId={agentsEditorRequest}
            onEditorRequestHandled={() => setAgentsEditorRequest(null)}
            models={models}
            strataInstances={strataInstances}
            localEngines={localEngines}
            providerModelsList={providerModelsList}
            apiModelDefault={settings.api_model}
            apiProviderPreset={settings.api_provider_preset}
            onUnreadChange={() => { void pollAgentNotifications(); }}
          />
          )
        )}

        {activeTab === 'hub' && (
          <ModelHubView
            getApi={getApi}
            status={status}
            settings={settings}
            gpuTelemetry={gpuTelemetry}
            serverGpuName={serverGpuName}
            models={models}
            imageModels={imageModels}
            ggufCatalog={ggufCatalog}
            ggufDownload={ggufDownload}
            setGgufDownload={setGgufDownload}
            isLoadingModel={isLoadingModel}
            onFetchGgufCatalog={fetchGgufCatalog}
            onFetchModels={fetchModels}
            onLoadModelToGpu={handleLoadModelToGpu}
            onUnloadGpuAll={handleUnloadGpuAll}
            onOpenImageModelInStudio={(repoId, isTurbo) => {
              mediaState.fetchImageModels();
              setSelectedImageModel(repoId);
              if (isTurbo) {
                mediaState.setMediaSteps(4);
                mediaState.setMediaGuidance(1.0);
              }
              setActiveTab('media');
            }}
          />
        )}

        {activeTab === 'pantry' && (
          status?.pro && !status.pro.modules?.pantry ? (
            <ProFeatureGate feature="apps" onBackToChat={() => navigateToTab('chat')} />
          ) : (
            <PantryView getApi={getApi} />
          )
        )}

        {activeTab === 'health' && (
          status?.pro && !status.pro.modules?.integrations ? (
            <ProFeatureGate feature="integrations" onBackToChat={() => navigateToTab('chat')} />
          ) : (
            <HealthView getApi={getApi} />
          )
        )}

        {activeTab === 'dashboard' && (
          status?.pro && !status.pro.pro_available ? (
            <ProFeatureGate feature="apps" onBackToChat={() => navigateToTab('chat')} />
          ) : (
            <DashboardView getApi={getApi} />
          )
        )}

        {activeTab === 'programs' && (
          status?.pro && !status.pro.modules?.programs ? (
            <ProFeatureGate feature="apps" onBackToChat={() => navigateToTab('chat')} />
          ) : (
            <ProgramsView
              getApi={getApi}
              onOpenTab={navigateToTab}
              onEditWithJarvis={prog => { void handleEditProgramWithJarvis(prog); }}
            />
          )
        )}

        {!isAppTab(activeTab) && (
          <div className="flex-1 flex items-center justify-center p-6">
            <div className="rounded-2xl border border-[#E7E3DA] bg-white p-6 max-w-md text-center space-y-3">
              <p className="text-sm font-medium text-zinc-900">Destinazione sconosciuta</p>
              <p className="text-xs text-zinc-500">La vista richiesta non è disponibile. Ritorna alla chat principale.</p>
              <button type="button" onClick={() => navigateToTab('chat')} className="rounded-full bg-zinc-900 text-white px-4 py-2 text-xs font-medium cursor-pointer">
                Torna a Chat
              </button>
            </div>
          </div>
        )}

        {activeTab === 'settings' && (
          <SettingsView
            initialCategory={settingsInitialCategory}
            getApi={getApi}
            serverUrl={serverUrl}
            setServerUrl={setServerUrl}
            serverOnline={serverOnline}
            status={status}
            settings={settings}
            setSettings={setSettings}
            hasUnsavedChanges={hasUnsavedChanges}
            saveError={saveError}
            onDiscardUnsavedSettings={discardUnsavedSettings}
            savingSettings={savingSettings}
            onSaveGlobalSettings={saveGlobalSettings}
            onQuickToggleSetting={quickToggleSetting}
            onDownloadApk={handleDownloadApk}
            copiedId={copiedId}
            onCopy={copyToClipboard}
            clientDevice={clientDevice}
            serverGpuName={serverGpuName}
            serverGpuVram={serverGpuVram}
            deviceTarget={deviceTarget}
            setDeviceTarget={setDeviceTarget}
            phoneRam={phoneRam}
            gpuTelemetry={gpuTelemetry}
            activeModelInfo={activeModelInfo}
            models={models}
            selectedModel={selectedModel}
            setSelectedModel={setSelectedModel}
            isLoadingModel={isLoadingModel}
            deviceModels={deviceModels}
            localModelFileInputRef={localModelFileInputRef}
            onSelectLocalModelFile={handleSelectLocalModelFile}
            pickBestServerModelId={pickBestServerModelId}
            onFetchModels={fetchModels}
            onFetchStatus={fetchStatus}
            onAutoDetectServer={autoDetectServer}
            onLoadModelToGpu={handleLoadModelToGpu}
            onOpenModelHub={() => setActiveTab('hub')}
            imageModels={imageModels}
            selectedImageModel={selectedImageModel}
            setSelectedImageModel={setSelectedImageModel}
            setMediaSteps={mediaState.setMediaSteps}
            setMediaGuidance={mediaState.setMediaGuidance}
            scannedModels={scannedModels}
            scanningModels={scanningModels}
            onScanSystemModels={scanSystemModels}
            installingLlama={installingLlama}
            setInstallingLlama={setInstallingLlama}
            installingMedia={installingMedia}
            setInstallingMedia={setInstallingMedia}
            ggufCatalog={ggufCatalog}
            ggufDownload={ggufDownload}
            setGgufDownload={setGgufDownload}
            onFetchGgufCatalog={fetchGgufCatalog}
            hostCaps={hostCaps}
            phoneFullAccess={phoneFullAccess}
            setPhoneFullAccess={setPhoneFullAccess}
            strataInstances={strataInstances}
            localEngines={localEngines}
            providerPresets={providerPresets}
            apiKeyDraft={apiKeyDraft}
            setApiKeyDraft={setApiKeyDraft}
            apiShowKey={apiShowKey}
            setApiShowKey={setApiShowKey}
            providerModelsList={providerModelsList}
            testingProvider={testingProvider}
            providerTestMsg={providerTestMsg}
            setProviderTestMsg={setProviderTestMsg}
            onFetchProvidersStatus={fetchProvidersStatus}
            onTestProvider={handleTestProvider}
            onActivateProvider={handleActivateProvider}
            onUnloadGpuAll={handleUnloadGpuAll}
            availableVoices={availableVoices}
            availableLanguages={availableLanguages}
            onSpeakText={handleSpeakText}
            memories={memoryState.memories}
            memorySummaries={memoryState.memorySummaries}
            memoryFilter={memoryState.memoryFilter}
            setMemoryFilter={memoryState.setMemoryFilter}
            newMemoryText={memoryState.newMemoryText}
            setNewMemoryText={memoryState.setNewMemoryText}
            loadingMemories={memoryState.loadingMemories}
            vectorStatus={memoryState.vectorStatus}
            reindexingProjects={memoryState.reindexingProjects}
            onFetchMemories={fetchMemories}
            onReindexProjectsMemory={memoryState.handleReindexProjectsMemory}
            onAddMemory={memoryState.handleAddMemory}
            onDeleteMemory={memoryState.handleDeleteMemory}
            onClearMemories={memoryState.handleClearMemories}
          />
        )}
      </main>

      <VoiceLiveModal
        open={voiceLiveOpen}
        onClose={() => setVoiceLiveOpen(false)}
        apiBase={getApi}
        conversationId={activeConvId}
        ensureConversationId={ensureActiveConversation}
        selectedModel={getEffectiveChatModel()}
        webSearch={effectiveChatSettings.web_search === 'on'}
        agentMode={effectiveChatSettings.agent_mode !== 'off'}
        agentAccessLevel={effectiveChatSettings.agent_access_level || 'full'}
        reasoningEffort={effectiveChatSettings.reasoning_effort || 'medium'}
        persona={effectiveChatSettings.persona || 'default'}
        ttsVoice={effectiveChatSettings.tts_voice || 'edge:it-IT-IsabellaNeural'}
        onChangeTtsVoice={vid => quickToggleSetting({ tts_voice: vid })}
        voiceLanguage={effectiveChatSettings.voice_language || 'it'}
        onChangeVoiceLanguage={(lang, nextVoice, nextOmniSpk) => {
          quickToggleSetting({
            voice_language: lang,
            ...(nextVoice ? { tts_voice: nextVoice } : {}),
            ...(nextOmniSpk ? { omni_speaker: nextOmniSpk } : {}),
          });
        }}
        voiceEngine={'pipeline'} // Decisione definitiva 2026-12-14: Live = pipeline Qwen35+Qwen3-TTS (Omni rimosso dal percorso: non sta in VRAM con Strata)
        omniModel={effectiveChatSettings.omni_model || 'Qwen/Qwen2.5-Omni-3B'}
        omniSpeaker={effectiveChatSettings.omni_speaker || 'edge:it-IT-IsabellaNeural'}
        onChangeVoiceEngine={eng => quickToggleSetting({ voice_engine: eng })}
        onChangeOmniModel={mid => quickToggleSetting({ omni_model: mid })}
        onChangeOmniSpeaker={spk => quickToggleSetting({ omni_speaker: spk })}
        tailscaleDns={status?.tailscale_dns}
        onTurnComplete={handleVoiceTurnComplete}
      />

      {/* Fase 4 / OL-15: navigazione mobile a fondo schermo + Back hardware Android */}
      <ModelPickerSheet
        open={modelSheetOpen && canOpenModelPicker(activeTab)}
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
            await handleActivateProvider('local', { unload_gpu: false });
          }
          setSelectedModel(val);
          if (deviceTarget === 'server') handleLoadModelToGpu(val);
        }}
        onActivateProvider={handleActivateProvider}
        onSelectImageModel={id => {
          setSelectedImageModel(id);
          const found = imageModels.find(m => m.id === id);
          if (found) {
            mediaState.setMediaSteps(found.default_steps);
            mediaState.setMediaGuidance(found.default_guidance);
          }
        }}
        onOpenSettings={() => navigateToTab('settings')}
      />

      <SearchPaletteModal
        open={searchPaletteOpen}
        onClose={() => setSearchPaletteOpen(false)}
        conversations={conversations}
        projects={projectState.projects}
        onSelectResult={async item => {
          if (item.kind === 'destination' && item.tab) {
            navigateToTab(item.tab);
          } else if (item.kind === 'chat' && item.conversationId) {
            await loadConversation(item.conversationId);
            navigateToTab('chat');
            window.setTimeout(() => chatInputRef.current?.focus(), 80);
          } else if (item.kind === 'project' && item.projectId) {
            const proj = projectState.projects.find(p => p.id === item.projectId);
            if (proj) void projectState.handleOpenProjectExplorer(proj);
            navigateToTab('projects');
          }
        }}
      />

      <BottomNav
        activeTab={activeTab}
        setActiveTab={navigateToTab}
        agentUnreadCount={agentUnreadCount}
        chatUnreadCount={unreadConvIds.size}
        proAvailable={status?.pro ? status.pro.pro_available : true}
      />
    </div>
  );
}
