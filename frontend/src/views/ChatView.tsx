import React, { useCallback, useEffect, useRef, useState } from 'react';
import { ArrowDown, Bot, Lock, RefreshCw, ShieldAlert, Sparkles, Square, Terminal } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';
import type { AgentMeta, BackgroundTaskItem, ChatAttachmentItem, ExtensionClipItem, GlobalSettings, Message, ModelItem, PlanStepItem, ServerStatus, SlashCommandSpec, ToolEvent, VoiceStyleConfig } from '../types';
import type { ClientHardwareInfo } from '../lib/webllm';
import type { ChatRouteDecision } from '../lib/chatRouting';
import { getPersonaColorTheme } from '../lib/personaColors';
import { GeminiSparkle } from '../components/GeminiSparkle';
import { ToolTraceList } from '../components/ToolTraceList';
import { MessageBubble } from '../components/MessageBubble';
import { ChatComposer } from '../components/ChatComposer';
import { CordLoopBanner } from '../components/CordLoopBanner';
import { HomeHero } from '../components/HomeHero';
import { WorkspacePreviewDrawer } from '../components/WorkspacePreviewDrawer';
import { TaskPlanCard } from '../components/TaskPlanCard';
import { getHomeAppearance, type HomeAppearanceConfig } from '../lib/theme';
import { useI18n } from '../lib/i18n';

interface ChatViewProps {
  getApi?: (path: string) => string;
  activeConvId?: string | null;
  activeProjectName?: string | null;
  onProjectLinked?: () => void;
  onDetachChat?: () => void;
  isDetached?: boolean;
  deviceTarget: 'server' | 'device' | 'hybrid';
  setDeviceTarget: (t: 'server' | 'device' | 'hybrid') => void;
  models: ModelItem[];
  deviceModels: ModelItem[];
  setSelectedModel: (id: string) => void;
  pickBestServerModelId: (list: ModelItem[]) => string;
  serverGpuName: string;
  clientDevice: ClientHardwareInfo;
  status: ServerStatus | null;
  settings: GlobalSettings;
  quickToggleSetting: (patch: Partial<GlobalSettings>) => void;
  messages: Message[];
  isStreaming: boolean;
  streamingContent: string;
  streamingReasoning: string;
  streamingTools: ToolEvent[];
  streamingPlanSteps?: PlanStepItem[];
  streamingStats: { elapsedS: number; estTokens: number; tps: number } | null;
  streamingAgentMeta?: AgentMeta | null;
  lastTurnAgentMeta?: AgentMeta | null;
  onClearLastTurnAgentMeta?: () => void;
  webSearchProgress: string;
  pendingApprovals?: Array<{ call_id: string; tool: string; arguments: Record<string, any> }>;
  resolveApproval: (callId: string, approve: boolean, session?: boolean) => void;
  expandedTools: Record<string, boolean>;
  setExpandedTools: React.Dispatch<React.SetStateAction<Record<string, boolean>>>;
  showThinking: boolean;
  setShowThinking: (v: boolean) => void;
  copiedId: string | null;
  onCopy: (text: string, id: string) => void;
  speakingMsgId: string | null;
  onSpeakText: (msgId: string, text: string, voiceOverride?: string, voiceStyleOverride?: VoiceStyleConfig) => void;
  messagesEndRef: React.RefObject<HTMLDivElement | null>;
  inputText: string;
  setInputText: (v: string) => void;
  slashCommands: SlashCommandSpec[];
  slashManualOpen: boolean;
  setSlashManualOpen: React.Dispatch<React.SetStateAction<boolean>>;
  slashActiveIdx: number;
  setSlashActiveIdx: React.Dispatch<React.SetStateAction<number>>;
  chatInputRef: React.RefObject<HTMLTextAreaElement | null>;
  autoVoiceReply: boolean;
  onToggleAutoVoice: () => void;
  isDictating: boolean;
  onToggleDictation: () => void;
  onOpenVoiceLive: () => void;
  onSendMessage: (textToSend?: string) => void;
  queuedMessages?: Array<{ id: string; text: string; attachments: ChatAttachmentItem[] }>;
  onRemoveQueuedMessage?: (id: string) => void;
  injectedNotes?: Array<{ id: string; text: string; applied: boolean }>;
  btwOpen?: boolean;
  setBtwOpen?: (open: boolean) => void;
  btwMessages?: Message[];
  btwStreamingContent?: string;
  btwStreaming?: boolean;
  onSendBtw?: (text: string) => void;
  onStopBtw?: () => void;
  onStopStreaming: () => void;
  attachments?: ChatAttachmentItem[];
  onAddFiles?: (files: FileList | File[]) => void;
  onRemoveAttachment?: (id: string) => void;
  extensionClip?: ExtensionClipItem | null;
  onAttachExtensionClip?: () => void;
  onDismissExtensionClip?: () => void;
  onRegenerate: () => void;
  onEditMessage: (msg: Message) => void;
  onDeleteMessage: (msg: Message) => void;
  onExportChat: () => void;
  routePreview?: ChatRouteDecision | null;
  pendingRouteConfirm?: { decision: ChatRouteDecision } | null;
  routeBlockedNotice?: string | null;
  onConfirmPendingRoute?: () => void;
  onCancelPendingRoute?: () => void;
  onDismissRouteBlockedNotice?: () => void;
  modelBadgeLabel?: string;
  onOpenModelPicker?: () => void;
  onOpenAppearanceSettings?: () => void;
}

export function ChatView(props: ChatViewProps) {
  const {
    getApi,
    activeConvId,
    status,
    settings,
    quickToggleSetting,
    messages,
    isStreaming,
    streamingContent,
    streamingReasoning,
    streamingTools,
    streamingPlanSteps = [],
    streamingStats,
    streamingAgentMeta = null,
    lastTurnAgentMeta = null,
    onClearLastTurnAgentMeta,
    webSearchProgress,
    pendingApprovals = [],
    resolveApproval,
    expandedTools,
    setExpandedTools,
    showThinking,
    setShowThinking,
    copiedId,
    onCopy,
    speakingMsgId,
    onSpeakText,
    messagesEndRef,
    inputText,
    setInputText,
    slashCommands,
    slashManualOpen,
    setSlashManualOpen,
    slashActiveIdx,
    setSlashActiveIdx,
    chatInputRef,
    autoVoiceReply,
    onToggleAutoVoice,
    isDictating,
    onToggleDictation,
    onOpenVoiceLive,
    onSendMessage,
    queuedMessages,
    onRemoveQueuedMessage,
    injectedNotes,
    btwOpen,
    setBtwOpen,
    btwMessages,
    btwStreamingContent,
    btwStreaming,
    onSendBtw,
    onStopBtw,
    onStopStreaming,
    attachments,
    onAddFiles,
    onRemoveAttachment,
    extensionClip,
    onAttachExtensionClip,
    onDismissExtensionClip,
    onRegenerate,
    onEditMessage,
    onDeleteMessage,
    onExportChat,
    routePreview,
    pendingRouteConfirm,
    routeBlockedNotice,
    onConfirmPendingRoute,
    onCancelPendingRoute,
    onDismissRouteBlockedNotice,
    modelBadgeLabel,
    onOpenModelPicker,
    onOpenAppearanceSettings,
  } = props;

  const { L } = useI18n();
  const [homeCfg, setHomeCfg] = useState<HomeAppearanceConfig>(() => getHomeAppearance());
  const [previewOpen, setPreviewOpen] = useState(false);
  const [previewPath, setPreviewPath] = useState<string | null>(null);

  // --- Scroll intelligente: segue il fondo solo se l'utente è già in fondo ---
  const feedRef = useRef<HTMLDivElement | null>(null);
  const stickToBottomRef = useRef(true);
  const lastUserMsgIdRef = useRef<string | null>(null);
  const [showJumpToBottom, setShowJumpToBottom] = useState(false);

  const handleFeedScroll = useCallback(() => {
    const el = feedRef.current;
    if (!el) return;
    const nearBottom = el.scrollHeight - el.scrollTop - el.clientHeight <= 64;
    stickToBottomRef.current = nearBottom;
    setShowJumpToBottom(!nearBottom);
  }, []);

  const jumpToBottom = useCallback((smooth = true) => {
    const el = feedRef.current;
    if (!el) return;
    stickToBottomRef.current = true;
    setShowJumpToBottom(false);
    el.scrollTo({ top: el.scrollHeight, behavior: smooth ? 'smooth' : 'auto' });
  }, []);

  useEffect(() => {
    // Cambio conversazione: riparti dal fondo, senza animazione.
    stickToBottomRef.current = true;
    lastUserMsgIdRef.current = null;
    setShowJumpToBottom(false);
    const timer = window.setTimeout(() => jumpToBottom(false), 60);
    return () => window.clearTimeout(timer);
  }, [activeConvId, jumpToBottom]);

  useEffect(() => {
    const el = feedRef.current;
    if (!el) return;
    const lastMsg = messages[messages.length - 1];
    const isNewUserMsg = lastMsg?.role === 'user' && lastMsg.id !== lastUserMsgIdRef.current;
    if (isNewUserMsg) {
      lastUserMsgIdRef.current = lastMsg.id;
      stickToBottomRef.current = true;
      setShowJumpToBottom(false);
    }
    // Se l'utente ha risalito la chat non lo trasciniamo giù mentre il modello pensa.
    if (!stickToBottomRef.current) return;
    // Scroll istantaneo (non smooth): evita l'effetto "corsa" durante lo streaming.
    const raf = window.requestAnimationFrame(() => {
      const node = feedRef.current;
      if (!node) return;
      node.scrollTop = node.scrollHeight;
    });
    return () => window.cancelAnimationFrame(raf);
  }, [messages, isStreaming, streamingContent, streamingReasoning, streamingTools, streamingPlanSteps]);

  const [bgTasks, setBgTasks] = useState<BackgroundTaskItem[]>([]);

  const openPreview = (path: string) => {
    setPreviewPath(path);
    setPreviewOpen(true);
  };

  const refreshBgTasks = useCallback(async () => {
    if (!getApi) return;
    try {
      const res = await fetch(getApi('/api/agent/tasks'));
      if (!res.ok) return;
      const data = await res.json();
      setBgTasks((data.tasks || []).filter((t: BackgroundTaskItem) => t.running));
    } catch {
      // ignora errori di rete transitori
    }
  }, [getApi]);

  useEffect(() => {
    const t = window.setTimeout(() => {
      void refreshBgTasks();
    }, 0);
    const intervalMs = isStreaming || bgTasks.length > 0 ? 3500 : 12000;
    const timer = window.setInterval(() => {
      void refreshBgTasks();
    }, intervalMs);
    return () => {
      window.clearTimeout(t);
      window.clearInterval(timer);
    };
  }, [refreshBgTasks, isStreaming, bgTasks.length]);

  const killBgTask = async (taskId: string) => {
    if (!getApi) return;
    try {
      await fetch(getApi(`/api/agent/tasks/${encodeURIComponent(taskId)}/kill`), { method: 'POST' });
      await refreshBgTasks();
    } catch {
      // ignora
    }
  };

  // Colore dell'agente anche mentre sta rispondendo in streaming.
  const streamAgent = streamingAgentMeta && streamingAgentMeta.persona_id !== 'default' ? streamingAgentMeta : null;
  const streamAgentTheme = streamAgent ? getPersonaColorTheme(streamAgent.color) : null;

  return (
    <div className="flex-1 min-h-0 flex flex-col overflow-hidden bg-[#FBFAF7]">
      <CordLoopBanner
        getApi={getApi}
        isStreaming={isStreaming}
        hasLoopInChat={messages.some(m =>
          m.content.includes('/loop') || m.content.includes('Loop Supervisionato') || m.content.includes('Cord.md'),
        )}
      />

      {bgTasks.length > 0 && (
        <div className="px-3 sm:px-6 pb-1 shrink-0">
          <div className="max-w-3xl mx-auto flex flex-wrap items-center gap-1.5">
            {bgTasks.map(task => (
              <div
                key={task.task_id}
                className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white border border-[#ECE9E2] shadow-2xs text-[11px] text-zinc-800"
                title={task.command}
              >
                <span className="h-1.5 w-1.5 rounded-full bg-emerald-500 animate-pulse" />
                <Terminal className="h-3 w-3 text-blue-600" />
                <span className="font-mono font-semibold">{task.task_id}</span>
                <span className="truncate max-w-[180px] text-zinc-500 font-mono">{task.command}</span>
                <button
                  type="button"
                  onClick={() => void killBgTask(task.task_id)}
                  className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded-full bg-red-50 text-red-700 hover:bg-red-100 text-[10px] font-medium cursor-pointer"
                  title="Ferma processo in background"
                >
                  <Square className="h-2.5 w-2.5" />
                  Stop
                </button>
              </div>
            ))}
          </div>
        </div>
      )}

      {/* FEED MESSAGGI GEMINI */}
      <div className="relative flex-1 min-h-0 flex flex-col">
      <div
        ref={feedRef}
        onScroll={handleFeedScroll}
        className="flex-1 overflow-y-auto overflow-x-hidden px-3 sm:px-6 py-4 space-y-6 flex flex-col"
      >
        {messages.length === 0 && !isStreaming && (
          <div className="ol-empty-hero flex flex-col items-start sm:items-center justify-center my-auto max-w-3xl mx-auto w-full py-4 sm:py-6 px-2 space-y-5">
            <HomeHero
              onOpenAppearanceSettings={onOpenAppearanceSettings}
              onConfigChange={setHomeCfg}
            />

            {homeCfg.showSuggestions && (
              <div className="flex flex-wrap items-center justify-center gap-2 w-full">
                {[
                  { label: L('Audit Rete', 'Network Audit'), sub: '/audit', cmd: '/audit' },
                  { label: L('Stato PC', 'PC Status'), sub: '/sys', cmd: '/sys' },
                  { label: L('Codice progetto', 'Project Code'), sub: '/coder', cmd: L('/coder Verifica lo stato del progetto', '/coder Check the project status') },
                  { label: L('Multi-Agente', 'Multi-Agent'), sub: '/team', cmd: L('/team Analizza sistema e sicurezza della rete', '/team Analyze system and network security') },
                ].map(card => (
                  <button
                    key={card.label}
                    type="button"
                    onClick={() => onSendMessage(card.cmd)}
                    className="inline-flex items-center gap-2 px-4 py-2 min-h-[42px] rounded-full bg-white hover:bg-[#F3F1EA] active:scale-98 border border-[#ECE9E2] shadow-2xs transition-all cursor-pointer"
                  >
                    <span className="text-xs font-medium text-zinc-900">{card.label}</span>
                    <span className="text-[11px] text-[var(--ol-accent)] font-mono">{card.sub}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        )}

        {messages.map((msg, idx) => (
          <MessageBubble
            key={msg.id}
            msg={msg}
            settings={settings}
            showThinking={showThinking}
            setShowThinking={setShowThinking}
            expandedTools={expandedTools}
            setExpandedTools={setExpandedTools}
            copiedId={copiedId}
            onCopy={onCopy}
            speakingMsgId={speakingMsgId}
            onSpeakText={onSpeakText}
            getApi={getApi}
            onPreviewPath={openPreview}
            canRegenerate={msg.role === 'assistant' && idx === messages.length - 1 && !isStreaming}
            onRegenerate={onRegenerate}
            onEdit={msg.role === 'user' ? () => onEditMessage(msg) : undefined}
            onDelete={() => onDeleteMessage(msg)}
          />
        ))}

        {isStreaming && (
          <div className="max-w-3xl mx-auto w-full flex items-start gap-3 sm:gap-4 text-[15px] text-zinc-900">
            <div className={`pt-1 hidden sm:flex shrink-0 items-center justify-center ${streamAgentTheme ? `h-8 w-8 rounded-full overflow-hidden ${streamAgentTheme.avatar}` : ''}`}>
              {streamAgent ? (
                streamAgent.avatar_url ? (
                  <img src={streamAgent.avatar_url} alt={streamAgent.label} className="h-full w-full object-cover" />
                ) : (
                  <Bot className="h-4 w-4" />
                )
              ) : (
                <GeminiSparkle spinning size="md" />
              )}
            </div>
            <div className={`flex-1 min-w-0 ${streamAgentTheme ? `${streamAgentTheme.bubble} shadow-2xs` : ''}`}>
              {streamingAgentMeta && streamingAgentMeta.persona_id !== 'default' && (() => {
                const stTheme = getPersonaColorTheme(streamingAgentMeta.color);
                return (
                  <div className="mb-2 flex items-center gap-1.5 flex-wrap">
                    <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold ${stTheme.badge}`}>
                      {streamingAgentMeta.avatar_url ? (
                        <img src={streamingAgentMeta.avatar_url} alt={streamingAgentMeta.label} className="h-4 w-4 rounded-full object-cover shrink-0" />
                      ) : (
                        <span className={`h-1.5 w-1.5 rounded-full ${stTheme.swatch}`} />
                      )}
                      {streamingAgentMeta.local_only ? <Lock className="h-3 w-3 shrink-0" /> : <Sparkles className="h-3 w-3 shrink-0" />}
                      <span>{streamingAgentMeta.label}</span>
                    </span>
                    {streamingAgentMeta.handoff && (
                      <span className="text-[10.5px] text-zinc-500">
                        instradamento automatico{streamingAgentMeta.handoff_reason ? ` · ${streamingAgentMeta.handoff_reason}` : ''}
                      </span>
                    )}
                  </div>
                );
              })()}
              {webSearchProgress && (
                <div className="mb-3 rounded-full bg-white border border-[#ECE9E2] shadow-2xs px-3.5 py-1.5 text-xs text-blue-700 inline-flex items-center gap-2">
                  <RefreshCw className="h-3.5 w-3.5 animate-spin text-blue-600 shrink-0" />
                  <span className="text-[11px] font-medium">{webSearchProgress}</span>
                </div>
              )}

              {streamingPlanSteps.length > 0 && (
                <TaskPlanCard
                  steps={streamingPlanSteps}
                  isStreaming={isStreaming}
                  durationS={streamingStats?.elapsedS}
                />
              )}

              <ToolTraceList
                events={streamingTools}
                prefix="stream"
                expandedTools={expandedTools}
                setExpandedTools={setExpandedTools}
                getApi={getApi}
                onPreviewPath={openPreview}
              />

              {pendingApprovals.length > 0 && (
                <div className="mb-3 rounded-2xl border border-amber-400/70 bg-amber-50 p-3 space-y-2.5 shadow-2xs">
                  <div className="flex items-center gap-1.5 text-[11.5px] font-semibold text-amber-900">
                    <ShieldAlert className="h-3.5 w-3.5" />
                    <span>Autorizzazione richiesta</span>
                  </div>
                  {pendingApprovals.map(ap => (
                    <div key={ap.call_id} className="space-y-1.5">
                      <div className="text-[11.5px] text-amber-900">
                        L&apos;agente vuole eseguire <span className="font-mono font-semibold">{ap.tool}</span>
                      </div>
                      <pre className="max-h-28 overflow-auto rounded-lg bg-white/80 border border-amber-300/70 p-2 text-[10.5px] font-mono text-zinc-700 whitespace-pre-wrap break-all">
                        {JSON.stringify(ap.arguments, null, 2)}
                      </pre>
                      <div className="flex items-center gap-2 flex-wrap">
                        <button
                          type="button"
                          onClick={() => void resolveApproval(ap.call_id, true)}
                          className="px-2.5 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-[10.5px] font-semibold cursor-pointer"
                        >
                          Approva
                        </button>
                        {ap.tool !== 'computer_action' && (
                          <button
                            type="button"
                            onClick={() => void resolveApproval(ap.call_id, true, true)}
                            className="px-2.5 py-1.5 rounded-lg bg-white border border-emerald-600/40 text-emerald-800 hover:bg-emerald-600/10 text-[10.5px] font-semibold cursor-pointer"
                          >
                            Approva per questa sessione
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => void resolveApproval(ap.call_id, false)}
                          className="px-2.5 py-1.5 rounded-lg bg-white border border-red-500/40 text-red-700 hover:bg-red-500/10 text-[10.5px] font-semibold cursor-pointer"
                        >
                          Rifiuta
                        </button>
                      </div>
                    </div>
                  ))}
                  <p className="text-[10px] text-amber-800/80">
                    Senza risposta entro 10 minuti l&apos;azione viene annullata automaticamente.
                  </p>
                </div>
              )}

              {settings.reasoning_effort !== 'off' && streamingReasoning && (
                <div className="mb-3 rounded-2xl bg-white border border-[#ECE9E2] overflow-hidden text-xs shadow-2xs">
                  <button
                    type="button"
                    onClick={() => setShowThinking(!showThinking)}
                    className="w-full flex items-center gap-2 px-3.5 py-2 font-medium text-[12px] text-zinc-700 cursor-pointer"
                    title={showThinking ? 'Nascondi il pensiero' : 'Mostra il pensiero in tempo reale'}
                  >
                    <GeminiSparkle spinning size="sm" />
                    Sto ragionando...
                    <span className="flex-1" />
                    <span className="text-[10px] text-zinc-400">{showThinking ? 'Nascondi' : 'Mostra'}</span>
                  </button>
                  {showThinking && (
                    <div className="px-3.5 pb-3 text-zinc-600 text-[12px] leading-relaxed border-t border-[#ECE9E2] whitespace-pre-wrap font-mono max-h-64 overflow-y-auto overscroll-contain">
                      {streamingReasoning}
                    </div>
                  )}
                </div>
              )}

              <div className="prose prose-zinc max-w-none break-words [overflow-wrap:anywhere] text-[15px] leading-7 text-zinc-900 select-text">
                <ReactMarkdown remarkPlugins={[remarkGfm, [remarkMath, { singleDollarTextMath: false }]]} rehypePlugins={[rehypeKatex]}>
                  {streamingContent}
                </ReactMarkdown>
              </div>

              <div className="mt-2.5 flex items-center gap-2 text-[11px] font-mono tabular-nums text-zinc-500">
                <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-white border border-[#ECE9E2] text-zinc-700 shadow-2xs">
                  <span className="h-1.5 w-1.5 rounded-full bg-blue-600 animate-pulse" aria-hidden="true" />
                  {streamingStats ? (
                    <span>
                      ⚡ {streamingStats.tps} tok/s • {streamingStats.elapsedS}s • ~{streamingStats.estTokens} tok
                    </span>
                  ) : (
                    <span>Sto pensando...</span>
                  )}
                </span>
              </div>
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>
      {showJumpToBottom && (
        <button
          type="button"
          onClick={() => jumpToBottom(true)}
          className="absolute bottom-3 left-1/2 -translate-x-1/2 z-20 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-white/95 backdrop-blur border border-[#E7E3DA] shadow-md text-[11.5px] font-medium text-zinc-800 hover:bg-[#F3F1EA] transition-colors cursor-pointer"
          title="Torna in fondo alla chat"
        >
          <ArrowDown className={`h-3.5 w-3.5 text-emerald-600 ${isStreaming ? 'animate-bounce' : ''}`} />
          <span>{isStreaming ? 'Nuovi contenuti · Vai in fondo' : 'Vai in fondo'}</span>
        </button>
      )}
      </div>

      <ChatComposer
        inputText={inputText}
        setInputText={setInputText}
        slashCommands={slashCommands}
        slashManualOpen={slashManualOpen}
        setSlashManualOpen={setSlashManualOpen}
        slashActiveIdx={slashActiveIdx}
        setSlashActiveIdx={setSlashActiveIdx}
        chatInputRef={chatInputRef}
        settings={settings}
        status={status}
        quickToggleSetting={quickToggleSetting}
        lastTurnAgentMeta={lastTurnAgentMeta}
        onClearLastTurnAgentMeta={onClearLastTurnAgentMeta}
        autoVoiceReply={autoVoiceReply}
        onToggleAutoVoice={onToggleAutoVoice}
        isDictating={isDictating}
        onToggleDictation={onToggleDictation}
        onOpenVoiceLive={onOpenVoiceLive}
        isStreaming={isStreaming}
        onSendMessage={onSendMessage}
        queuedMessages={queuedMessages}
        onRemoveQueuedMessage={onRemoveQueuedMessage}
        injectedNotes={injectedNotes}
        btwOpen={btwOpen}
        setBtwOpen={setBtwOpen}
        btwMessages={btwMessages}
        btwStreamingContent={btwStreamingContent}
        btwStreaming={btwStreaming}
        onSendBtw={onSendBtw}
        onStopBtw={onStopBtw}
        onStopStreaming={onStopStreaming}
        attachments={attachments}
        onAddFiles={onAddFiles}
        onRemoveAttachment={onRemoveAttachment}
        extensionClip={extensionClip}
        onAttachExtensionClip={onAttachExtensionClip}
        onDismissExtensionClip={onDismissExtensionClip}
        onExportChat={onExportChat}
        canExportChat={messages.length > 0}
        routePreview={routePreview}
        pendingRouteConfirm={pendingRouteConfirm}
        routeBlockedNotice={routeBlockedNotice}
        onConfirmPendingRoute={onConfirmPendingRoute}
        onCancelPendingRoute={onCancelPendingRoute}
        onDismissRouteBlockedNotice={onDismissRouteBlockedNotice}
        modelBadgeLabel={modelBadgeLabel}
        onOpenModelPicker={onOpenModelPicker}
      />

      <WorkspacePreviewDrawer
        open={previewOpen}
        targetPath={previewPath}
        getApi={getApi}
        onSelectPath={p => setPreviewPath(p)}
        onClose={() => setPreviewOpen(false)}
      />
    </div>
  );
}
