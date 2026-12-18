import { useState, useEffect, useRef } from 'react';
import { detectClientHardware } from './lib/webllm';
import { VoiceLiveModal } from './components/VoiceLiveModal';
import type { StreamingTtsQueue } from './lib/ttsPlayer';
import type { AppTab, GlobalSettings } from './types';
import { copyTextUniversal } from './lib/clipboard';
import { useSettings } from './hooks/useSettings';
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
import { ChatView } from './views/ChatView';
import { ModelHubView } from './views/ModelHubView';
import { MediaStudioView } from './views/MediaStudioView';
import { ProjectsView } from './views/ProjectsView';
import { AgentsView } from './views/AgentsView';
import { SettingsView } from './views/SettingsView';
import { PantryView } from './views/PantryView';
import { DashboardView } from './views/DashboardView';
import { ProgramsView } from './views/ProgramsView';

export { DEFAULT_SLASH_COMMANDS };

export default function App() {
  const [activeTab, setActiveTab] = useState<AppTab>('chat');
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
    savingSettings,
    phoneFullAccess,
    setPhoneFullAccess,
    refreshPhoneAccess,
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

  // Click su un agente (sidebar/Agenti): apre una chat NUOVA e vuota con lui
  // attivo (riusa la corrente solo se gia' vuota, per non riempire la
  // cronologia di chat vuote). Prima cambiava solo l'impostazione persona
  // restando nella chat gia' aperta.
  const handleOpenPersonaInChat = async (personaId: string) => {
    chatState.clearLastTurnAgentMeta();
    quickToggleSetting({ persona: personaId });
    if (messages.length === 0 && activeConvId) {
      setActiveTab('chat');
    } else {
      const label = (status?.personas || []).find(p => p.id === personaId)?.label;
      await handleNewChatForPersona(personaId, label);
      setActiveTab('chat');
    }
    setTimeout(() => chatInputRef.current?.focus(), 80);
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

  const quickToggleSetting = (patch: Partial<GlobalSettings>) =>
    settingsState.quickToggleSetting(patch, {
      selectedModel,
      selectedImageModel,
      deviceTarget,
    });

  // "Nuova chat" parte sempre con il profilo Predefinita, non con l'ultima
  // persona usata (es. Personal Trainer).
  const handleNewChatDefault = async () => {
    if ((settings.persona || 'default') !== 'default') {
      await quickToggleSetting({ persona: 'default' });
    }
    await handleNewChat();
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
    fetchImageModels();
    fetchGgufCatalog();
    fetchGallery();
    scanSystemModels();
    autoDetectServer();
    const interval = setInterval(fetchStatus, 8000);
    return () => clearInterval(interval);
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

  useEffect(() => {
    if (activeTab === 'media') {
      fetchImageModels();
      fetchGallery();
      void pollMediaStatus();
    }
  }, [activeTab, getApi]);

  return (
    <div className={`flex h-[100dvh] w-screen overflow-hidden bg-[#FBFAF7] text-[#18181B] font-sans select-none relative${isDetached ? ' detached-window' : ''}`}>
      <OfflineBanner
        serverOnline={serverOnline}
        serverUrl={serverUrl}
        status={status}
        onAutoDetect={autoDetectServer}
        authFailed={authFailed}
        onOpenSettings={() => setActiveTab('settings')}
      />
      <ApkUpdateBanner />

      <Sidebar
        sidebarOpen={sidebarOpen}
        setSidebarOpen={setSidebarOpen}
        activeTab={activeTab}
        setActiveTab={setActiveTab}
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
        onLoadConversation={loadConversation}
        onSaveTitle={handleSaveTitle}
        onDeleteConversation={handleDeleteConversation}
        onOpenPersonaInChat={handleOpenPersonaInChat}
        onOpenSettingsModal={() => setSettingsOpen(true)}
        onManagePersona={personaId => {
          setActiveTab('agents');
          setAgentsEditorRequest(personaId);
        }}
      />

      <main className="flex-1 min-w-0 flex flex-col h-full overflow-hidden bg-[#FBFAF7] relative pb-14 md:pb-0">
        <HeaderBar
          activeTab={activeTab}
          setActiveTab={setActiveTab}
          setSidebarOpen={setSidebarOpen}
          setSettingsOpen={setSettingsOpen}
          settings={settings}
          status={status}
          strataInstances={strataInstances}
          selectedImageModel={selectedImageModel}
          setSelectedImageModel={setSelectedImageModel}
          imageModels={imageModels}
          setMediaSteps={mediaState.setMediaSteps}
          setMediaGuidance={mediaState.setMediaGuidance}
          selectedModel={selectedModel}
          setSelectedModel={setSelectedModel}
          models={models}
          deviceModels={deviceModels}
          deviceTarget={deviceTarget}
          isLoadingModel={isLoadingModel}
          modelLoadingMessage={modelLoadingMessage}
          activeModelInfo={activeModelInfo}
          gpuTelemetry={gpuTelemetry}
          onActivateProvider={handleActivateProvider}
          onLoadModelToGpu={handleLoadModelToGpu}
          onUnloadGpuAll={handleUnloadGpuAll}
          getApi={getApi}
          onOpenConversation={async (convId: string) => {
            await loadConversation(convId);
            setActiveTab('chat');
            setTimeout(() => chatInputRef.current?.focus(), 120);
          }}
        />

        <SettingsModal
          settingsOpen={settingsOpen}
          setSettingsOpen={setSettingsOpen}
          serverUrl={serverUrl}
          setServerUrl={setServerUrl}
          settings={settings}
          setSettings={setSettings}
          models={models}
          selectedModel={selectedModel}
          setSelectedModel={setSelectedModel}
          imageModels={imageModels}
          selectedImageModel={selectedImageModel}
          setSelectedImageModel={setSelectedImageModel}
          setMediaSteps={mediaState.setMediaSteps}
          setMediaGuidance={mediaState.setMediaGuidance}
          deviceTarget={deviceTarget}
          setDeviceTarget={setDeviceTarget}
          serverGpuName={serverGpuName}
          serverGpuVram={serverGpuVram}
          clientDevice={clientDevice}
          scannedModels={scannedModels}
          scanningModels={scanningModels}
          onScanSystemModels={scanSystemModels}
          savingSettings={savingSettings}
          onSaveGlobalSettings={saveGlobalSettings}
          hostCaps={hostCaps}
          phoneFullAccess={phoneFullAccess}
          setPhoneFullAccess={setPhoneFullAccess}
        />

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
            settings={settings}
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
          />
        )}

        {activeTab === 'media' && (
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
        )}

        {activeTab === 'projects' && (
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
        )}

        {activeTab === 'agents' && (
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
          />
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

        {activeTab === 'pantry' && <PantryView getApi={getApi} />}

        {activeTab === 'dashboard' && <DashboardView getApi={getApi} />}

        {activeTab === 'programs' && <ProgramsView getApi={getApi} onOpenTab={setActiveTab} />}

        {activeTab === 'settings' && (
          <SettingsView
            getApi={getApi}
            serverUrl={serverUrl}
            setServerUrl={setServerUrl}
            serverOnline={serverOnline}
            status={status}
            settings={settings}
            setSettings={setSettings}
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
        voiceEngine={'pipeline'} // Decisione definitiva 2026-12-14: Live = pipeline Qwen35+Qwen3-TTS (Omni rimosso dal percorso: non sta in VRAM con Strata)
        omniModel={settings.omni_model || 'Qwen/Qwen2.5-Omni-3B'}
        omniSpeaker={settings.omni_speaker || 'edge:it-IT-IsabellaNeural'}
        onChangeVoiceEngine={eng => quickToggleSetting({ voice_engine: eng })}
        onChangeOmniModel={mid => quickToggleSetting({ omni_model: mid })}
        onChangeOmniSpeaker={spk => quickToggleSetting({ omni_speaker: spk })}
        tailscaleDns={status?.tailscale_dns}
        onTurnComplete={handleVoiceTurnComplete}
      />

      {/* Fase 4: navigazione mobile a fondo schermo (solo < md) */}
      <BottomNav activeTab={activeTab} setActiveTab={setActiveTab} />
    </div>
  );
}
