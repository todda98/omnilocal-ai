import React, { useCallback, useEffect, useState } from 'react';
import { Lock, CheckCircle2, Circle, Eye, FolderGit2, ListChecks, RefreshCw, Server, ShieldAlert, Smartphone, Sparkles, Square, Terminal, XCircle } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';
import type { AgentMeta, BackgroundTaskItem, ChatAttachmentItem, ExtensionClipItem, GlobalSettings, Message, ModelItem, PlanStepItem, ServerStatus, SlashCommandSpec, ToolEvent, VoiceStyleConfig } from '../types';
import type { ClientHardwareInfo } from '../lib/webllm';
import { getPersonaColorTheme } from '../lib/personaColors';
import { GeminiSparkle } from '../components/GeminiSparkle';
import { ToolTraceList } from '../components/ToolTraceList';
import { MessageBubble } from '../components/MessageBubble';
import { ChatComposer } from '../components/ChatComposer';
import { CordLoopBanner } from '../components/CordLoopBanner';
import { WorkspacePreviewDrawer } from '../components/WorkspacePreviewDrawer';

interface ChatViewProps {
  getApi?: (path: string) => string;
  activeConvId?: string | null;
  activeProjectName?: string | null;
  onProjectLinked?: () => void;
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
}

export function ChatView(props: ChatViewProps) {
  const {
    getApi,
    activeConvId,
    activeProjectName,
    onProjectLinked,
    deviceTarget,
    setDeviceTarget,
    models,
    deviceModels,
    setSelectedModel,
    pickBestServerModelId,
    serverGpuName,
    clientDevice,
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
  } = props;

  const [previewOpen, setPreviewOpen] = useState(false);
  const [previewPath, setPreviewPath] = useState<string | null>(null);

  // --- Collegamento chat ↔ progetto (stile Strata: workspace su ogni chat) ---
  const [projPickerOpen, setProjPickerOpen] = useState(false);
  const [projOptions, setProjOptions] = useState<{ id: string; name: string }[]>([]);

  useEffect(() => {
    if (!projPickerOpen || !getApi) return;
    fetch(getApi('/api/projects'))
      .then(r => (r.ok ? r.json() : { projects: [] }))
      .then(d => setProjOptions(d.projects || []))
      .catch(() => setProjOptions([]));
  }, [projPickerOpen, getApi]);

  const linkProject = async (projectId: string | null) => {
    setProjPickerOpen(false);
    if (!activeConvId || !getApi) return;
    try {
      const res = await fetch(getApi(`/api/conversations/${activeConvId}/project`), {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ project_id: projectId }),
      });
      if (!res.ok) throw new Error('link failed');
      onProjectLinked?.();
    } catch {
      alert('Impossibile collegare il progetto: connessione al server fallita. Riprova.');
    }
  };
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

  return (
    <div className="flex-1 min-h-0 flex flex-col overflow-hidden bg-[#F7F5F0]">
      {/* ULTRA-SLIM HARDWARE EXECUTION TARGET BAR */}
      <div className="px-3 sm:px-4 py-1.5 flex items-center justify-center gap-2 shrink-0">
        <div className="inline-flex items-center p-0.5 bg-white border border-[#E2DDD4] shadow-2xs rounded-full gap-0.5 text-[11px]">
          <button
            type="button"
            onClick={() => {
              setDeviceTarget('server');
              const best = pickBestServerModelId(models);
              if (best) setSelectedModel(best);
            }}
            className={`flex items-center gap-1.5 py-1 px-3 rounded-full font-medium transition-all cursor-pointer ${
              deviceTarget === 'server'
                ? 'bg-[#EFECE6] text-zinc-900 font-semibold shadow-2xs'
                : 'text-zinc-500 hover:text-zinc-900'
            }`}
          >
            <Server className="h-3 w-3 text-blue-600" />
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
                ? 'bg-[#EFECE6] text-zinc-900 font-semibold shadow-2xs'
                : 'text-zinc-500 hover:text-zinc-900'
            }`}
          >
            <Smartphone className="h-3 w-3 text-emerald-600" />
            <span className="truncate max-w-[95px]">{clientDevice.short}</span>
          </button>
          <button
            type="button"
            onClick={() => setDeviceTarget('hybrid')}
            className={`flex items-center gap-1.5 py-1 px-3 rounded-full font-medium transition-all cursor-pointer ${
              deviceTarget === 'hybrid'
                ? 'bg-[#EFECE6] text-zinc-900 font-semibold shadow-2xs'
                : 'text-zinc-500 hover:text-zinc-900'
            }`}
          >
            <Sparkles className="h-3 w-3 text-amber-600" />
            <span>Ibrido</span>
          </button>
        </div>

        <button
          type="button"
          onClick={() => setPreviewOpen(v => !v)}
          className={`inline-flex items-center gap-1.5 py-1 px-2.5 rounded-full border text-[11px] font-medium transition-colors cursor-pointer ${
            previewOpen
              ? 'bg-zinc-900 text-white border-zinc-900'
              : 'bg-white text-zinc-700 border-[#E2DDD4] hover:bg-[#EFECE6]'
          }`}
          title="Apri pannello Anteprima File, Immagini e Web HTML"
        >
          <Eye className="h-3 w-3 text-blue-600" />
          <span className="hidden sm:inline">Anteprima</span>
        </button>

        {/* CHIP PROGETTO + SELETTORE (collega una chat a un progetto) */}
        <div className="relative">
          <button
            type="button"
            onClick={() => setProjPickerOpen(v => !v)}
            className={`inline-flex items-center gap-1.5 py-1 px-2.5 rounded-full border text-[11px] font-medium transition-colors cursor-pointer ${
              activeProjectName
                ? 'bg-amber-600/12 text-amber-800 border-amber-600/30'
                : 'bg-white text-zinc-700 border-[#E2DDD4] hover:bg-[#EFECE6]'
            }`}
            title={activeProjectName
              ? `Chat collegata al progetto ${activeProjectName}`
              : 'Collega un progetto a questa chat per fargli domande su quel codice'}
          >
            <FolderGit2 className="h-3 w-3 text-amber-600" />
            <span className="hidden sm:inline truncate max-w-[110px]">{activeProjectName || 'Progetto'}</span>
          </button>
          {projPickerOpen && (
            <div className="absolute right-0 mt-1 z-30 w-56 max-h-64 overflow-y-auto rounded-xl border border-[#E2DDD4] bg-white shadow-lg py-1">
              <button
                type="button"
                onClick={() => linkProject(null)}
                className="w-full text-left px-3 py-1.5 text-xs text-zinc-600 hover:bg-[#EFECE6] cursor-pointer"
              >
                ✕ Nessun progetto
              </button>
              {projOptions.map(p => (
                <button
                  key={p.id}
                  type="button"
                  onClick={() => linkProject(p.id)}
                  className="w-full text-left px-3 py-1.5 text-xs text-zinc-700 hover:bg-[#EFECE6] flex items-center gap-1.5 cursor-pointer"
                >
                  <FolderGit2 className="h-3 w-3 text-amber-600 shrink-0" />
                  <span className="truncate">{p.name}</span>
                </button>
              ))}
              {projOptions.length === 0 && (
                <p className="px-3 py-2 text-[11px] text-zinc-400 italic">
                  Nessun progetto: aggiungili dalla scheda Progetti.
                </p>
              )}
            </div>
          )}
        </div>
      </div>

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
                className="inline-flex items-center gap-2 px-3 py-1 rounded-full bg-white border border-[#E2DDD4] shadow-2xs text-[11px] text-zinc-800"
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
      <div className="flex-1 overflow-y-auto overflow-x-hidden px-3 sm:px-6 py-4 space-y-6 flex flex-col">
        {messages.length === 0 && !isStreaming && (
          <div className="flex flex-col items-start sm:items-center justify-center my-auto max-w-2xl mx-auto w-full py-6 px-2 space-y-6">
            <div className="space-y-1.5 sm:text-center w-full">
              <div className="flex sm:justify-center mb-3">
                <GeminiSparkle size="lg" />
              </div>
              <h2 className="text-3xl sm:text-4xl font-semibold tracking-tight gemini-gradient-text">
                Ciao Matteo
              </h2>
              <p className="text-xl sm:text-2xl text-zinc-500 font-normal">
                Come posso aiutarti oggi?
              </p>
              <p className="text-xs text-zinc-500 pt-1">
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
                  onClick={() => onSendMessage(card.cmd)}
                  className="p-3.5 text-left rounded-2xl bg-white hover:bg-[#EFECE6] active:scale-98 border border-[#E2DDD4] shadow-2xs transition-all cursor-pointer flex flex-col justify-between min-h-[76px]"
                >
                  <span className="text-xs font-semibold text-zinc-900">{card.label}</span>
                  <span className="text-[11px] text-zinc-500 font-mono truncate mt-1">{card.sub}</span>
                </button>
              ))}
            </div>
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
            <div className="pt-1 hidden sm:block shrink-0">
              <GeminiSparkle spinning size="md" />
            </div>
            <div className="flex-1 min-w-0">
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
                <div className="mb-3 rounded-full bg-white border border-[#E2DDD4] shadow-2xs px-3.5 py-1.5 text-xs text-blue-700 inline-flex items-center gap-2">
                  <RefreshCw className="h-3.5 w-3.5 animate-spin text-blue-600 shrink-0" />
                  <span className="text-[11px] font-medium">{webSearchProgress}</span>
                </div>
              )}

              {streamingPlanSteps.length > 0 && (
                <div className="mb-3 rounded-2xl bg-white border border-[#E2DDD4] shadow-2xs p-3 text-xs space-y-1.5">
                  <div className="flex items-center gap-1.5 font-semibold text-zinc-800 text-[11.5px]">
                    <ListChecks className="h-3.5 w-3.5 text-blue-600" />
                    <span>Avanzamento Task</span>
                  </div>
                  <div className="space-y-1">
                    {streamingPlanSteps.map((st, sidx) => (
                      <div key={`${st.title}-${sidx}`} className="flex items-center gap-2 text-[11.5px]">
                        {st.status === 'done' ? (
                          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 shrink-0" />
                        ) : st.status === 'in_progress' ? (
                          <RefreshCw className="h-3.5 w-3.5 text-blue-600 animate-spin shrink-0" />
                        ) : st.status === 'failed' ? (
                          <XCircle className="h-3.5 w-3.5 text-red-600 shrink-0" />
                        ) : (
                          <Circle className="h-3.5 w-3.5 text-zinc-300 shrink-0" />
                        )}
                        <span className={st.status === 'done' ? 'text-zinc-500 line-through' : st.status === 'in_progress' ? 'text-zinc-900 font-medium' : 'text-zinc-600'}>
                          {st.title}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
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
                        <button
                          type="button"
                          onClick={() => void resolveApproval(ap.call_id, true, true)}
                          className="px-2.5 py-1.5 rounded-lg bg-white border border-emerald-600/40 text-emerald-800 hover:bg-emerald-600/10 text-[10.5px] font-semibold cursor-pointer"
                        >
                          Approva per questa sessione
                        </button>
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
                <div className="mb-3 rounded-2xl bg-white border border-[#E2DDD4] overflow-hidden text-xs shadow-2xs">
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
                    <div className="px-3.5 pb-3 text-zinc-600 text-[12px] leading-relaxed border-t border-[#E2DDD4] whitespace-pre-wrap font-mono">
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

              <div className="mt-2.5 flex items-center gap-2 text-[11px] font-mono text-zinc-500">
                <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-white border border-[#E2DDD4] text-zinc-700 shadow-2xs">
                  <span className="h-1.5 w-1.5 rounded-full bg-blue-600 animate-pulse" />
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
