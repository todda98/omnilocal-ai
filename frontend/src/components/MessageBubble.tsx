import React from 'react';
import { Bot, Check, ChevronDown, ChevronRight, Copy, ExternalLink, FileCode2, Image as ImageIcon, Lock, Pencil, Play, RefreshCw, Sparkles, Square, Trash2, Volume2, X } from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import { highlightCode } from '../lib/highlight';
import remarkGfm from 'remark-gfm';
import remarkMath from 'remark-math';
import rehypeKatex from 'rehype-katex';
import type { GlobalSettings, Message, VoiceStyleConfig } from '../types';
import { withApiToken } from '../lib/server';
import { appendApiTokenQuery } from '../lib/token';
import { getPersonaColorTheme } from '../lib/personaColors';
import { GeminiSparkle } from './GeminiSparkle';
import { ToolTraceList } from './ToolTraceList';
import { TaskPlanCard } from './TaskPlanCard';
import { McpAppFrame } from './McpAppFrame';

const WORKSPACE_FILE_RE =
  /^(?:file:\/\/\/|[a-zA-Z]:[/\\]|scratch\/|backend\/|frontend\/|agent-loop\/|chrome-extension\/)?[^\s"'<>]+?\.(html?|png|jpe?g|webp|gif|svg|py|tsx?|jsx?|css|json|md|txt|csv|sql|yaml|yml|sh|ps1)$/i;

function safeMarkdownUrlTransform(url: string): string {
  const trimmed = (url || '').trim();
  if (
    trimmed.startsWith('data:image/') ||
    trimmed.startsWith('/') ||
    trimmed.startsWith('http://') ||
    trimmed.startsWith('https://') ||
    trimmed.startsWith('blob:')
  ) {
    return trimmed;
  }
  return '';
}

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
  onSpeakText: (msgId: string, text: string, voiceOverride?: string, voiceStyleOverride?: VoiceStyleConfig) => void;
  getApi?: (path: string) => string;
  onPreviewPath?: (path: string) => void;
  canRegenerate?: boolean;
  onRegenerate?: () => void;
  onEdit?: () => void;
  onDelete?: () => void;
}

function areBubblePropsEqual(prev: MessageBubbleProps, next: MessageBubbleProps): boolean {
  // I callback (onCopy, onEdit, onDelete, ...) sono considerati stabili per semantica:
  // rigenerano la stessa azione legata allo stesso messaggio. Il confronto è su msg e sugli
  // stati che ne cambiano il rendering, così i messaggi vecchi non si ri-renderizzano a ogni token.
  return (
    prev.msg === next.msg &&
    prev.settings === next.settings &&
    prev.showThinking === next.showThinking &&
    prev.expandedTools === next.expandedTools &&
    prev.copiedId === next.copiedId &&
    prev.speakingMsgId === next.speakingMsgId &&
    prev.getApi === next.getApi &&
    prev.canRegenerate === next.canRegenerate
  );
}

export const MessageBubble = React.memo(function MessageBubble({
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
  getApi,
  onPreviewPath,
  canRegenerate,
  onRegenerate,
  onEdit,
  onDelete,
}: MessageBubbleProps) {
  const resolveUrl = (p: string) => {
    if (!getApi || !p.startsWith('/')) return p;
    const url = getApi(p);
    return p.startsWith('/api/media/') ? withApiToken(url) : url;
  };
  // Se il messaggio viene da un agente (persona diversa dalla default), il riquadro prende il suo colore.
  const [editingMemId, setEditingMemId] = React.useState<string | null>(null);
  const [editingMemText, setEditingMemText] = React.useState('');
  const [memOverrides, setMemOverrides] = React.useState<Record<string, string | null>>({});
  const [liveHtmlPreview, setLiveHtmlPreview] = React.useState<{ title: string; html: string } | null>(null);

  const agentMeta = msg.role === 'assistant' && msg.agent_meta && msg.agent_meta.persona_id !== 'default' ? msg.agent_meta : null;
  const agentTheme = agentMeta ? getPersonaColorTheme(agentMeta.color) : null;
  return (
    <div className={`max-w-3xl mx-auto w-full flex ${msg.role === 'user' ? 'justify-end' : 'justify-start'}`}>
      {msg.role === 'user' ? (
        <div className="max-w-[85%] md:max-w-[75%] flex flex-col items-end gap-1">
          <div className="w-full rounded-3xl rounded-br-md px-5 py-3 text-[15px] leading-relaxed bg-[#18181B] text-white shadow-xs select-text prose prose-invert max-w-none [&_img]:max-h-56 [&_img]:rounded-xl [&_img]:mt-2">
            <ReactMarkdown
              remarkPlugins={[remarkGfm, [remarkMath, { singleDollarTextMath: false }]]}
              rehypePlugins={[rehypeKatex]}
              urlTransform={safeMarkdownUrlTransform}
              components={{
                img({ src, alt }: any) {
                  const url = resolveUrl(String(src || ''));
                  return (
                    <img
                      src={url}
                      alt={alt || 'Immagine allegata'}
                      loading="lazy"
                      decoding="async"
                      onClick={() => onPreviewPath && src && onPreviewPath(String(src).replace(/^\/api\/workspace\/raw\//, ''))}
                      className="max-h-56 rounded-xl border border-white/15 cursor-pointer"
                    />
                  );
                },
              }}
            >
              {msg.content.replace(/(^|[\s])@([A-Za-z0-9_-]{2,28})\b/g, '$1**@$2**')}
            </ReactMarkdown>
          </div>
          {(onEdit || onDelete) && (
            <div className="flex items-center gap-1.5 pr-2">
              {onEdit && (
                <button
                  type="button"
                  onClick={onEdit}
                  className="flex items-center gap-1 px-2 py-1 rounded-full text-zinc-500 hover:bg-[#F3F1EA] hover:text-zinc-900 transition-colors cursor-pointer"
                  title="Modifica: rimette il testo nel campo di input ed elimina questo messaggio e i successivi"
                >
                  <Pencil className="h-3.5 w-3.5" />
                  <span className="text-[11px]">Modifica</span>
                </button>
              )}
              {onDelete && (
                <button
                  type="button"
                  onClick={onDelete}
                  className="flex items-center gap-1 px-2 py-1 rounded-full text-zinc-500 hover:bg-red-50 hover:text-red-600 transition-colors cursor-pointer"
                  title="Elimina questo messaggio e i successivi"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  <span className="text-[11px]">Elimina</span>
                </button>
              )}
            </div>
          )}
        </div>
      ) : (
        <div className="w-full flex items-start gap-3 sm:gap-4 text-[15px] text-zinc-900">
          <div className={`pt-1 hidden sm:flex shrink-0 items-center justify-center ${agentTheme ? `h-8 w-8 rounded-full overflow-hidden ${agentTheme.avatar}` : ''}`}>
            {agentMeta ? (
              agentMeta.avatar_url ? (
                <img src={resolveUrl(agentMeta.avatar_url)} alt={agentMeta.label} className="h-full w-full object-cover" />
              ) : (
                <Bot className="h-4 w-4" />
              )
            ) : (
              <GeminiSparkle size="md" />
            )}
          </div>
          <div className={`flex-1 min-w-0 ${agentTheme ? `${agentTheme.bubble} shadow-2xs` : ''}`}>
            {msg.agent_meta && msg.agent_meta.persona_id !== 'default' && (() => {
              const theme = getPersonaColorTheme(msg.agent_meta.color);
              return (
                <div className="mb-2 flex items-center gap-1.5 flex-wrap">
                  <span className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold ${theme.badge}`}>
                    {msg.agent_meta.avatar_url ? (
                      <img src={msg.agent_meta.avatar_url} alt={msg.agent_meta.label} className="h-4 w-4 rounded-full object-cover shrink-0" />
                    ) : (
                      <span className={`h-1.5 w-1.5 rounded-full ${theme.swatch}`} />
                    )}
                    {msg.agent_meta.local_only ? <Lock className="h-3 w-3 shrink-0" /> : <Sparkles className="h-3 w-3 shrink-0" />}
                    <span>{msg.agent_meta.label}</span>
                  </span>
                  {msg.agent_meta.handoff && (
                    <span className="text-[10.5px] text-zinc-500">
                      risposta automatica{msg.agent_meta.handoff_reason ? ` · ${msg.agent_meta.handoff_reason}` : ''}
                    </span>
                  )}
                </div>
              );
            })()}
            {msg.plan_steps && msg.plan_steps.length > 0 && (
              <TaskPlanCard steps={msg.plan_steps} durationS={msg.telemetry?.duration_s ?? null} />
            )}
            <ToolTraceList
              events={msg.tool_events}
              prefix={msg.id}
              expandedTools={expandedTools}
              setExpandedTools={setExpandedTools}
              getApi={getApi}
              onPreviewPath={onPreviewPath}
            />
            {getApi && (msg.tool_events || []).filter(e => e.mcp_app?.resource_uri).map(ev => (
              <McpAppFrame key={`mcp-app-${ev.id}`} app={ev.mcp_app!} getApi={getApi} inline />
            ))}

            {settings.reasoning_effort !== 'off' && msg.reasoning_content && (
              <div className="mb-3 rounded-2xl bg-white border border-[#ECE9E2] shadow-2xs overflow-hidden text-xs">
                <button
                  onClick={() => setShowThinking(!showThinking)}
                  className="flex items-center justify-between w-full px-3.5 py-2 text-zinc-700 hover:text-zinc-900 transition-colors cursor-pointer"
                >
                  <span className="flex items-center gap-2 font-medium text-[12px]">
                    <GeminiSparkle size="sm" />
                    Mostra pensiero
                  </span>
                  {showThinking ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
                </button>
                {showThinking && (
                  <div className="px-3.5 pb-3 text-zinc-600 text-[12px] leading-relaxed border-t border-[#ECE9E2] whitespace-pre-wrap font-mono max-h-64 overflow-y-auto overscroll-contain">
                    {msg.reasoning_content}
                  </div>
                )}
              </div>
            )}

            <div className="prose prose-zinc max-w-none break-words [overflow-wrap:anywhere] text-[15px] leading-7 text-zinc-900 select-text">
              <ReactMarkdown
                remarkPlugins={[remarkGfm, [remarkMath, { singleDollarTextMath: false }]]}
                rehypePlugins={[rehypeKatex]}
                urlTransform={safeMarkdownUrlTransform}
                components={{
                  code({ inline, className, children, ...props }: any) {
                    const match = /language-(\w+)/.exec(className || '');
                    const codeString = String(children).replace(/\n$/, '');
                    if (!inline && match) {
                      const lang = match[1].toLowerCase();
                      const isHtmlLike = lang === 'html' || lang === 'htm' || lang === 'svg';
                      return (
                        <div className="my-3 rounded-2xl overflow-hidden border border-zinc-800 bg-[#18181B] shadow-sm">
                          <div className="flex items-center justify-between gap-2 px-3.5 py-2 bg-zinc-800 border-b border-zinc-700 text-[11px] text-zinc-300 font-mono">
                            <span>{match[1]}</span>
                            <div className="flex items-center gap-3">
                              {isHtmlLike && (
                                <button
                                  type="button"
                                  onClick={() =>
                                    setLiveHtmlPreview({
                                      title: `${match[1].toUpperCase()} · Anteprima Mockup`,
                                      html:
                                        lang === 'svg'
                                          ? `<!doctype html><html><body style="margin:0;display:grid;place-items:center;min-height:100vh;background:#0f172a;">${codeString}</body></html>`
                                          : codeString,
                                    })
                                  }
                                  className="flex items-center gap-1 text-emerald-400 hover:text-emerald-300 font-semibold transition-colors cursor-pointer"
                                >
                                  <Play className="h-3 w-3 fill-current" />
                                  <span>Anteprima live</span>
                                </button>
                              )}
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
                          </div>
                          <pre className="p-3.5 text-xs overflow-x-auto text-zinc-100 font-mono">
                            <code>{highlightCode(codeString)}</code>
                          </pre>
                        </div>
                      );
                    }
                    const rawInline = String(children).trim();
                    if (onPreviewPath && WORKSPACE_FILE_RE.test(rawInline) && !rawInline.includes('\n')) {
                      const isImg = /\.(png|jpe?g|webp|gif|svg)$/i.test(rawInline);
                      return (
                        <button
                          type="button"
                          onClick={() => onPreviewPath(rawInline)}
                          className="inline-flex items-center gap-1 bg-blue-50 hover:bg-blue-100 border border-blue-200 px-2 py-0.5 rounded-md text-[#1D4ED8] font-mono text-[12.5px] cursor-pointer align-baseline mx-0.5"
                          title={`Apri anteprima: ${rawInline}`}
                        >
                          {isImg ? <ImageIcon className="h-3 w-3 shrink-0" /> : <FileCode2 className="h-3 w-3 shrink-0" />}
                          <span className="break-all sm:break-words">{children}</span>
                        </button>
                      );
                    }
                    return (
                      <code className="bg-[#F3F1EA] border border-[#ECE9E2] px-1.5 py-0.5 rounded-md text-[#1D4ED8] font-mono text-[13px] break-all sm:break-words" {...props}>
                        {children}
                      </code>
                    );
                  },
                  img({ src, alt }: any) {
                    const url = appendApiTokenQuery(resolveUrl(String(src || '')));
                    const rel = String(src || '').replace(/^\/api\/workspace\/raw\//, '');
                    return (
                      <img
                        src={url}
                        alt={alt || 'Immagine'}
                        loading="lazy"
                        decoding="async"
                        onClick={() => onPreviewPath && rel && onPreviewPath(rel)}
                        className="my-2 max-h-80 rounded-2xl border border-[#ECE9E2] shadow-xs cursor-pointer bg-white"
                      />
                    );
                  },
                  a({ href, children, ...props }: any) {
                    const hrefStr = String(href || '');
                    const isWs =
                      hrefStr.startsWith('/api/workspace/raw/') ||
                      hrefStr.startsWith('file:///') ||
                      WORKSPACE_FILE_RE.test(hrefStr);
                    if (onPreviewPath && isWs) {
                      const target = hrefStr.replace(/^\/api\/workspace\/raw\//, '');
                      return (
                        <button
                          type="button"
                          onClick={() => onPreviewPath(target)}
                          className="inline-flex items-center gap-1 text-blue-700 hover:text-blue-900 underline font-medium cursor-pointer"
                        >
                          <span>{children}</span>
                          <ExternalLink className="h-3 w-3 inline shrink-0" />
                        </button>
                      );
                    }
                    return (
                      <a href={href} target="_blank" rel="noreferrer" className="text-blue-700 hover:underline" {...props}>
                        {children}
                      </a>
                    );
                  },
                }}
              >
                {msg.content}
              </ReactMarkdown>
            </div>

            {/* Pillole Memoria v2 (trasparenti: Modifica / Annulla in 1 click) + Badge auto-compattazione */}
            {((msg.saved_memories && msg.saved_memories.length > 0) || msg.compaction_info) && (
              <div className="mt-2.5 flex flex-col gap-1.5">
                {msg.compaction_info && (
                  <div className="inline-flex items-center gap-1.5 self-start px-2.5 py-1 rounded-full bg-[#F3F1EA] border border-[#ECE9E2] text-[11px] text-zinc-600">
                    <Sparkles className="h-3 w-3 text-amber-600 shrink-0" />
                    <span>
                      Contesto auto-compattato ({msg.compaction_info.compacted_messages} turni sintetizzati · {msg.compaction_info.before_tokens} → {msg.compaction_info.after_tokens} tok)
                    </span>
                  </div>
                )}
                {(msg.saved_memories || []).map((mem, idx) => {
                  const key = mem.id || `mem-${idx}`;
                  if (memOverrides[key] === null) return null;
                  const shownText = memOverrides[key] ?? mem.content;
                  const isEditing = editingMemId === key;
                  const domainTag = mem.domain && mem.domain !== 'global' ? `@${mem.domain}` : (mem.scope === 'project' ? 'Progetto' : 'Globale');
                  return (
                    <div
                      key={key}
                      className="flex flex-wrap items-center gap-2 px-3 py-1.5 rounded-2xl bg-emerald-50/70 dark:bg-emerald-950/40 border border-emerald-500/25 text-[11px] text-emerald-900 dark:text-emerald-200"
                    >
                      <Sparkles className="h-3 w-3 text-emerald-600 shrink-0" />
                      <span className="font-semibold shrink-0">Salvato in memoria ({domainTag}):</span>
                      {isEditing ? (
                        <div className="flex items-center gap-1.5 flex-1 min-w-[180px]">
                          <input
                            value={editingMemText}
                            onChange={e => setEditingMemText(e.target.value)}
                            className="flex-1 rounded-lg bg-white border border-emerald-400 px-2 py-0.5 text-[11px] text-zinc-900 outline-none"
                          />
                          <button
                            type="button"
                            onClick={async () => {
                              const nextVal = editingMemText.trim();
                              if (!nextVal || !mem.id || !getApi) { setEditingMemId(null); return; }
                              try {
                                const r = await fetch(getApi(`/api/memories/${encodeURIComponent(mem.id)}`), {
                                  method: 'PUT',
                                  headers: { 'Content-Type': 'application/json' },
                                  body: JSON.stringify({ content: nextVal }),
                                });
                                if (r.ok) setMemOverrides(prev => ({ ...prev, [key]: nextVal }));
                              } catch {}
                              setEditingMemId(null);
                            }}
                            className="px-2 py-0.5 rounded-md bg-emerald-600 text-white font-semibold cursor-pointer"
                          >
                            Salva
                          </button>
                          <button
                            type="button"
                            onClick={() => setEditingMemId(null)}
                            className="px-1.5 py-0.5 rounded-md text-zinc-600 hover:bg-white cursor-pointer"
                          >
                            Chiudi
                          </button>
                        </div>
                      ) : (
                        <>
                          <span className="truncate flex-1 min-w-[120px]">{shownText}</span>
                          {mem.id && getApi && (
                            <div className="flex items-center gap-1 shrink-0">
                              <button
                                type="button"
                                onClick={() => {
                                  setEditingMemId(key);
                                  setEditingMemText(shownText);
                                }}
                                className="px-2 py-0.5 rounded-full bg-white/80 hover:bg-white border border-emerald-500/20 text-emerald-800 cursor-pointer"
                              >
                                Modifica
                              </button>
                              <button
                                type="button"
                                onClick={async () => {
                                  try {
                                    const r = await fetch(getApi(`/api/memories/${encodeURIComponent(mem.id)}`), { method: 'DELETE' });
                                    if (r.ok) setMemOverrides(prev => ({ ...prev, [key]: null }));
                                  } catch {}
                                }}
                                className="px-2 py-0.5 rounded-full bg-white/80 hover:bg-red-50 border border-red-400/20 text-red-700 cursor-pointer"
                              >
                                Annulla
                              </button>
                            </div>
                          )}
                        </>
                      )}
                    </div>
                  );
                })}
              </div>
            )}

            <div className="mt-2.5 flex items-center justify-between gap-2 flex-wrap text-[11px] text-zinc-500">
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => onCopy(msg.content, msg.id)}
                  className="flex items-center gap-1.5 px-2.5 py-1 rounded-full hover:bg-[#F3F1EA] hover:text-zinc-900 transition-colors cursor-pointer"
                  title="Copia risposta"
                >
                  {copiedId === msg.id ? (
                    <>
                      <Check className="h-3.5 w-3.5 text-emerald-600" />
                      <span className="text-emerald-700 font-medium">Copiato</span>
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
                    onClick={() =>
                      onSpeakText(
                        msg.id,
                        msg.content,
                        msg.agent_meta?.voice || undefined,
                        msg.agent_meta?.voice_style || undefined,
                      )
                    }
                    className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full transition-colors cursor-pointer ${
                      speakingMsgId === msg.id
                        ? 'bg-blue-600/12 text-blue-700 font-medium'
                        : 'hover:bg-[#F3F1EA] hover:text-zinc-900'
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
                {canRegenerate && onRegenerate && (
                  <button
                    type="button"
                    onClick={onRegenerate}
                    className="flex items-center gap-1.5 px-2.5 py-1 rounded-full hover:bg-[#F3F1EA] hover:text-zinc-900 transition-colors cursor-pointer"
                    title="Rigenera la risposta (ripropone la tua ultima domanda)"
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    <span>Rigenera</span>
                  </button>
                )}
                {onDelete && (
                  <button
                    type="button"
                    onClick={onDelete}
                    className="flex items-center gap-1.5 px-2.5 py-1 rounded-full text-zinc-500 hover:bg-red-50 hover:text-red-600 transition-colors cursor-pointer"
                    title="Elimina questo messaggio e i successivi"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                    <span>Elimina</span>
                  </button>
                )}
                {msg.model && (
                  <span className="text-zinc-500 font-mono text-[10px] truncate max-w-[140px] sm:max-w-none">
                    {msg.model.split('\\').pop()?.replace('.gguf', '')}
                  </span>
                )}
              </div>

              {msg.telemetry && (
                <div className="inline-flex items-center gap-2 px-2.5 py-0.5 rounded-full bg-white border border-[#ECE9E2] shadow-2xs font-mono tabular-nums text-[10px] text-zinc-600">
                  <span className="text-blue-600 font-semibold">
                    ⚡ {msg.telemetry.tokens_per_sec} tok/s
                  </span>
                  <span className="text-zinc-300">•</span>
                  <span>{msg.telemetry.duration_s}s</span>
                  <span className="text-zinc-300">•</span>
                  <span>{msg.telemetry.completion_tokens} tok</span>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
      {liveHtmlPreview && (
        <div
          className="fixed inset-0 z-[80] flex flex-col bg-zinc-950"
          role="dialog"
          aria-modal="true"
          aria-label={liveHtmlPreview.title}
        >
          <div className="flex items-center justify-between gap-3 px-4 py-2.5 bg-zinc-900 border-b border-zinc-800 text-zinc-100">
            <span className="text-xs font-mono truncate">{liveHtmlPreview.title}</span>
            <button
              type="button"
              onClick={() => setLiveHtmlPreview(null)}
              className="inline-flex items-center gap-1.5 rounded-full px-3 h-8 text-xs font-semibold bg-zinc-800 hover:bg-zinc-700 text-white cursor-pointer"
            >
              <X className="h-3.5 w-3.5" />
              Chiudi
            </button>
          </div>
          <iframe
            title={liveHtmlPreview.title}
            srcDoc={liveHtmlPreview.html}
            sandbox="allow-scripts allow-modals"
            className="flex-1 w-full border-0 bg-white"
          />
        </div>
      )}
    </div>
  );
}, areBubblePropsEqual);
