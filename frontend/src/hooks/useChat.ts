import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type {
  AgentMeta,
  ChatAttachmentItem,
  Conversation,
  ExtensionClipItem,
  GlobalSettings,
  Message,
  PlanStepItem,
  ServerStatus,
  ToolEvent,
} from '../types';
import { createStreamingTtsQueue, type StreamingTtsQueue, unlockSharedAudioSync } from '../lib/ttsPlayer';
import { runWebLlmStream, type ClientHardwareInfo } from '../lib/webllm';
import { getLocalLlmStatus, isLocalLlmSupported, runLocalLlmPrompt } from '../lib/localLlm';
import { resolveWebLlmUiAction } from '../lib/webllmStream';
import {
  createConversationApi,
  injectConversationContextApi,
  openChatStreamApi,
  apiJson,
  type ApiUrlResolver,
} from '../lib/api';
import {
  buildFinalizedAssistantMessage,
  createInitialStreamState,
  reduceChatSseEvent,
} from '../lib/chatStreamReducer';
import { consumeSseJsonStream, type ChatSseEvent } from '../lib/sse';
import { notifyCompletion } from '../lib/notifications';
import { pickLang } from '../lib/i18n';
import type { VoiceLiveTurnResult } from '../hooks/useVoiceLiveSession';
import { imageFileToResizedDataUrl } from '../lib/imageResize';
import {
  buildLocalUserPrompt,
  decideChatRoute,
  type ChatRouteDecision,
} from '../lib/chatRouting';

export function useChat(deps: {
  getApi: ApiUrlResolver;
  settings: GlobalSettings;
  getChatSettings?: (convId: string | null) => GlobalSettings;
  onConversationCreated?: (convId: string) => void;
  selectedModel: string;
  setSelectedModel: (m: string) => void;
  getEffectiveChatModel: () => string;
  deviceTarget: 'server' | 'device' | 'hybrid';
  clientDevice: ClientHardwareInfo;
  status: ServerStatus | null;
  serverGpuName: string;
  setSidebarOpen: (open: boolean) => void;
  initialConversationId?: string | null;
  voiceBridgeRef: React.MutableRefObject<{
    autoVoiceReply: boolean;
    chatTtsRef: React.MutableRefObject<StreamingTtsQueue | null>;
    setSpeakingMsgId: React.Dispatch<React.SetStateAction<string | null>>;
  }>;
  fetchStatus: () => void;
}) {
  const {
    getApi,
    settings,
    getChatSettings,
    onConversationCreated,
    selectedModel,
    setSelectedModel,
    getEffectiveChatModel,
    deviceTarget,
    clientDevice,
    status,
    serverGpuName,
    setSidebarOpen,
    initialConversationId,
    voiceBridgeRef,
    fetchStatus,
  } = deps;

  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConvId, setActiveConvId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [inputText, setInputText] = useState('');
  const [isStreaming, setIsStreaming] = useState(false);
  const [streamingContent, setStreamingContent] = useState('');
  const [streamingReasoning, setStreamingReasoning] = useState('');
  const [streamingTools, setStreamingTools] = useState<ToolEvent[]>([]);
  const [streamingPlanSteps, setStreamingPlanSteps] = useState<PlanStepItem[]>([]);
  const [streamingStats, setStreamingStats] = useState<{ elapsedS: number; estTokens: number; tps: number } | null>(null);
  const [streamingAgentMeta, setStreamingAgentMeta] = useState<AgentMeta | null>(null);
  const [lastTurnAgentMeta, setLastTurnAgentMeta] = useState<AgentMeta | null>(null);
  const [expandedTools, setExpandedTools] = useState<Record<string, boolean>>({});
  const [webSearchProgress, setWebSearchProgress] = useState<string>('');
  const [pendingApprovals, setPendingApprovals] = useState<
    Array<{ call_id: string; tool: string; arguments: Record<string, any> }>
  >([]);
  const recentResolvedApprovalsRef = useRef<Record<string, number>>({});
  const [showThinking, setShowThinking] = useState(false); // ripiegato di default: niente finestra pensiero invasiva
  const [editingTitleId, setEditingTitleId] = useState<string | null>(null);
  const [editTitleValue, setEditTitleValue] = useState('');
  const [slashManualOpen, setSlashManualOpen] = useState(false);
  const [slashActiveIdx, setSlashActiveIdx] = useState(0);
  const [attachments, setAttachments] = useState<ChatAttachmentItem[]>([]);
  // Messaggi inviati mentre il modello sta ancora generando: partono in
  // automatico, in ordine, appena il turno corrente finisce.
  const [queuedMessages, setQueuedMessages] = useState<
    Array<{ id: string; text: string; attachments: ChatAttachmentItem[] }>
  >([]);
  // Note aggiuntive iniettate al volo nel turno attualmente in esecuzione (stile Antigravity).
  const [injectedNotes, setInjectedNotes] = useState<
    Array<{ id: string; text: string; applied: boolean }>
  >([]);
  const drainLockRef = useRef(false);

  // Corsia /btw (stile Antigravity): domande a lato in parallelo alla chat
  // principale, su una conversazione dedicata nascosta dalla sidebar.
  // Il turno principale continua indisturbato: stream e stati separati.
  const [btwOpen, setBtwOpen] = useState(false);
  const [btwMessages, setBtwMessages] = useState<Message[]>([]);
  const [btwStreamingContent, setBtwStreamingContent] = useState('');
  const [btwStreaming, setBtwStreaming] = useState(false);
  const btwConvIdRef = useRef<string | null>(null);
  const btwAbortRef = useRef<AbortController | null>(null);
  const [extensionClip, setExtensionClip] = useState<ExtensionClipItem | null>(null);
  const [dismissedClipId, setDismissedClipId] = useState<string | null>(null);

  const chatInputRef = useRef<HTMLTextAreaElement | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);
  const activeConvIdRef = useRef<string | null>(activeConvId);
  activeConvIdRef.current = activeConvId;

  const abortActiveStreamForSwitch = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    setIsStreaming(false);
    setStreamingContent('');
    setStreamingReasoning('');
    setStreamingTools([]);
    setStreamingPlanSteps([]);
    setStreamingStats(null);
    setStreamingAgentMeta(null);
    setWebSearchProgress('');
  };

  const pollExtensionClip = useCallback(async () => {
    try {
      const res = await fetch(getApi('/api/extension/latest'));
      if (!res.ok) return;
      const data = await res.json();
      const clip: ExtensionClipItem | null = data?.clip || null;
      if (clip && clip.id !== dismissedClipId) {
        setExtensionClip(clip);
      }
    } catch {
      // ignora errori di rete transitori
    }
  }, [getApi, dismissedClipId]);

  useEffect(() => {
    const t = window.setTimeout(() => {
      void pollExtensionClip();
    }, 400);
    const timer = window.setInterval(() => {
      void pollExtensionClip();
    }, 5000);
    return () => {
      window.clearTimeout(t);
      window.clearInterval(timer);
    };
  }, [pollExtensionClip]);

  const addAttachments = useCallback((files: FileList | File[]) => {
    const list = Array.from(files || []).slice(0, 6);
    for (const file of list) {
      const id = `att-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      const isImg = file.type.startsWith('image/') || /\.(png|jpe?g|webp|gif|svg)$/i.test(file.name);
      const isPdf = file.type === 'application/pdf' || /\.pdf$/i.test(file.name);
      if (isImg) {
        // Ridimensiona lato client: le foto da telefono (4K, ~3-5 MB) diventano ~200-400 KB.
        void imageFileToResizedDataUrl(file, 1600, 0.85)
          .then(res => {
            setAttachments(prev =>
              prev.slice(0, 5).concat({
                id,
                name: file.name,
                kind: 'image',
                mime: res.mime,
                size: res.size,
                data_url: res.dataUrl,
              }),
            );
          })
          .catch(() => {});
      } else if (isPdf) {
        const MAX_PDF_BYTES = 250 * 1024 * 1024;
        if (file.size > MAX_PDF_BYTES) {
          alert(pickLang(`Il PDF "${file.name}" supera il limite di 250 MB.`, `PDF "${file.name}" exceeds the 250 MB limit.`));
          continue;
        }
        // Upload binario streaming via multipart FormData: evita il base64 in RAM/WebView su PDF grandi
        const placeholderName = `${file.name} (${pickLang('caricamento...', 'uploading...')})`;
        setAttachments(prev =>
          prev.slice(0, 5).concat({
            id,
            name: placeholderName,
            kind: 'binary',
            mime: 'application/pdf',
            size: file.size,
          }),
        );
        const fd = new FormData();
        fd.append('file', file, file.name);
        void fetch(getApi('/api/uploads/pdf'), {
          method: 'POST',
          body: fd,
        })
          .then(async res => {
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const data = await res.json();
            const label = data?.pages ? `${file.name} (${data.pages} pag)` : file.name;
            setAttachments(prev =>
              prev.map(a =>
                a.id === id
                  ? {
                      ...a,
                      name: label,
                      workspace_path: data.workspace_path,
                    }
                  : a,
              ),
            );
          })
          .catch(() => {
            // Fallback inline dataUrl solo se il PDF e' <= 25 MB e l'endpoint upload non e' raggiungibile
            if (file.size > 25 * 1024 * 1024) {
              setAttachments(prev => prev.filter(a => a.id !== id));
              alert(pickLang(`Impossibile caricare il PDF "${file.name}" sul server. Verifica la connessione e riprova.`, `Unable to upload PDF "${file.name}" to the server. Check your connection and try again.`));
              return;
            }
            const reader = new FileReader();
            reader.onload = () => {
              const dataUrl = typeof reader.result === 'string' ? reader.result : '';
              if (!dataUrl) {
                setAttachments(prev => prev.filter(a => a.id !== id));
                return;
              }
              setAttachments(prev =>
                prev.map(a => (a.id === id ? { ...a, name: file.name, data_url: dataUrl } : a)),
              );
            };
            reader.readAsDataURL(file);
          });
      } else {
        const reader = new FileReader();
        reader.onload = () => {
          const rawTxt = typeof reader.result === 'string' ? reader.result : '';
          setAttachments(prev =>
            prev.slice(0, 5).concat({
              id,
              name: file.name,
              kind: 'text',
              mime: file.type || 'text/plain',
              size: file.size,
              text_content: rawTxt.slice(0, 40000),
            }),
          );
        };
        reader.readAsText(file.slice(0, 260_000));
      }
    }
  }, [getApi]);

  const removeAttachment = useCallback((id: string) => {
    setAttachments(prev => prev.filter(a => a.id !== id));
  }, []);

  const attachExtensionClip = useCallback(() => {
    if (!extensionClip) return;
    const textBody = [
      `Titolo: ${extensionClip.title || '-'}`,
      `URL: ${extensionClip.url || '-'}`,
      extensionClip.selection ? `Selezione:\n${extensionClip.selection}` : '',
      extensionClip.text ? `Contenuto pagina:\n${extensionClip.text.slice(0, 18000)}` : '',
      extensionClip.screenshot_rel_path ? `Screenshot salvato in workspace: ${extensionClip.screenshot_rel_path}` : '',
    ]
      .filter(Boolean)
      .join('\n\n');

    setAttachments(prev =>
      prev.slice(0, 5).concat({
        id: `ext-${extensionClip.id}`,
        name: `${(extensionClip.title || 'pagina_web').slice(0, 28)}.md`,
        kind: 'text',
        mime: 'text/markdown',
        size: textBody.length,
        text_content: textBody,
      }),
    );
    setDismissedClipId(extensionClip.id);
    setExtensionClip(null);
    chatInputRef.current?.focus();
  }, [extensionClip]);

  const dismissExtensionClip = useCallback(() => {
    if (extensionClip) setDismissedClipId(extensionClip.id);
    setExtensionClip(null);
  }, [extensionClip]);

  const fetchConversations = async () => {
    try {
      const res = await fetch(getApi('/api/conversations'));
      if (res.ok) {
        const data = await res.json();
        // Le conversazioni /btw sono corsie laterali: mai nella sidebar ne' auto-selezionate.
        const visible = (Array.isArray(data) ? data : []).filter(
          (c: Conversation) => !(c.title || '').startsWith('[BTW]'),
        );
        setConversations(visible);
        if (visible.length > 0 && !activeConvId) {
          const wanted = initialConversationId && visible.some((c: Conversation) => c.id === initialConversationId)
            ? initialConversationId
            : visible[0].id;
          loadConversation(wanted);
        }
      }
    } catch (e) {
      console.error('Errore fetch conversazioni:', e);
    }
  };

  // Se il token API viene impostato/cambiato dopo l'avvio (Impostazioni o
  // pairing QR), le richieste del boot possono aver ricevuto 401: rifai
  // subito il fetch della cronologia cosi' la sidebar non resta vuota.
  const fetchConversationsRef = useRef(fetchConversations);
  fetchConversationsRef.current = fetchConversations;
  useEffect(() => {
    const onTokenChanged = () => {
      void fetchConversationsRef.current();
    };
    window.addEventListener('omnilocal-api-token-changed', onTokenChanged);
    return () => window.removeEventListener('omnilocal-api-token-changed', onTokenChanged);
  }, []);

  // Sincronizza le richieste di autorizzazione tra tutte le finestre (chat
  // principale e finestra staccata): cosi' l'utente vede subito la richiesta
  // anche se il turno e' in esecuzione nell'altra finestra.
  useEffect(() => {
    let cancelled = false;
    const pollApprovals = async () => {
      try {
        const res = await fetch(getApi('/api/agent/approvals/pending'));
        if (!res.ok) return;
        const data = await res.json();
        const list = Array.isArray(data?.pending) ? data.pending : [];
        const now = Date.now();
        const recent = recentResolvedApprovalsRef.current;
        for (const cid of Object.keys(recent)) {
          if (now - recent[cid] > 4000) delete recent[cid];
        }
        const mapped = list
          .filter((p: any) => p && p.call_id && !recent[p.call_id])
          .map((p: any) => ({
            call_id: String(p.call_id),
            tool: String(p.tool || 'tool'),
            arguments: (p.args && typeof p.args === 'object' ? p.args : {}) as Record<string, any>,
          }));
        if (!cancelled) setPendingApprovals(mapped);
      } catch {
        // rete transitoria: mantieni lo stato corrente
      }
    };
    void pollApprovals();
    const timer = window.setInterval(() => void pollApprovals(), 2000);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [getApi]);

  const loadConversation = async (id: string) => {
    abortActiveStreamForSwitch();
    try {
      const res = await fetch(getApi(`/api/conversations/${id}`));
      if (res.ok) {
        const data = await res.json();
        const loadedMsgs: Message[] = data.messages || [];
        activeConvIdRef.current = id;
        setActiveConvId(id);
        setMessages(loadedMsgs);
        const lastAsstWithMeta = [...loadedMsgs].reverse().find(m => m.role === 'assistant' && m.agent_meta);
        setLastTurnAgentMeta(lastAsstWithMeta?.agent_meta || null);
        if (data.model && (settings.llm_provider || 'local') === 'local') {
          setSelectedModel(data.model);
        }
        setSidebarOpen(false);
        // Se sul server questa chat ha ancora un task in corso (es. app chiusa/riaperta),
        // riaggancia automaticamente lo stato live senza errori.
        try {
          const actRes = await fetch(getApi(`/api/conversations/${id}/active`));
          if (actRes.ok) {
            const actData = await actRes.json();
            if (actData?.running && activeConvIdRef.current === id) {
              const ctrl = new AbortController();
              abortControllerRef.current = ctrl;
              setIsStreaming(true);
              void recoverActiveConversationTask(id, ctrl.signal).finally(() => {
                if (abortControllerRef.current === ctrl) {
                  abortControllerRef.current = null;
                  setIsStreaming(false);
                  setWebSearchProgress('');
                }
              });
            }
          }
        } catch {
          // endpoint opzionale
        }
      }
    } catch (e) {
      console.error('Errore load conversazione:', e);
      // Feedback visibile: senza, il tap sembrava "non aprire niente".
      alert(pickLang('Impossibile aprire la chat: connessione al server fallita. Controlla la connessione e riprova.', 'Unable to open chat: failed to connect to server. Check your connection and try again.'));
    }
  };

  /** Attende il ritorno in foreground se la WebView/scheda e' sospesa in background. */
  const waitUntilVisible = (signal: AbortSignal): Promise<void> =>
    new Promise(resolve => {
      if (signal.aborted || typeof document === 'undefined' || document.visibilityState === 'visible') {
        resolve();
        return;
      }
      const done = () => {
        document.removeEventListener('visibilitychange', onVis);
        window.removeEventListener('focus', done);
        window.removeEventListener('online', done);
        signal.removeEventListener('abort', done);
        resolve();
      };
      const onVis = () => {
        if (document.visibilityState === 'visible') done();
      };
      document.addEventListener('visibilitychange', onVis);
      window.addEventListener('focus', done);
      window.addEventListener('online', done);
      signal.addEventListener('abort', done);
    });

  /**
   * Riaggancia un task che continua sul server dopo che Android/iOS o la rete
   * hanno sospeso la connessione SSE in background: aggiorna il progresso live
   * tramite `/api/conversations/{id}/active` e, a fine task, ricarica il
   * messaggio salvato dal DB senza mostrare falsi errori di rete.
   */
  const recoverActiveConversationTask = async (convId: string, signal: AbortSignal): Promise<boolean> => {
    setWebSearchProgress(pickLang('Riconnessione al task in corso sul server...', 'Reconnecting to running task on server...'));
    let consecutiveNetErrors = 0;
    const maxForegroundErrors = 20;
    let lastSeq = 0;

    while (!signal.aborted && activeConvIdRef.current === convId) {
      if (typeof document !== 'undefined' && document.visibilityState === 'hidden') {
        await waitUntilVisible(signal);
        if (signal.aborted || activeConvIdRef.current !== convId) return true;
        // Tollera il risveglio dello stack di rete Android/Tailscale (>350ms)
        await new Promise(r => window.setTimeout(r, 650));
      }

      try {
        const actRes = await fetch(getApi(`/api/conversations/${convId}/active?after_seq=${lastSeq}`), {
          cache: 'no-store',
          signal,
        });
        if (!actRes.ok) {
          if (actRes.status === 404) return false;
          throw new Error(`HTTP ${actRes.status}`);
        }
        consecutiveNetErrors = 0;
        const act = await actRes.json();
        if (typeof act.last_seq === 'number' && act.last_seq > lastSeq) {
          lastSeq = act.last_seq;
        }

        if (act.running) {
          if (typeof act.content === 'string') setStreamingContent(act.content);
          if (typeof act.reasoning === 'string') setStreamingReasoning(act.reasoning);
          if (Array.isArray(act.tool_events)) setStreamingTools(act.tool_events);
          if (Array.isArray(act.plan_steps)) setStreamingPlanSteps(act.plan_steps);
          if (act.agent_meta) setStreamingAgentMeta(act.agent_meta);
          setWebSearchProgress(act.status_message || pickLang('Task in esecuzione sul server...', 'Task running on server...'));
          await new Promise(r => window.setTimeout(r, 1100));
          continue;
        }

        // Il task sul server ha terminato (anche se nel frattempo eravamo in background): ricarica la chat pulita!
        const convRes = await fetch(getApi(`/api/conversations/${convId}`), {
          cache: 'no-store',
          signal,
        });
        if (convRes.ok && activeConvIdRef.current === convId) {
          const convData = await convRes.json();
          const serverMsgs: Message[] = Array.isArray(convData?.messages) ? convData.messages : [];
          setMessages(serverMsgs);
          const lastAsst = [...serverMsgs].reverse().find(m => m.role === 'assistant' && m.agent_meta);
          if (lastAsst?.agent_meta) setLastTurnAgentMeta(lastAsst.agent_meta);
        }
        setStreamingContent('');
        setStreamingReasoning('');
        setStreamingTools([]);
        setStreamingPlanSteps([]);
        setStreamingStats(null);
        setStreamingAgentMeta(null);
        setWebSearchProgress('');
        setPendingApprovals([]);
        fetchConversations();
        void fetchStatus();
        return true;
      } catch (e: any) {
        if (signal.aborted || e?.name === 'AbortError') return true;
        if (typeof document !== 'undefined' && document.visibilityState === 'hidden') {
          continue;
        }
        consecutiveNetErrors += 1;
        if (consecutiveNetErrors >= maxForegroundErrors) {
          return false;
        }
        const backoffMs = Math.min(3000, 450 * Math.pow(1.4, consecutiveNetErrors - 1));
        setWebSearchProgress(pickLang('Riconnessione al server in corso...', 'Reconnecting to server...'));
        await new Promise(r => window.setTimeout(r, backoffMs));
      }
    }
    return true;
  };

  const handleNewChat = async () => {
    abortActiveStreamForSwitch();
    try {
      const newConv = await createConversationApi(getApi, getEffectiveChatModel());
      setConversations(prev => [newConv, ...prev]);
      activeConvIdRef.current = newConv.id;
      setActiveConvId(newConv.id);
      setMessages([]);
      setLastTurnAgentMeta(null);
      setSidebarOpen(false);
      return newConv;
    } catch (e) {
      console.error('Errore creazione chat:', e);
      return null;
    }
  };

  // Apre una NUOVA chat vuota dedicata a un agente/persona (titolo = suo nome):
  // prima il click cambiava solo l'impostazione restando nella chat gia' aperta.
  const handleNewChatForPersona = async (_personaId: string, title?: string) => {
    abortActiveStreamForSwitch();
    try {
      const newConv = await createConversationApi(
        getApi,
        getEffectiveChatModel(),
        (title || '').trim() || pickLang('Nuova chat', 'New chat'),
      );
      setConversations(prev => [newConv, ...prev]);
      activeConvIdRef.current = newConv.id;
      setActiveConvId(newConv.id);
      setMessages([]);
      setLastTurnAgentMeta(null);
      setSidebarOpen(false);
      return newConv;
    } catch (e) {
      console.error('Errore creazione chat agente:', e);
      return null;
    }
  };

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

  const handleSaveTitle = async (id: string) => {
    if (!editTitleValue.trim()) return;
    try {
      await fetch(getApi(`/api/conversations/${id}`), {
        method: 'PATCH',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ title: editTitleValue.trim() }),
      });
      setConversations(prev => prev.map(c => (c.id === id ? { ...c, title: editTitleValue.trim() } : c)));
      setEditingTitleId(null);
    } catch (e) {
      console.error('Errore rinomina:', e);
    }
  };

  const fetchLiveWebContext = async (query: string): Promise<string> => {
    try {
      const res = await fetch(getApi(`/api/search?q=${encodeURIComponent(query)}`));
      if (res.ok) {
        const data = await res.json();
        if (data.results && data.results.trim()) {
          return data.results.trim();
        }
      }
    } catch {}

    try {
      const wikiRes = await fetch(
        `https://it.wikipedia.org/w/api.php?action=opensearch&search=${encodeURIComponent(query)}&limit=3&namespace=0&format=json&origin=*`,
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
    } catch {}
    return '';
  };

  const ensureActiveConversation = async (): Promise<string | null> => {
    if (activeConvIdRef.current) return activeConvIdRef.current;
    try {
      const newConv = await createConversationApi(getApi, getEffectiveChatModel());
      activeConvIdRef.current = newConv.id;
      setActiveConvId(newConv.id);
      setConversations(prev => [newConv, ...prev]);
      onConversationCreated?.(newConv.id);
      return newConv.id;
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

  const [pendingRouteConfirm, setPendingRouteConfirm] = useState<{
    decision: ChatRouteDecision;
    text: string;
    attachments: ChatAttachmentItem[];
    fromOverride: boolean;
  } | null>(null);
  const [routeBlockedNotice, setRouteBlockedNotice] = useState<string | null>(null);

  const chatSettingsForActive = useMemo(
    () => (getChatSettings ? getChatSettings(activeConvId) : settings),
    [getChatSettings, activeConvId, settings],
  );

  const activeServerLabel = useMemo(() => {
    const prov = status?.llm_provider || settings.llm_provider || 'local';
    if (prov === 'strata') return pickLang('Server Locale (API)', 'Local Server (API)');
    if (prov === 'api') return status?.provider_label || 'API Provider';
    return serverGpuName && serverGpuName !== 'PC Server' ? pickLang('Server GPU Locale', 'Local GPU Server') : pickLang('Server Locale', 'Local Server');
  }, [status?.llm_provider, status?.provider_label, settings.llm_provider, serverGpuName]);

  const routePreview = useMemo<ChatRouteDecision>(
    () =>
      decideChatRoute({
        preference: deviceTarget,
        text: inputText,
        attachments,
        webSearch: chatSettingsForActive.web_search === 'on',
        agentMode: chatSettingsForActive.agent_mode !== 'off',
        pcControl: chatSettingsForActive.pc_control === 'on',
        webgpuSupported: clientDevice.webgpuSupported,
        deviceVisionSupported: false,
        serverOnline: Boolean(status),
        engineOnline: Boolean(status?.engine_online),
        deviceName: clientDevice.name,
        serverName: activeServerLabel,
      }),
    [
      deviceTarget,
      inputText,
      attachments,
      chatSettingsForActive.web_search,
      chatSettingsForActive.agent_mode,
      chatSettingsForActive.pc_control,
      clientDevice.webgpuSupported,
      clientDevice.name,
      status,
      activeServerLabel,
    ],
  );

  const handleSendMessage = async (
    textToSend?: string,
    attachmentsOverride?: ChatAttachmentItem[],
    opts?: { confirmedDestinationChange?: boolean },
  ) => {
    const rawTyped = (textToSend ?? inputText).trim();
    const currentAttachments = attachmentsOverride ?? (textToSend ? [] : [...attachments]);
    if (!rawTyped && currentAttachments.length === 0) return;
    if (isStreaming) {
      // Turno in corso: se e' testo puro su una conversazione attiva, inietta al volo
      // nel turno corrente (mid-turn steering stile Antigravity) cosi l'agente integra
      // subito le info aggiuntive senza dover ricominciare; fallback in coda se il turno
      // si e' appena chiuso o ci sono allegati.
      if (!textToSend) {
        setInputText('');
        setAttachments([]);
      }
      if (activeConvId && rawTyped && currentAttachments.length === 0) {
        const noteId = `inj-${Date.now()}-${Math.random().toString(36).slice(2, 6)}`;
        setInjectedNotes(prev => [...prev, { id: noteId, text: rawTyped, applied: false }]);
        try {
          const res = await injectConversationContextApi(getApi, activeConvId, rawTyped);
          if (res?.injected) {
            return;
          }
        } catch {
          // fallback in coda se rete/endpoint fallisce
        }
        setInjectedNotes(prev => prev.filter(n => n.id !== noteId));
      }
      setQueuedMessages(prev => [
        ...prev,
        { id: `q-${Date.now()}-${prev.length}`, text: rawTyped, attachments: currentAttachments },
      ]);
      return;
    }
    const text = rawTyped || pickLang('Analizza questi allegati.', 'Analyze these attachments.');
    const chatSettings = getChatSettings ? getChatSettings(activeConvId) : settings;

    // Android On-Device LiteRT-LM (.litertlm, es. MedGemma 2 E4B): funziona 100% offline sul telefono
    const phoneLocalEnabled =
      isLocalLlmSupported() &&
      (() => {
        try {
          return localStorage.getItem('omnilocal_phone_local_llm') === '1';
        } catch {
          return false;
        }
      })();
    if (phoneLocalEnabled) {
      const llmStatus = getLocalLlmStatus();
      if (!llmStatus.loaded) {
        setRouteBlockedNotice(
          pickLang(
            'Modalità On-Device attiva, ma nessun file .litertlm è caricato. Vai in Impostazioni → Motore On-Device Telefono (LiteRT-LM) e carica il modello (es. MedGemma 2 E4B).',
            'On-Device mode is enabled, but no .litertlm file is loaded. Go to Settings → Phone On-Device Engine (LiteRT-LM) and load a model (e.g. MedGemma 2 E4B).',
          ),
        );
        return;
      }
      if (!textToSend) {
        setInputText('');
        setAttachments([]);
      }
      const targetConvIdLocal = activeConvId || 'local-phone';
      const userMsgLocal: Message = {
        id: `temp-${Date.now()}`,
        conversation_id: targetConvIdLocal,
        role: 'user',
        content: text,
        created_at: new Date().toISOString(),
      };
      setMessages(prev => [...prev, userMsgLocal]);
      setIsStreaming(true);
      setStreamingContent('');
      setStreamingReasoning('');
      setStreamingPlanSteps([]);
      setStreamingAgentMeta(null);
      setWebSearchProgress(`📱 ${llmStatus.modelName} (${llmStatus.backend || 'LiteRT-LM'} • offline)`);

      let streamedTxt = '';
      const controllerLocal = new AbortController();
      abortControllerRef.current = controllerLocal;
      const cancelNative = runLocalLlmPrompt(text, {
        systemPrompt: pickLang(
          'Sei Omniko in esecuzione 100% offline sul telefono tramite LiteRT-LM. Rispondi in italiano in modo chiaro, conciso e preciso.',
          'You are Omniko running 100% offline on this phone via LiteRT-LM. Reply clearly, concisely, and accurately.',
        ),
        resetConversation: messages.length === 0,
        onChunk: delta => {
          streamedTxt += delta;
          setStreamingContent(streamedTxt);
        },
        onDone: meta => {
          if (streamedTxt.trim()) {
            const assistantMsg: Message = {
              id: `asst-litert-${Date.now()}`,
              conversation_id: targetConvIdLocal,
              role: 'assistant',
              content: streamedTxt,
              reasoning_content: meta.elapsedMs
                ? `LiteRT-LM • ${meta.backend || llmStatus.backend} • ${(meta.elapsedMs / 1000).toFixed(1)}s`
                : undefined,
              model: `${meta.modelName || llmStatus.modelName} (On-Device)`,
              created_at: new Date().toISOString(),
            };
            setMessages(prev => [...prev, assistantMsg]);
          }
          setStreamingContent('');
          setStreamingReasoning('');
          setWebSearchProgress('');
          setIsStreaming(false);
          if (abortControllerRef.current === controllerLocal) abortControllerRef.current = null;
        },
        onError: errMsg => {
          setMessages(prev => [
            ...prev,
            {
              id: `err-litert-${Date.now()}`,
              conversation_id: targetConvIdLocal,
              role: 'assistant',
              content: `⚠️ **${pickLang('Errore LiteRT-LM on-device:', 'On-device LiteRT-LM error:')}** ${errMsg}`,
              model: llmStatus.modelName,
              created_at: new Date().toISOString(),
            },
          ]);
          setStreamingContent('');
          setStreamingReasoning('');
          setWebSearchProgress('');
          setIsStreaming(false);
          if (abortControllerRef.current === controllerLocal) abortControllerRef.current = null;
        },
      });
      controllerLocal.signal.addEventListener('abort', () => cancelNative(), { once: true });
      return;
    }

    // OL-10: decisione pura PRIMA di svuotare la bozza o fare chiamate di rete (es. createConversation).
    const routeDecision = decideChatRoute({
      preference: deviceTarget,
      text,
      attachments: currentAttachments,
      webSearch: chatSettings.web_search === 'on',
      agentMode: chatSettings.agent_mode !== 'off',
      pcControl: chatSettings.pc_control === 'on',
      webgpuSupported: clientDevice.webgpuSupported,
      deviceVisionSupported: false,
      serverOnline: Boolean(status),
      engineOnline: Boolean(status?.engine_online),
      deviceName: clientDevice.name,
      serverName: activeServerLabel,
      confirmedDestinationChange: Boolean(opts?.confirmedDestinationChange),
    });

    if (routeDecision.target === 'blocked') {
      const diag = status?.engine_error?.trim();
      const enrichedDecision: ChatRouteDecision =
        diag && (routeDecision.code === 'server_unreachable_confirm_device' || routeDecision.code === 'server_unreachable_blocked')
          ? {
              ...routeDecision,
              reason: `${routeDecision.reason} ${pickLang(`Dettaglio motore: ${diag} (verifica URL o API Key in Impostazioni → API e Provider).`, `Engine detail: ${diag} (check URL or API Key in Settings → API & Providers).`)}`,
            }
          : routeDecision;
      if (enrichedDecision.requiresConfirmation) {
        setPendingRouteConfirm({
          decision: enrichedDecision,
          text: rawTyped,
          attachments: currentAttachments,
          fromOverride: Boolean(textToSend),
        });
        setRouteBlockedNotice(null);
      } else {
        setPendingRouteConfirm(null);
        setRouteBlockedNotice(enrichedDecision.reason);
      }
      // Il rifiuto o blocco conserva sempre la bozza e gli allegati.
      return;
    }

    setPendingRouteConfirm(null);
    setRouteBlockedNotice(null);

    const { autoVoiceReply: liveAutoVoice, chatTtsRef: liveChatTtsRef, setSpeakingMsgId: liveSetSpeakingMsgId } = voiceBridgeRef.current;
    if (liveAutoVoice) {
      unlockSharedAudioSync();
      liveChatTtsRef.current?.stop();
      liveSetSpeakingMsgId(null);
    }

    const effectiveChatModel = getEffectiveChatModel();

    let targetConvId = activeConvId;
    if (!targetConvId) {
      if (routeDecision.target === 'device') {
        // Modalita' locale: non effettuare chiamate di rete inattese a /api/conversations.
        targetConvId = `local-conv-${Date.now()}`;
        activeConvIdRef.current = targetConvId;
        setActiveConvId(targetConvId);
        onConversationCreated?.(targetConvId);
      } else {
        try {
          const newConv = await createConversationApi(getApi, effectiveChatModel);
          targetConvId = newConv.id;
          activeConvIdRef.current = newConv.id;
          setActiveConvId(newConv.id);
          setConversations(prev => [newConv, ...prev]);
          onConversationCreated?.(newConv.id);
        } catch (err) {
          console.error(err);
          setRouteBlockedNotice(pickLang(`Impossibile creare la conversazione su ${serverGpuName}: server non raggiungibile.`, `Unable to create conversation on ${serverGpuName}: server unreachable.`));
          return;
        }
      }
    }

    setInputText('');
    if (!textToSend) setAttachments([]);

    const optimisticSuffix = currentAttachments
      .map(att => (att.kind === 'image' && att.data_url ? `![${att.name}](${att.data_url})` : `📎 \`${att.name}\``))
      .join('\n');
    const optimisticContent = optimisticSuffix ? `${text}\n\n${optimisticSuffix}` : text;

    const tempUserMsg: Message = {
      id: `temp-${Date.now()}`,
      conversation_id: targetConvId!,
      role: 'user',
      content: optimisticContent,
      created_at: new Date().toISOString(),
    };
    setMessages(prev => [...prev, tempUserMsg]);

    setIsStreaming(true);
    setStreamingContent('');
    setStreamingReasoning('');
    setStreamingPlanSteps([]);
    setStreamingAgentMeta(null);
    setWebSearchProgress(routeDecision.badgeLabel);

    let liveWebContext = '';
    if (routeDecision.target === 'device' && routeDecision.allowWebContextFetch) {
      liveWebContext = await fetchLiveWebContext(text);
    }

    const controller = new AbortController();
    abortControllerRef.current = controller;

    const shouldTryLocalWebGpu = routeDecision.target === 'device';

    if (shouldTryLocalWebGpu) {
      const localHistory = messages.slice(-8).map(m => ({
        role: m.role,
        content: m.content,
      }));
      const sysPrompt = liveWebContext
        ? pickLang(
            `Sei un assistente AI locale veloce in esecuzione su ${clientDevice.name}. Usa questi dati web solo se pertinenti:\n${liveWebContext}`,
            `You are a fast local AI assistant running on ${clientDevice.name}. Use these web snippets only if relevant:\n${liveWebContext}`,
          )
        : pickLang(
            `Sei un assistente AI locale veloce in esecuzione su ${clientDevice.name}. Rispondi in italiano con chiarezza.`,
            `You are a fast local AI assistant running on ${clientDevice.name}. Reply clearly and concisely.`,
          );
      const localUserPrompt = buildLocalUserPrompt(text, currentAttachments);
      let streamedLocal = '';
      const outcome = await runWebLlmStream({
        selectedModelId: selectedModel,
        messages: [
          { role: 'system', content: sysPrompt },
          ...localHistory,
          { role: 'user', content: localUserPrompt },
        ],
        temperature: chatSettings.temperature,
        maxTokens: Math.min(2048, chatSettings.max_tokens || 1024),
        signal: controller.signal,
        onProgress: msg => {
          if (activeConvIdRef.current === targetConvId && !controller.signal.aborted) {
            setWebSearchProgress(msg);
          }
        },
        onDelta: delta => {
          if (activeConvIdRef.current === targetConvId && !controller.signal.aborted) {
            streamedLocal += delta;
            setStreamingContent(streamedLocal);
          }
        },
      });

      const uiAction = resolveWebLlmUiAction({
        outcome,
        isSameConversation: activeConvIdRef.current === targetConvId,
        isHybrid: deviceTarget === 'hybrid',
        serverOnline: Boolean(status?.engine_online),
      });

      if (uiAction.action === 'discard_stale_chat') {
        if (abortControllerRef.current === controller) abortControllerRef.current = null;
        return;
      }

      if (uiAction.action === 'clear_only') {
        setStreamingContent('');
        setStreamingReasoning('');
        setWebSearchProgress('');
        setIsStreaming(false);
        if (abortControllerRef.current === controller) abortControllerRef.current = null;
        return;
      }

      if (uiAction.action === 'append_interrupted' || uiAction.action === 'append_completed') {
        const localAssistantMsg: Message = {
          id: `asst-local-${Date.now()}`,
          conversation_id: targetConvId!,
          role: 'assistant',
          content: uiAction.content,
          reasoning_content:
            chatSettings.reasoning_effort !== 'off'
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
        if (abortControllerRef.current === controller) abortControllerRef.current = null;
        return;
      }

      if (uiAction.action === 'append_error') {
        const httpsHint =
          !window.isSecureContext && status?.tailscale_dns
            ? pickLang(
                `\n\n💡 Apri \`https://${status.tailscale_dns}\` (con certificato Tailscale) per abilitare WebGPU e il riconoscimento modello hardware sul telefono.`,
                `\n\n💡 Open \`https://${status.tailscale_dns}\` (with Tailscale HTTPS) to enable WebGPU and hardware model detection on your phone.`,
              )
            : '';
        setMessages(prev => [
          ...prev,
          {
            id: `err-local-${Date.now()}`,
            conversation_id: targetConvId!,
            role: 'assistant',
            content: `⚠️ **${pickLang(`Impossibile eseguire il modello su ${clientDevice.name}:`, `Unable to run model on ${clientDevice.name}:`)}** ${uiAction.message}${httpsHint}`,
            model: selectedModel,
            created_at: new Date().toISOString(),
          },
        ]);
        setStreamingContent('');
        setStreamingReasoning('');
        setWebSearchProgress('');
        setIsStreaming(false);
        if (abortControllerRef.current === controller) abortControllerRef.current = null;
        return;
      }

      // Solo vero errore in modalita' Ibrido con server online -> fallback su PC.
      setWebSearchProgress(pickLang(`Fallback automatico su ${serverGpuName}...`, `Auto-fallback to ${serverGpuName}...`));
    }

    const openChatStream = (cid: string) =>
      openChatStreamApi(
        getApi,
        cid,
        {
          message: text,
          model: effectiveChatModel,
          web_search: chatSettings.web_search === 'on',
          agent_mode: chatSettings.agent_mode !== 'off',
          agent_access_level: chatSettings.agent_access_level || 'full',
          pc_control: chatSettings.pc_control === 'on',
          reasoning_effort: chatSettings.reasoning_effort,
          voice_mode: liveAutoVoice,
          persona: chatSettings.persona || 'default',
          attachments: currentAttachments.map(a => ({
            name: a.name,
            kind: a.kind,
            mime: a.mime,
            text_content: a.text_content,
            data_url: a.data_url,
            workspace_path: a.workspace_path,
          })),
        },
        controller.signal,
      );

    try {
      let response = await openChatStream(targetConvId!);

      if (response.status === 404) {
        try {
          const newConv = await createConversationApi(getApi, effectiveChatModel);
          targetConvId = newConv.id;
          setActiveConvId(newConv.id);
          onConversationCreated?.(newConv.id);
          fetchConversations();
          response = await openChatStream(newConv.id);
        } catch {}
      }

      if (!response.ok || !response.body) {
        throw new Error(pickLang(`Errore HTTP ${response.status}`, `HTTP error ${response.status}`));
      }

      let streamState = createInitialStreamState(performance.now());
      const activePersonaObj = (status?.personas || []).find(p => p.id === (chatSettings.persona || 'default'));
      const activePersonaVoice = activePersonaObj?.voice || '';
      const activePersonaVoiceStyle = activePersonaObj?.voice_style;

      let statsClosed = false;
      let lastStatsAt = 0;
      let statsTimer: number | null = null;
      const pushLiveStats = () => {
        if (statsClosed) return;
        lastStatsAt = performance.now();
        const elapsedS = Math.max(0.1, (performance.now() - streamState.streamStartMs) / 1000);
        const estTokens = Math.max(
          streamState.chunkUnits,
          Math.round((streamState.finalContent.length + streamState.finalReasoning.length + streamState.toolStreamChars) / 3.8),
        );
        setStreamingStats({
          elapsedS: Number(elapsedS.toFixed(1)),
          estTokens,
          tps: Number((estTokens / elapsedS).toFixed(1)),
        });
      };
      // Aggiorna le statistiche live al massimo ~4 volte al secondo (prima: a ogni token).
      const refreshLiveStats = () => {
        if (statsClosed) return;
        const now = performance.now();
        if (lastStatsAt === 0 || now - lastStatsAt >= 250) {
          if (statsTimer != null) {
            window.clearTimeout(statsTimer);
            statsTimer = null;
          }
          pushLiveStats();
          return;
        }
        if (statsTimer != null) return;
        statsTimer = window.setTimeout(() => {
          statsTimer = null;
          pushLiveStats();
        }, Math.max(16, 250 - (now - lastStatsAt)));
      };

      const streamMsgId = `asst-${Date.now()}`;
      if (liveAutoVoice) {
        liveSetSpeakingMsgId(streamMsgId);
        liveChatTtsRef.current = createStreamingTtsQueue(
          getApi,
          () => (streamState.streamAgentMeta?.voice_style?.speed || activePersonaVoiceStyle?.speed || 1.05),
          speaking => {
            if (!speaking) {
              liveSetSpeakingMsgId(prev => (prev === streamMsgId ? null : prev));
            }
          },
          () => liveSetSpeakingMsgId(prev => (prev === streamMsgId ? null : prev)),
          errMsg => setWebSearchProgress(errMsg),
          () => streamState.streamAgentMeta?.voice || activePersonaVoice || chatSettings.tts_voice || 'edge:it-IT-IsabellaNeural',
          () => chatSettings.voice_language || 'it',
          () => streamState.streamAgentMeta?.voice_style || activePersonaVoiceStyle,
          () => Boolean(activePersonaObj?.local_only),
        );
      }

      const allowReasoning = chatSettings.reasoning_effort !== 'off';
      await consumeSseJsonStream<ChatSseEvent>(response, data => {
        const step = reduceChatSseEvent(streamState, data, {
          allowReasoning,
          collectTtsSentences: Boolean(liveAutoVoice && liveChatTtsRef.current),
        });
        streamState = step.state;

        if (step.progressUpdated) setWebSearchProgress(streamState.progressText);
        if (step.agentUpdated && streamState.streamAgentMeta) {
          setStreamingAgentMeta(streamState.streamAgentMeta);
          setLastTurnAgentMeta(streamState.streamAgentMeta);
        }
        if (step.planUpdated) setStreamingPlanSteps(streamState.finalPlanSteps);
        if (step.toolsUpdated) setStreamingTools(streamState.finalTools);
        if (step.approvalsUpdated) setPendingApprovals(streamState.pendingApprovals);
        if (step.reasoningUpdated) setStreamingReasoning(streamState.finalReasoning);
        if (step.contentUpdated) setStreamingContent(streamState.finalContent);
        if (step.statsChanged) refreshLiveStats();

        if (liveAutoVoice && liveChatTtsRef.current && step.ttsSentences.length > 0) {
          for (const sentenceChunk of step.ttsSentences) {
            liveChatTtsRef.current.enqueue(sentenceChunk);
          }
        }

        if (data.type === 'user_injected') {
          const appliedNotes = Array.isArray(data.notes) ? data.notes : [];
          const convIdForInject = targetConvId;
          setInjectedNotes(prev => prev.map(n => ({ ...n, applied: true })));
          if (appliedNotes.length > 0 && convIdForInject) {
            setMessages(prev => [
              ...prev,
              ...appliedNotes.map((noteTxt, idx) => ({
                id: `inj-msg-${Date.now()}-${idx}`,
                conversation_id: convIdForInject,
                role: 'user' as const,
                content: `[Info aggiuntiva] ${noteTxt}`,
                created_at: new Date().toISOString(),
              })),
            ]);
          }
        }

        if (data.type === 'done') {
          const { message: assistantMsg, ttsTail } = buildFinalizedAssistantMessage(streamState, {
            msgId: streamMsgId,
            conversationId: targetConvId!,
            effectiveModel: effectiveChatModel,
            allowReasoning,
            nowMs: performance.now(),
          });
          setMessages(prev => [...prev, assistantMsg]);
          const resolvedAgentMeta = assistantMsg.agent_meta || null;
          setLastTurnAgentMeta(resolvedAgentMeta && resolvedAgentMeta.persona_id !== 'default' ? resolvedAgentMeta : null);
          setStreamingAgentMeta(null);
          setStreamingContent('');
          setStreamingReasoning('');
          setStreamingTools([]);
          setStreamingPlanSteps([]);
          statsClosed = true;
          if (statsTimer != null) {
            window.clearTimeout(statsTimer);
            statsTimer = null;
          }
          setStreamingStats(null);
          setWebSearchProgress('');
          setPendingApprovals([]);
          fetchConversations();
          void notifyCompletion('Omniko', pickLang('La risposta del modello è pronta nella chat corrente.', 'The model response is ready in the current chat.'));
          if (liveAutoVoice && liveChatTtsRef.current && ttsTail) {
            liveChatTtsRef.current.enqueue(ttsTail);
          }
        }
      });

      if (!streamState.gotDone) {
        const { message: fallbackMsg } = buildFinalizedAssistantMessage(streamState, {
          msgId: streamMsgId,
          conversationId: targetConvId!,
          effectiveModel: effectiveChatModel,
          allowReasoning,
          nowMs: performance.now(),
        });
        setMessages(prev => [...prev, fallbackMsg]);
        setStreamingContent('');
        setStreamingReasoning('');
        setStreamingTools([]);
        setStreamingPlanSteps([]);
        setStreamingStats(null);
      }
    } catch (err: any) {
      if (err.name !== 'AbortError') {
        const errMsg = String(err?.message || '');
        const isLikelyBackgroundOrNetworkDrop =
          (typeof document !== 'undefined' && document.visibilityState === 'hidden') ||
          err instanceof TypeError ||
          /network\s*error|failed to fetch|load failed|networkerror|err_network|socket|connection/i.test(errMsg);

        let recovered = false;
        if (isLikelyBackgroundOrNetworkDrop && targetConvId && !controller.signal.aborted) {
          // Su Android/mobile l'app messa in background sospende lo stream HTTP/SSE,
          // ma il server continua il task in background e salva il risultato su DB.
          recovered = await recoverActiveConversationTask(targetConvId, controller.signal);
        }

        if (!recovered && !controller.signal.aborted) {
          console.error('Errore streaming:', err);
          const errText = err?.message ? String(err.message) : pickLang('Connessione interrotta con il server GPU', 'Connection lost with GPU server');
          setMessages(prev => [
            ...prev,
            {
              id: `err-${Date.now()}`,
              conversation_id: targetConvId!,
              role: 'assistant',
              content: pickLang(
                `⚠️ **Errore connessione server GPU:** ${errText}. Riprova tra qualche secondo (il modello potrebbe essere in ricaricamento in VRAM).`,
                `⚠️ **GPU server connection error:** ${errText}. Retry in a few seconds (the model may be reloading into VRAM).`,
              ),
              model: effectiveChatModel,
              created_at: new Date().toISOString(),
            },
          ]);
          setStreamingContent('');
          setStreamingReasoning('');
          setStreamingTools([]);
          setStreamingPlanSteps([]);
          setStreamingStats(null);
          setWebSearchProgress('');
        }
      }
    } finally {
      setIsStreaming(false);
      setInjectedNotes([]);
      setWebSearchProgress('');
      abortControllerRef.current = null;
      fetchStatus();
    }
  };

  const removeQueuedMessage = useCallback((id: string) => {
    setQueuedMessages(prev => prev.filter(q => q.id !== id));
  }, []);

  // Drain della coda: appena un turno finisce, parte il messaggio accodato.
  useEffect(() => {
    if (isStreaming) {
      drainLockRef.current = false;
      return;
    }
    if (queuedMessages.length === 0 || !activeConvId || drainLockRef.current) return;
    drainLockRef.current = true;
    const [next, ...rest] = queuedMessages;
    setQueuedMessages(rest);
    void handleSendMessage(next.text, next.attachments);
    // handleSendMessage si ricrea a ogni render: niente dipendenza da essa.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isStreaming, queuedMessages, activeConvId]);

  const sendBtwMessage = useCallback(async (rawText: string) => {
    const text = (rawText || '').trim();
    if (!text || btwStreaming) return;
    setBtwOpen(true);
    const model = getEffectiveChatModel();
    if (!btwConvIdRef.current) {
      try {
        const conv = await createConversationApi(getApi, model, pickLang('[BTW] Domande a lato', '[BTW] Side questions'));
        btwConvIdRef.current = conv.id;
      } catch (err) {
        console.error('Creazione conversazione /btw fallita:', err);
        return;
      }
    }
    const convId = btwConvIdRef.current;
    setBtwMessages(prev => [
      ...prev,
      {
        id: `btw-user-${Date.now()}`, conversation_id: convId, role: 'user',
        content: text, created_at: new Date().toISOString(),
      } as Message,
    ]);
    setBtwStreaming(true);
    setBtwStreamingContent('');
    const controller = new AbortController();
    btwAbortRef.current = controller;
    let finalContent = '';
    // Snapshot compatto della chat principale attiva (ultimi messaggi + bozza in corso)
    // cosi /btw risponde conoscendo davvero il contesto di cui stai parlando.
    const recentMain = messages.slice(-6).map(m => {
      const who = m.role === 'user' ? pickLang('Utente', 'User') : pickLang('Assistente', 'Assistant');
      return `${who}: ${(m.content || '').slice(0, 550)}`;
    });
    if (streamingContent.trim()) {
      recentMain.push(`${pickLang('Assistente (in generazione ora)', 'Assistant (streaming now)')}: ${streamingContent.trim().slice(0, 700)}`);
    }
    const contextSnapshot = recentMain.join('\n\n').slice(0, 4000);
    try {
      const response = await openChatStreamApi(getApi, convId, {
        message: text,
        model,
        web_search: chatSettingsForActive.web_search === 'on',
        agent_mode: false,
        agent_access_level: chatSettingsForActive.agent_access_level || 'full',
        reasoning_effort: chatSettingsForActive.reasoning_effort,
        voice_mode: false,
        context_snapshot: contextSnapshot || undefined,
        attachments: [],
      }, controller.signal);
      if (!response.ok || !response.body) throw new Error(pickLang(`Errore HTTP ${response.status}`, `HTTP error ${response.status}`));
      await consumeSseJsonStream<ChatSseEvent>(response, data => {
        if (data.type === 'content') {
          finalContent += data.delta;
          setBtwStreamingContent(finalContent);
        } else if (data.type === 'error') {
          finalContent += (finalContent ? '\n\n' : '') + `⚠️ ${data.error || pickLang('Errore.', 'Error.')}`;
          setBtwStreamingContent(finalContent);
        } else if (data.type === 'done') {
          finalContent = data.content || finalContent;
        }
      });
    } catch (err) {
      if ((err as any)?.name !== 'AbortError') {
        finalContent += (finalContent ? '\n\n' : '') + pickLang('⚠️ Errore di rete nella corsia /btw.', '⚠️ Network error in /btw side thread.');
      }
    } finally {
      setBtwStreaming(false);
      setBtwStreamingContent('');
      btwAbortRef.current = null;
      if (finalContent.trim()) {
        setBtwMessages(prev => [
          ...prev,
          {
            id: `btw-asst-${Date.now()}`, conversation_id: convId, role: 'assistant',
            content: finalContent, created_at: new Date().toISOString(),
          } as Message,
        ]);
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [btwStreaming, getApi, getEffectiveChatModel, chatSettingsForActive.web_search, chatSettingsForActive.agent_access_level, chatSettingsForActive.reasoning_effort]);

  const stopBtwStreaming = useCallback(() => {
    btwAbortRef.current?.abort();
  }, []);

  const handleStopStreaming = () => {
    // Ferma esplicitamente sia l'eventuale task computer_control sia la generazione
    // attiva lato server: in questo modo una disconnessione di rete (es. 4G/Tailscale)
    // non tronca la risposta, mentre il tasto Stop la interrompe subito.
    void fetch(getApi('/api/agent/computer/stop'), { method: 'POST' }).catch(() => {});
    if (activeConvIdRef.current) {
      void fetch(getApi(`/api/conversations/${activeConvIdRef.current}/stop`), { method: 'POST' }).catch(() => {});
    }
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      setIsStreaming(false);
    }
  };

  const deleteMessagesFromServer = useCallback(async (msgId: string): Promise<boolean> => {
    const idx = messages.findIndex(m => m.id === msgId);
    let targetId = msgId;
    if (msgId.startsWith('optimistic-') && activeConvId) {
      try {
        const convRes = await fetch(getApi(`/api/conversations/${activeConvId}`));
        if (convRes.ok) {
          const convData = await convRes.json();
          const serverMsgs: any[] = Array.isArray(convData?.messages) ? convData.messages : [];
          const localMsg = idx >= 0 ? messages[idx] : null;
          const matched =
            (idx >= 0 && serverMsgs[idx] && serverMsgs[idx].role === localMsg?.role && serverMsgs[idx].content === localMsg?.content
              ? serverMsgs[idx]
              : [...serverMsgs].reverse().find(m => m.role === localMsg?.role && m.content === localMsg?.content)) || null;
          if (matched?.id) targetId = String(matched.id);
        }
      } catch {
        /* fallback locale se offline */
      }
    }
    if (targetId.startsWith('optimistic-')) {
      if (idx >= 0) setMessages(prev => prev.slice(0, idx));
      return true;
    }
    if (!activeConvId) return false;
    try {
      const res = await fetch(getApi(`/api/conversations/${activeConvId}/messages/${targetId}`), { method: 'DELETE' });
      if (!res.ok) return false;
      if (idx >= 0) setMessages(prev => prev.slice(0, idx));
      fetchConversations();
      return true;
    } catch {
      return false;
    }
  }, [activeConvId, messages, getApi, fetchConversations]);

  const handleRegenerate = useCallback(async () => {
    if (isStreaming || !activeConvId) return;
    let lastUserIdx = -1;
    for (let i = messages.length - 1; i >= 0; i--) {
      if (messages[i].role === 'user') { lastUserIdx = i; break; }
    }
    if (lastUserIdx < 0) return;
    const lastUser = messages[lastUserIdx];
    if (!lastUser.content.trim()) return;
    const ok = await deleteMessagesFromServer(lastUser.id);
    if (!ok) return;
    handleSendMessage(lastUser.content);
  }, [isStreaming, activeConvId, messages, deleteMessagesFromServer, handleSendMessage]);

  const handleEditMessage = useCallback(async (msg: Message) => {
    if (isStreaming) return;
    setInputText(msg.content);
    chatInputRef.current?.focus();
    await deleteMessagesFromServer(msg.id);
  }, [isStreaming, deleteMessagesFromServer]);

  const handleDeleteMessage = useCallback(async (msg: Message) => {
    if (isStreaming) return;
    await deleteMessagesFromServer(msg.id);
  }, [isStreaming, deleteMessagesFromServer]);

  const handleExportChat = useCallback(() => {
    if (messages.length === 0) return;
    const title = conversations.find(c => c.id === activeConvId)?.title || 'Omniko Chat';
    const lines: string[] = [
      `# ${title}`,
      '',
      pickLang(
        `*Esportato da Omniko — ${new Date().toLocaleString('it-IT')}*`,
        `*Exported from Omniko — ${new Date().toLocaleString('en-US')}*`,
      ),
      '',
    ];
    for (const m of messages) {
      lines.push(`## ${m.role === 'user' ? pickLang('Utente', 'User') : pickLang('Assistente', 'Assistant')}`, '', m.content, '');
    }
    const blob = new Blob([lines.join('\n')], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${title.replace(/[^\w\s-]/g, '').trim().replace(/\s+/g, '-').toLowerCase() || 'chat'}.md`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  }, [messages, conversations, activeConvId]);

  /** Human-in-the-loop: approva o nega un'azione sensibile dell'agente. */
  const resolveApproval = useCallback(
    async (callId: string, approve: boolean, session = false) => {
      recentResolvedApprovalsRef.current[callId] = Date.now();
      setPendingApprovals(prev => prev.filter(a => a.call_id !== callId));
      try {
        await apiJson(getApi, `/api/agent/approve/${callId}`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ approve, session }),
        });
      } catch {
        // Backend non raggiungibile: il server fallisce comunque in fail-closed.
      }
    },
    [getApi],
  );

  const confirmPendingRoute = () => {
    const pending = pendingRouteConfirm;
    if (!pending) return;
    setPendingRouteConfirm(null);
    void handleSendMessage(
      pending.fromOverride ? pending.text : undefined,
      pending.fromOverride ? pending.attachments : undefined,
      { confirmedDestinationChange: true },
    );
  };

  const cancelPendingRoute = () => {
    setPendingRouteConfirm(null);
  };

  const dismissRouteBlockedNotice = () => {
    setRouteBlockedNotice(null);
  };

  return {
    conversations,
    activeConvId,
    messages,
    inputText,
    setInputText,
    isStreaming,
    streamingContent,
    streamingReasoning,
    streamingTools,
    streamingPlanSteps,
    streamingStats,
    streamingAgentMeta,
    lastTurnAgentMeta,
    clearLastTurnAgentMeta: () => setLastTurnAgentMeta(null),
    expandedTools,
    setExpandedTools,
    webSearchProgress,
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
    attachments,
    addAttachments,
    removeAttachment,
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
    extensionClip,
    attachExtensionClip,
    dismissExtensionClip,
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
    handleStopStreaming,
    handleRegenerate,
    handleEditMessage,
    handleDeleteMessage,
    handleFeedbackMessage: async (msgId: string, rating: 'up' | 'down' | 'none') => {
      const cid = activeConvIdRef.current;
      if (!cid || !msgId) return;
      setMessages(prev =>
        prev.map(m => (m.id === msgId ? { ...m, feedback: rating === 'none' ? null : rating } : m)),
      );
      try {
        await fetch(getApi(`/api/conversations/${encodeURIComponent(cid)}/messages/${encodeURIComponent(msgId)}/feedback`), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ rating }),
        });
      } catch (e) {
        console.error('Errore invio feedback:', e);
      }
    },
    handleForkFromMessage: async (msgId: string) => {
      const cid = activeConvIdRef.current;
      if (!cid || !msgId) return;
      try {
        const res = await fetch(getApi(`/api/conversations/${encodeURIComponent(cid)}/fork`), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ up_to_message_id: msgId }),
        });
        if (!res.ok) return;
        const data = await res.json();
        const forked = data?.conversation;
        if (forked?.id) {
          await fetchConversations();
          await loadConversation(forked.id);
        }
      } catch (e) {
        console.error('Errore fork chat:', e);
      }
    },
    handleExportChat,
    routePreview,
    pendingRouteConfirm,
    routeBlockedNotice,
    confirmPendingRoute,
    cancelPendingRoute,
    dismissRouteBlockedNotice,
  };
}
