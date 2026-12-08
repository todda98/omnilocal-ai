import React from 'react';
import { RefreshCw, Server, Smartphone, Sparkles } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import type { GlobalSettings, Message, ModelItem, ServerStatus, SlashCommandSpec, ToolEvent } from '../types';
import type { ClientHardwareInfo } from '../lib/webllm';
import { GeminiSparkle } from '../components/GeminiSparkle';
import { ToolTraceList } from '../components/ToolTraceList';
import { MessageBubble } from '../components/MessageBubble';
import { ChatComposer } from '../components/ChatComposer';

interface ChatViewProps {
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
  streamingStats: { elapsedS: number; estTokens: number; tps: number } | null;
  webSearchProgress: string;
  expandedTools: Record<string, boolean>;
  setExpandedTools: React.Dispatch<React.SetStateAction<Record<string, boolean>>>;
  showThinking: boolean;
  setShowThinking: (v: boolean) => void;
  copiedId: string | null;
  onCopy: (text: string, id: string) => void;
  speakingMsgId: string | null;
  onSpeakText: (msgId: string, text: string) => void;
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
  onStopStreaming: () => void;
}

export function ChatView(props: ChatViewProps) {
  const {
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
    streamingStats,
    webSearchProgress,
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
    onStopStreaming,
  } = props;

  return (
    <div className="flex-1 min-h-0 flex flex-col overflow-hidden bg-[#131314]">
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
                  onClick={() => onSendMessage(card.cmd)}
                  className="p-3.5 text-left rounded-2xl bg-[#1e1f20] hover:bg-[#282a2c] active:scale-98 border border-white/[0.06] transition-all cursor-pointer flex flex-col justify-between min-h-[76px]"
                >
                  <span className="text-xs font-medium text-[#e3e3e3]">{card.label}</span>
                  <span className="text-[11px] text-[#8e918f] font-mono truncate mt-1">{card.sub}</span>
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map(msg => (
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
          />
        ))}

        {isStreaming && (
          <div className="max-w-3xl mx-auto w-full flex items-start gap-3 sm:gap-4 text-[15px] text-[#e3e3e3]">
            <div className="pt-1 hidden sm:block shrink-0">
              <GeminiSparkle spinning size="md" />
            </div>
            <div className="flex-1 min-w-0">
              {webSearchProgress && (
                <div className="mb-3 rounded-full bg-[#1e1f20] border border-white/[0.08] px-3.5 py-1.5 text-xs text-[#c2e7ff] inline-flex items-center gap-2">
                  <RefreshCw className="h-3.5 w-3.5 animate-spin text-blue-400 shrink-0" />
                  <span className="text-[11px] font-medium">{webSearchProgress}</span>
                </div>
              )}

              <ToolTraceList
                events={streamingTools}
                prefix="stream"
                expandedTools={expandedTools}
                setExpandedTools={setExpandedTools}
              />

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

              <div className="prose prose-invert max-w-none break-words [overflow-wrap:anywhere] text-[15px] leading-7 text-[#e3e3e3] select-text">
                <ReactMarkdown remarkPlugins={[remarkGfm]}>
                  {streamingContent}
                </ReactMarkdown>
              </div>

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
        autoVoiceReply={autoVoiceReply}
        onToggleAutoVoice={onToggleAutoVoice}
        isDictating={isDictating}
        onToggleDictation={onToggleDictation}
        onOpenVoiceLive={onOpenVoiceLive}
        isStreaming={isStreaming}
        onSendMessage={onSendMessage}
        onStopStreaming={onStopStreaming}
      />
    </div>
  );
}
