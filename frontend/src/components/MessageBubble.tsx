import React from 'react';
import { Check, ChevronDown, ChevronRight, Copy, Square, Volume2 } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import type { GlobalSettings, Message } from '../types';
import { GeminiSparkle } from './GeminiSparkle';
import { ToolTraceList } from './ToolTraceList';

interface MessageBubbleProps {
  msg: Message;
  settings: GlobalSettings;
  showThinking: boolean;
  setShowThinking: (v: boolean) => void;
  expandedTools: Record<string, boolean>;
  setExpandedTools: React.Dispatch<React.SetStateAction<Record<string, boolean>>>;
  copiedId: string | null;
  onCopy: (text: string, id: string) => void;
  speakingMsgId: string | null;
  onSpeakText: (msgId: string, text: string) => void;
}

export function MessageBubble({
  msg,
  settings,
  showThinking,
  setShowThinking,
  expandedTools,
  setExpandedTools,
  copiedId,
  onCopy,
  speakingMsgId,
  onSpeakText,
}: MessageBubbleProps) {
  return (
    <div className={`max-w-3xl mx-auto w-full flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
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
            <ToolTraceList
              events={msg.tool_events}
              prefix={msg.id}
              expandedTools={expandedTools}
              setExpandedTools={setExpandedTools}
            />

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

            <div className="prose prose-invert max-w-none break-words [overflow-wrap:anywhere] text-[15px] leading-7 text-[#e3e3e3] select-text">
              <ReactMarkdown
                remarkPlugins={[remarkGfm]}
                components={{
                  code({ inline, className, children, ...props }: any) {
                    const match = /language-(\w+)/.exec(className || '');
                    const codeString = String(children).replace(/\n$/, '');
                    if (!inline && match) {
                      return (
                        <div className="my-3 rounded-2xl overflow-hidden border border-white/[0.08] bg-[#1e1f20]">
                          <div className="flex items-center justify-between px-3.5 py-2 bg-[#282a2c]/70 border-b border-white/[0.06] text-[11px] text-[#c4c7c5] font-mono">
                            <span>{match[1]}</span>
                            <button
                              onClick={() => onCopy(codeString, `${msg.id}-${match[1]}`)}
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
                      <code className="bg-[#282a2c] px-1.5 py-0.5 rounded-md text-[#c2e7ff] font-mono text-[13px] break-all sm:break-words" {...props}>
                        {children}
                      </code>
                    );
                  },
                }}
              >
                {msg.content}
              </ReactMarkdown>
            </div>

            <div className="mt-2.5 flex items-center justify-between gap-2 flex-wrap text-[11px] text-[#8e918f]">
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => onCopy(msg.content, msg.id)}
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
                    onClick={() => onSpeakText(msg.id, msg.content)}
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
  );
}
