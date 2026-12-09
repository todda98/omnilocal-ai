import { useCallback, useEffect, useState } from 'react';
import {
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  MessageSquare,
  RefreshCw,
  Send,
  ShieldAlert,
  Sparkles,
  X,
} from 'lucide-react';

export interface CordLoopMessage {
  id: string;
  pair_index: number;
  role: 'worker_help' | 'supervisor_reply';
  filename: string;
  path: string;
  content: string;
  updated_ts: number;
}

export interface CordLoopSnapshot {
  has_loop: boolean;
  loop_id?: string;
  state_path?: string;
  inbox_dir?: string;
  updated?: string;
  updated_ts?: number;
  status?: string;
  goal?: string;
  worker?: string;
  supervisor?: string;
  supervisor_mode?: string;
  worker_rounds?: number;
  supervisor_calls?: number;
  corrections?: string;
  pending_help_id?: string | null;
  current_blocker?: string;
  messages?: CordLoopMessage[];
}

interface CordLoopBannerProps {
  getApi?: (path: string) => string;
  isStreaming: boolean;
  hasLoopInChat: boolean;
}

export function CordLoopBanner({ getApi, isStreaming, hasLoopInChat }: CordLoopBannerProps) {
  const [snapshot, setSnapshot] = useState<CordLoopSnapshot | null>(null);
  const [expanded, setExpanded] = useState(false);
  const [loading, setLoading] = useState(false);
  const [replyText, setReplyText] = useState('');
  const [sendingReply, setSendingReply] = useState(false);
  const [replyFeedback, setReplyFeedback] = useState<string | null>(null);
  const [fetchedAtSec, setFetchedAtSec] = useState<number>(0);
  const [dismissedLoopId, setDismissedLoopId] = useState<string | null>(null);

  const resolveUrl = useCallback(
    (path: string) => (getApi ? getApi(path) : path),
    [getApi],
  );

  const fetchLatest = useCallback(async (withSpinner = false) => {
    try {
      if (withSpinner) setLoading(true);
      const res = await fetch(resolveUrl('/api/loop/latest'));
      if (!res.ok) return;
      const data: CordLoopSnapshot = await res.json();
      setSnapshot(data);
      setFetchedAtSec(Date.now() / 1000);
    } catch {
      // ignora errori di rete transitori durante polling
    } finally {
      if (withSpinner) setLoading(false);
    }
  }, [resolveUrl]);

  useEffect(() => {
    const t = window.setTimeout(() => {
      void fetchLatest(false);
    }, 0);
    return () => window.clearTimeout(t);
  }, [fetchLatest, isStreaming, hasLoopInChat]);

  const statusUpper = (snapshot?.status || '').toUpperCase();
  const loopMessages = snapshot?.messages || [];
  const pendingHelpId = snapshot?.pending_help_id || (loopMessages.find(m => m.role === 'worker_help')?.id ?? 'H1');
  const expectedReplyId = pendingHelpId.replace(/^H/i, 'R');
  const hasReplyForPending = loopMessages.some(
    m => m.role === 'supervisor_reply' && m.id.toUpperCase() === expectedReplyId.toUpperCase(),
  );
  const ageSec = snapshot?.updated_ts && fetchedAtSec > 0 ? Math.max(0, fetchedAtSec - snapshot.updated_ts) : 0;
  const isFresh = isStreaming || ageSec < 900;
  const isWaitingSupervisor = statusUpper.startsWith('WAITING_') && !hasReplyForPending && isFresh;
  const isRunning = isFresh && (statusUpper === 'RUNNING' || (statusUpper.startsWith('WAITING_') && hasReplyForPending));
  const isActive = isWaitingSupervisor || isRunning;

  useEffect(() => {
    if (!isStreaming && !isActive) return;
    const timer = window.setInterval(() => {
      void fetchLatest(false);
    }, 2400);
    return () => window.clearInterval(timer);
  }, [isStreaming, isActive, fetchLatest]);

  if (!snapshot?.has_loop) return null;
  if (dismissedLoopId && snapshot.loop_id === dismissedLoopId && !isStreaming) return null;
  if (!hasLoopInChat && !isActive) {
    return null;
  }

  const sendReply = async (overrideText?: string) => {
    const body = (overrideText ?? replyText).trim();
    if (!body || sendingReply) return;
    setSendingReply(true);
    setReplyFeedback(null);
    try {
      const res = await fetch(resolveUrl('/api/loop/reply'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          help_id: pendingHelpId,
          reply_text: body,
          loop_id: snapshot.loop_id,
        }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        setReplyFeedback(err.detail || `Errore HTTP ${res.status}`);
        return;
      }
      if (!overrideText) setReplyText('');
      setReplyFeedback(`Risposta inviata su ${pendingHelpId}`);
      await fetchLatest();
    } catch (e: any) {
      setReplyFeedback(e?.message || 'Errore invio risposta');
    } finally {
      setSendingReply(false);
    }
  };

  let badgeClass = 'bg-emerald-50 text-emerald-700 border-emerald-200';
  let badgeLabel = 'Completato';
  if (isWaitingSupervisor) {
    badgeClass = 'bg-amber-50 text-amber-800 border-amber-200';
    badgeLabel = `Attesa ${snapshot.pending_help_id || 'H?'}`;
  } else if (isRunning) {
    badgeClass = 'bg-blue-50 text-blue-700 border-blue-200';
    badgeLabel = 'Worker attivo';
  } else if (statusUpper.startsWith('WAITING_')) {
    badgeClass = 'bg-zinc-100 text-zinc-700 border-zinc-300';
    badgeLabel = 'In pausa';
  } else if (statusUpper.startsWith('BLOCKED')) {
    badgeClass = 'bg-red-50 text-red-700 border-red-200';
    badgeLabel = 'Bloccato';
  }

  return (
    <div className="relative px-3 sm:px-6 pt-0.5 pb-1 shrink-0 z-20">
      <div className="max-w-3xl mx-auto rounded-xl bg-white border border-[#E2DDD4] shadow-2xs overflow-hidden">
        <div className="flex items-center justify-between gap-2 px-3 py-1.5 bg-[#FBF9F5]">
          <button
            type="button"
            onClick={() => setExpanded(v => !v)}
            className="flex items-center gap-1.5 min-w-0 flex-1 text-left cursor-pointer"
          >
            <MessageSquare className="h-3.5 w-3.5 text-blue-600 shrink-0" />
            <span className="text-[11.5px] font-semibold text-zinc-900 truncate">
              Cord.md
            </span>
            <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full border text-[10.5px] font-medium shrink-0 ${badgeClass}`}>
              {isRunning && <span className="h-1.5 w-1.5 rounded-full bg-blue-600 animate-pulse" />}
              {isWaitingSupervisor && <Clock className="h-2.5 w-2.5" />}
              {!isActive && !statusUpper.startsWith('BLOCKED') && !statusUpper.startsWith('WAITING_') && <CheckCircle2 className="h-2.5 w-2.5" />}
              {statusUpper.startsWith('BLOCKED') && <ShieldAlert className="h-2.5 w-2.5" />}
              <span>{badgeLabel}</span>
            </span>
            <span className="hidden sm:inline text-[11px] text-zinc-500 truncate">
              R{snapshot.worker_rounds ?? 0} · H{loopMessages.filter(m => m.role === 'worker_help').length}/R{loopMessages.filter(m => m.role === 'supervisor_reply').length}
            </span>
          </button>
          <div className="flex items-center gap-0.5 shrink-0">
            <button
              type="button"
              onClick={() => void fetchLatest(true)}
              title="Aggiorna stato loop"
              className="p-1 rounded-lg text-zinc-500 hover:text-zinc-900 hover:bg-[#EFECE6] transition-colors cursor-pointer"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            </button>
            <button
              type="button"
              onClick={() => setExpanded(v => !v)}
              title={expanded ? 'Comprimi dettagli' : 'Espandi scambio messaggi'}
              className="p-1 rounded-lg text-zinc-500 hover:text-zinc-900 hover:bg-[#EFECE6] transition-colors cursor-pointer"
            >
              {expanded ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
            </button>
            {!isStreaming && (
              <button
                type="button"
                onClick={() => {
                  setExpanded(false);
                  setDismissedLoopId(snapshot.loop_id || 'dismissed');
                }}
                title="Nascondi barra loop"
                className="p-1 rounded-lg text-zinc-400 hover:text-zinc-900 hover:bg-[#EFECE6] transition-colors cursor-pointer"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
        </div>
      </div>

      {expanded && (
        <div className="absolute left-3 right-3 sm:left-6 sm:right-6 top-full mt-1 z-30">
          <div className="max-w-3xl mx-auto p-3.5 space-y-3 text-xs text-zinc-700 max-h-[55vh] overflow-y-auto bg-white rounded-2xl border border-[#E2DDD4] shadow-xl">
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-[11px] bg-[#F7F5F0] border border-[#E2DDD4] rounded-xl p-2.5">
              <div className="truncate">
                <span className="text-zinc-500">Worker:</span>{' '}
                <span className="font-medium text-zinc-900">{snapshot.worker || '-'}</span>
              </div>
              <div className="truncate">
                <span className="text-zinc-500">Supervisore ({snapshot.supervisor_mode || 'inbox'}):</span>{' '}
                <span className="font-medium text-zinc-900">{snapshot.supervisor || '-'}</span>
              </div>
              {snapshot.goal && (
                <div className="sm:col-span-2 text-zinc-700 line-clamp-2">
                  <span className="text-zinc-500">Obiettivo:</span> {snapshot.goal}
                </div>
              )}
            </div>

            {loopMessages.length === 0 ? (
              <div className="text-[11px] text-zinc-500 italic px-1 py-1">
                {isRunning
                  ? 'Worker autonomo al lavoro: eventuali richieste <HELP_REQUEST> o verifiche finali Cord.md appariranno qui in tempo reale.'
                  : 'Nessuno scambio H/R registrato in questo loop.'}
              </div>
            ) : (
              <div className="space-y-2">
                {loopMessages.map(msg => {
                  const isHelp = msg.role === 'worker_help';
                  return (
                    <div
                      key={msg.filename}
                      className={`rounded-xl border p-2.5 ${
                        isHelp
                          ? 'bg-[#FBF9F5] border-amber-200/80'
                          : 'bg-emerald-50/60 border-emerald-200/80'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2 mb-1">
                        <span className={`inline-flex items-center gap-1 font-semibold text-[11px] ${isHelp ? 'text-amber-800' : 'text-emerald-800'}`}>
                          {isHelp ? <Sparkles className="h-3 w-3" /> : <CheckCircle2 className="h-3 w-3" />}
                          {isHelp ? `Worker → Supervisore (${msg.id})` : `Supervisore → Worker (${msg.id})`}
                        </span>
                        <span className="text-[10px] font-mono text-zinc-400">{msg.filename}</span>
                      </div>
                      <pre className="whitespace-pre-wrap break-words font-sans text-[11.5px] leading-relaxed text-zinc-800">
                        {msg.content}
                      </pre>
                    </div>
                  );
                })}
              </div>
            )}

            {isWaitingSupervisor && (
              <div className="pt-1 border-t border-[#EFECE6] space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-[11px] font-medium text-amber-800">
                    Risposta manuale Supervisore per {pendingHelpId}:
                  </span>
                  <button
                    type="button"
                    disabled={sendingReply}
                    onClick={() => sendReply('VERIFIED_DONE\nVerifica approvata dal pannello OmniLocal.')}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-emerald-600 text-white text-[11px] font-medium hover:bg-emerald-700 disabled:opacity-50 cursor-pointer"
                  >
                    <CheckCircle2 className="h-3 w-3" />
                    Approva (VERIFIED_DONE)
                  </button>
                </div>
                <div className="flex items-center gap-2">
                  <input
                    type="text"
                    value={replyText}
                    onChange={e => setReplyText(e.target.value)}
                    onKeyDown={e => {
                      if (e.key === 'Enter' && !e.shiftKey) {
                        e.preventDefault();
                        sendReply();
                      }
                    }}
                    placeholder={`Scrivi REPLY ${pendingHelpId} (observed problem -> next action -> verification)...`}
                    className="flex-1 min-w-0 px-3 py-1.5 rounded-xl bg-[#F7F5F0] border border-[#E2DDD4] text-xs text-zinc-900 focus:outline-none focus:ring-2 focus:ring-blue-500/30"
                  />
                  <button
                    type="button"
                    disabled={sendingReply || !replyText.trim()}
                    onClick={() => sendReply()}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-xl bg-zinc-900 text-white text-xs font-medium hover:bg-zinc-800 disabled:opacity-40 cursor-pointer shrink-0"
                  >
                    <Send className="h-3 w-3" />
                    Invia
                  </button>
                </div>
                {replyFeedback && (
                  <p className="text-[11px] text-zinc-500">{replyFeedback}</p>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
