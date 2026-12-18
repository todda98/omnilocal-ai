import React, { useCallback, useEffect, useRef, useState } from 'react';
import type {
  AgentMeta,
  ChatAttachmentItem,
  Conversation,
  ExtensionClipItem,
  GlobalSettings,
  Message,
  MessageTelemetry,
  PlanStepItem,
  ServerStatus,
  ToolEvent,
} from '../types';
import { createStreamingTtsQueue, type StreamingTtsQueue, unlockSharedAudioSync } from '../lib/ttsPlayer';
import { runWebLlmStream, type ClientHardwareInfo } from '../lib/webllm';
import { createConversationApi, openChatStreamApi, apiJson, type ApiUrlResolver } from '../lib/api';
import { consumeSseJsonStream, type ChatSseEvent } from '../lib/sse';
import { notifyCompletion } from '../lib/notifications';
import type { VoiceLiveTurnResult } from '../hooks/useVoiceLiveSession';
import { imageFileToResizedDataUrl } from '../lib/imageResize';

export function useChat(deps: {
  getApi: ApiUrlResolver;
  settings: GlobalSettings;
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
  }, []);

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
    try {
      const res = await fetch(getApi(`/api/conversations/${id}`));
      if (res.ok) {
        const data = await res.json();
        const loadedMsgs: Message[] = data.messages || [];
        setActiveConvId(id);
        setMessages(loadedMsgs);
        const lastAsstWithMeta = [...loadedMsgs].reverse().find(m => m.role === 'assistant' && m.agent_meta);
        setLastTurnAgentMeta(lastAsstWithMeta?.agent_meta || null);
        if (data.model && (settings.llm_provider || 'local') === 'local') {
          setSelectedModel(data.model);
        }
        setSidebarOpen(false);
      }
    } catch (e) {
      console.error('Errore load conversazione:', e);
      // Feedback visibile: senza, il tap sembrava "non aprire niente".
      alert('Impossibile aprire la chat: connessione al server fallita. Controlla la connessione e riprova.');
    }
  };

  const handleNewChat = async () => {
    try {
      const newConv = await createConversationApi(getApi, getEffectiveChatModel());
      setConversations(prev => [newConv, ...prev]);
      setActiveConvId(newConv.id);
      setMessages([]);
      setLastTurnAgentMeta(null);
      setSidebarOpen(false);
    } catch (e) {
      console.error('Errore creazione chat:', e);
    }
  };

  // Apre una NUOVA chat vuota dedicata a un agente/persona (titolo = suo nome):
  // prima il click cambiava solo l'impostazione restando nella chat gia' aperta.
  const handleNewChatForPersona = async (_personaId: string, title?: string) => {
    try {
      const newConv = await createConversationApi(
        getApi,
        getEffectiveChatModel(),
        (title || '').trim() || 'Nuova chat',
      );
      setConversations(prev => [newConv, ...prev]);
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
    if (activeConvId) return activeConvId;
    try {
      const newConv = await createConversationApi(getApi, getEffectiveChatModel());
      setActiveConvId(newConv.id);
      setConversations(prev => [newConv, ...prev]);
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

  const handleSendMessage = async (textToSend?: string, attachmentsOverride?: ChatAttachmentItem[]) => {
    const rawTyped = (textToSend || inputText).trim();
    const currentAttachments = attachmentsOverride ?? (textToSend ? [] : [...attachments]);
    if (!rawTyped && currentAttachments.length === 0) return;
    if (isStreaming) {
      // Turno in corso: accoda invece di scartare il messaggio (l'utente puo'
      // scrivere correzioni/integrazioni senza aspettare la fine).
      setQueuedMessages(prev => [
        ...prev,
        { id: `q-${Date.now()}-${prev.length}`, text: rawTyped, attachments: currentAttachments },
      ]);
      if (!textToSend) {
        setInputText('');
        setAttachments([]);
      }
      return;
    }
    const text = rawTyped || 'Analizza questi allegati.';
    const { autoVoiceReply: liveAutoVoice, chatTtsRef: liveChatTtsRef, setSpeakingMsgId: liveSetSpeakingMsgId } = voiceBridgeRef.current;
    if (liveAutoVoice) {
      unlockSharedAudioSync();
      liveChatTtsRef.current?.stop();
      liveSetSpeakingMsgId(null);
    }

    const effectiveChatModel = getEffectiveChatModel();

    let targetConvId = activeConvId;
    if (!targetConvId) {
      try {
        const newConv = await createConversationApi(getApi, effectiveChatModel);
        targetConvId = newConv.id;
        setActiveConvId(newConv.id);
        setConversations(prev => [newConv, ...prev]);
      } catch (err) {
        console.error(err);
        return;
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
    setWebSearchProgress('');

    let liveWebContext = '';
    if (deviceTarget === 'device' && settings.web_search === 'on') {
      liveWebContext = await fetchLiveWebContext(text);
    }

    const controller = new AbortController();
    abortControllerRef.current = controller;

    const shouldTryLocalWebGpu =
      deviceTarget === 'device' ||
      (deviceTarget === 'hybrid' &&
        (!status?.engine_online || (clientDevice.webgpuSupported && settings.web_search !== 'on' && text.length < 180)));

    if (shouldTryLocalWebGpu) {
      try {
        const localHistory = messages.slice(-8).map(m => ({
          role: m.role,
          content: m.content,
        }));
        const sysPrompt = liveWebContext
          ? `Sei un assistente AI locale veloce in esecuzione su ${clientDevice.name}. Usa questi dati web solo se pertinenti:\n${liveWebContext}`
          : `Sei un assistente AI locale veloce in esecuzione su ${clientDevice.name}. Rispondi in italiano con chiarezza.`;
        let streamedLocal = '';
        const finalLocal = await runWebLlmStream({
          selectedModelId: selectedModel,
          messages: [
            { role: 'system', content: sysPrompt },
            ...localHistory,
            { role: 'user', content: text },
          ],
          temperature: settings.temperature,
          maxTokens: Math.min(2048, settings.max_tokens || 1024),
          signal: controller.signal,
          onProgress: msg => setWebSearchProgress(msg),
          onDelta: delta => {
            streamedLocal += delta;
            setStreamingContent(streamedLocal);
          },
        });
        const localAssistantMsg: Message = {
          id: `asst-local-${Date.now()}`,
          conversation_id: targetConvId!,
          role: 'assistant',
          content: finalLocal || streamedLocal || '⚠️ Nessun token generato on-device.',
          reasoning_content:
            settings.reasoning_effort !== 'off'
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
        abortControllerRef.current = null;
        return;
      } catch (localErr: any) {
        if (deviceTarget === 'device') {
          const msg = localErr?.message || 'Errore esecuzione WebGPU locale.';
          const httpsHint =
            !window.isSecureContext && status?.tailscale_dns
              ? `\n\n💡 Apri \`https://${status.tailscale_dns}\` (con certificato Tailscale) per abilitare WebGPU e il riconoscimento modello hardware sul telefono.`
              : '';
          setMessages(prev => [
            ...prev,
            {
              id: `err-local-${Date.now()}`,
              conversation_id: targetConvId!,
              role: 'assistant',
              content: `⚠️ **Impossibile eseguire il modello su ${clientDevice.name}:** ${msg}${httpsHint}`,
              model: selectedModel,
              created_at: new Date().toISOString(),
            },
          ]);
          setStreamingContent('');
          setStreamingReasoning('');
          setWebSearchProgress('');
          setIsStreaming(false);
          abortControllerRef.current = null;
          return;
        }
        setWebSearchProgress(`Fallback automatico su ${serverGpuName}...`);
      }
    }

    const openChatStream = (cid: string) =>
      openChatStreamApi(
        getApi,
        cid,
        {
          message: text,
          model: effectiveChatModel,
          web_search: settings.web_search === 'on',
          agent_mode: settings.agent_mode !== 'off',
          agent_access_level: settings.agent_access_level || 'full',
          pc_control: settings.pc_control === 'on',
          reasoning_effort: settings.reasoning_effort,
          voice_mode: liveAutoVoice,
          attachments: currentAttachments.map(a => ({
            name: a.name,
            kind: a.kind,
            mime: a.mime,
            text_content: a.text_content,
            data_url: a.data_url,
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
          fetchConversations();
          response = await openChatStream(newConv.id);
        } catch {}
      }

      if (!response.ok || !response.body) {
        throw new Error(`Errore HTTP ${response.status}`);
      }

      let finalContent = '';
      let finalReasoning = '';
      let finalTools: ToolEvent[] = [];
      let finalPlanSteps: PlanStepItem[] = [];
      let streamAgentMeta: AgentMeta | null = null;
      const activePersonaObj = (status?.personas || []).find(p => p.id === (settings.persona || 'default'));
      const activePersonaVoice = activePersonaObj?.voice || '';
      const activePersonaVoiceStyle = activePersonaObj?.voice_style;
      let gotDone = false;
      const streamStartMs = performance.now();
      let chunkUnits = 0;
      let toolStreamChars = 0;

      let statsClosed = false;
      let lastStatsAt = 0;
      let statsTimer: number | null = null;
      const pushLiveStats = () => {
        if (statsClosed) return;
        lastStatsAt = performance.now();
        const elapsedS = Math.max(0.1, (performance.now() - streamStartMs) / 1000);
        const estTokens = Math.max(
          chunkUnits,
          Math.round((finalContent.length + finalReasoning.length + toolStreamChars) / 3.8),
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

      let ttsSentenceBuf = '';
      const streamMsgId = `asst-${Date.now()}`;
      if (liveAutoVoice) {
        liveSetSpeakingMsgId(streamMsgId);
        liveChatTtsRef.current = createStreamingTtsQueue(
          getApi,
          () => (streamAgentMeta?.voice_style?.speed || activePersonaVoiceStyle?.speed || 1.05),
          speaking => {
            if (!speaking) {
              liveSetSpeakingMsgId(prev => (prev === streamMsgId ? null : prev));
            }
          },
          () => liveSetSpeakingMsgId(prev => (prev === streamMsgId ? null : prev)),
          errMsg => setWebSearchProgress(errMsg),
          () => streamAgentMeta?.voice || activePersonaVoice || settings.tts_voice || 'edge:it-IT-IsabellaNeural',
          () => settings.voice_language || 'it',
          () => streamAgentMeta?.voice_style || activePersonaVoiceStyle,
        );
      }

      await consumeSseJsonStream<ChatSseEvent>(response, data => {
        if (data.type === 'status') {
          setWebSearchProgress(data.message || '');
        } else if (data.type === 'agent_handoff' && data.agent_meta) {
          streamAgentMeta = data.agent_meta;
          setStreamingAgentMeta(data.agent_meta);
          setLastTurnAgentMeta(data.agent_meta);
        } else if (data.type === 'plan_steps' && Array.isArray(data.steps)) {
          finalPlanSteps = data.steps;
          setStreamingPlanSteps(data.steps);
        } else if (data.type === 'tool_progress') {
          if (data.message) {
            setWebSearchProgress(data.message);
            refreshLiveStats();
          } else {
            const deltaChars = Number(data.delta_chars || 0);
            toolStreamChars += Math.max(0, deltaChars);
            chunkUnits += Math.max(1, Math.round(deltaChars / 4));
            const kb = (Math.max(Number(data.total_chars || 0), 0) / 1024).toFixed(1);
            const fnName = data.name || 'tool';
            setWebSearchProgress(`Generazione ${fnName} (${kb} KB)...`);
            refreshLiveStats();
          }
        } else if (data.type === 'tool_call') {
          setWebSearchProgress(`Esecuzione tool PC: ${data.name}...`);
          finalTools = [
            ...finalTools,
            {
              id: data.id,
              step: data.step,
              name: data.name,
              arguments: data.arguments || {},
              status: 'running',
            },
          ];
          setStreamingTools([...finalTools]);
          refreshLiveStats();
        } else if (data.type === 'tool_approval_required') {
          // Agent safety: il modello vuole eseguire un'azione sensibile e serve
          // l'approvazione esplicita dell'utente (human-in-the-loop).
          setPendingApprovals(prev =>
            prev.some(a => a.call_id === data.call_id)
              ? prev
              : [...prev, { call_id: data.call_id, tool: data.tool, arguments: data.arguments || {} }],
          );
        } else if (data.type === 'tool_result') {
          const idx = finalTools.findIndex(t => t.id === data.id);
          const updated: ToolEvent = {
            ...(idx >= 0 ? finalTools[idx] : { id: data.id, name: data.name || '' }),
            result_preview: data.result,
            duration_ms: data.duration_ms,
            ok: data.ok,
            status: data.ok ? 'done' : 'error',
          };
          if (idx >= 0) {
            finalTools[idx] = updated;
          } else {
            finalTools.push(updated);
          }
          finalTools = [...finalTools];
          setStreamingTools(finalTools);
          refreshLiveStats();
        } else if (data.type === 'reasoning') {
          if (settings.reasoning_effort !== 'off') {
            finalReasoning += data.delta;
            chunkUnits += 1;
            setStreamingReasoning(finalReasoning);
            refreshLiveStats();
          }
        } else if (data.type === 'content') {
          setWebSearchProgress('');
          finalContent += data.delta;
          chunkUnits += 1;
          setStreamingContent(finalContent);
          refreshLiveStats();
          if (liveAutoVoice && liveChatTtsRef.current) {
            ttsSentenceBuf += data.delta;
            while (true) {
              const match = ttsSentenceBuf.match(/^([\s\S]{18,}?(?:[.!?]+(?:\s+|$)|\n+))/);
              if (!match) break;
              const sentenceChunk = match[1];
              ttsSentenceBuf = ttsSentenceBuf.slice(sentenceChunk.length);
              liveChatTtsRef.current.enqueue(sentenceChunk);
            }
          }
        } else if (data.type === 'error') {
          setWebSearchProgress('');
          setPendingApprovals([]);
          finalContent += (finalContent ? '\n\n' : '') + `⚠️ ${data.error || 'Errore durante la generazione.'}`;
          setStreamingContent(finalContent);
        } else if (data.type === 'done') {
          gotDone = true;
          const elapsedFallback = Number(Math.max(0.1, (performance.now() - streamStartMs) / 1000).toFixed(2));
          const estTokensFallback = Math.max(
            chunkUnits,
            Math.round((finalContent.length + finalReasoning.length + toolStreamChars) / 3.8),
          );
          const resolvedTelemetry: MessageTelemetry = data.telemetry || {
            duration_s: elapsedFallback,
            completion_tokens: estTokensFallback,
            tokens_per_sec: Number((estTokensFallback / Math.max(0.1, elapsedFallback)).toFixed(1)),
          };
          const resolvedAgentMeta = data.agent_meta || streamAgentMeta || null;
          const assistantMsg: Message = {
            id: streamMsgId,
            conversation_id: targetConvId!,
            role: 'assistant',
            content: data.content || finalContent,
            reasoning_content: settings.reasoning_effort !== 'off' ? data.reasoning || finalReasoning : undefined,
            tool_events: data.tool_events && data.tool_events.length > 0 ? data.tool_events : finalTools,
            plan_steps: data.plan_steps && data.plan_steps.length > 0 ? data.plan_steps : finalPlanSteps,
            telemetry: resolvedTelemetry,
            agent_meta: resolvedAgentMeta,
            model: data.model || effectiveChatModel,
            created_at: new Date().toISOString(),
          };
          setMessages(prev => [...prev, assistantMsg]);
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
          void notifyCompletion('OmniLocal AI', 'La risposta del modello è pronta nella chat corrente.');
          if (liveAutoVoice && liveChatTtsRef.current) {
            const tail = ttsSentenceBuf.trim();
            ttsSentenceBuf = '';
            if (tail) {
              liveChatTtsRef.current.enqueue(tail);
            } else if (!finalContent.trim() && data.content) {
              liveChatTtsRef.current.enqueue(data.content);
            }
          }
        }
      });

      if (!gotDone) {
        const elapsedFallback = Number(Math.max(0.1, (performance.now() - streamStartMs) / 1000).toFixed(2));
        setMessages(prev => [
          ...prev,
          {
            id: streamMsgId,
            conversation_id: targetConvId!,
            role: 'assistant',
            content:
              finalContent.trim() ||
              '⚠️ Lo stream si è chiuso in modo imprevisto prima del completamento. Riprova o controlla i log del backend.',
            reasoning_content: settings.reasoning_effort !== 'off' ? finalReasoning || undefined : undefined,
            tool_events: finalTools,
            plan_steps: finalPlanSteps,
            telemetry: {
              duration_s: elapsedFallback,
              completion_tokens: Math.max(chunkUnits, Math.round(finalContent.length / 3.8)),
              tokens_per_sec: Number((Math.max(chunkUnits, 1) / Math.max(0.1, elapsedFallback)).toFixed(1)),
            },
            model: effectiveChatModel,
            created_at: new Date().toISOString(),
          },
        ]);
        setStreamingContent('');
        setStreamingReasoning('');
        setStreamingTools([]);
        setStreamingPlanSteps([]);
        setStreamingStats(null);
      }
    } catch (err: any) {
      if (err.name !== 'AbortError') {
        console.error('Errore streaming:', err);
        const errText = err?.message ? String(err.message) : 'Connessione interrotta con il server GPU';
        setMessages(prev => [
          ...prev,
          {
            id: `err-${Date.now()}`,
            conversation_id: targetConvId!,
            role: 'assistant',
            content: `⚠️ **Errore connessione server GPU:** ${errText}. Riprova tra qualche secondo (il modello potrebbe essere in ricaricamento in VRAM).`,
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
    } finally {
      setIsStreaming(false);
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
        const conv = await createConversationApi(getApi, model, '[BTW] Domande a lato');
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
    try {
      const response = await openChatStreamApi(getApi, convId, {
        message: text,
        model,
        web_search: settings.web_search === 'on',
        agent_mode: false,
        agent_access_level: settings.agent_access_level || 'full',
        reasoning_effort: settings.reasoning_effort,
        voice_mode: false,
        attachments: [],
      }, controller.signal);
      if (!response.ok || !response.body) throw new Error(`Errore HTTP ${response.status}`);
      await consumeSseJsonStream<ChatSseEvent>(response, data => {
        if (data.type === 'content') {
          finalContent += data.delta;
          setBtwStreamingContent(finalContent);
        } else if (data.type === 'error') {
          finalContent += (finalContent ? '\n\n' : '') + `⚠️ ${data.error || 'Errore.'}`;
          setBtwStreamingContent(finalContent);
        } else if (data.type === 'done') {
          finalContent = data.content || finalContent;
        }
      });
    } catch (err) {
      if ((err as any)?.name !== 'AbortError') {
        finalContent += (finalContent ? '\n\n' : '') + '⚠️ Errore di rete nella corsia /btw.';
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
  }, [btwStreaming, getApi, getEffectiveChatModel, settings.web_search, settings.agent_access_level, settings.reasoning_effort]);

  const stopBtwStreaming = useCallback(() => {
    btwAbortRef.current?.abort();
  }, []);

  const handleStopStreaming = () => {
    // Ferma anche l'eventuale task computer_control lato server: l'abort del
    // fetch da solo non interrompe il loop autonomo gia' avviato.
    void fetch(getApi('/api/agent/computer/stop'), { method: 'POST' }).catch(() => {});
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      setIsStreaming(false);
    }
  };

  const deleteMessagesFromServer = useCallback(async (msgId: string): Promise<boolean> => {
    if (msgId.startsWith('optimistic-')) {
      const idx = messages.findIndex(m => m.id === msgId);
      if (idx >= 0) setMessages(prev => prev.slice(0, idx));
      return true;
    }
    if (!activeConvId) return false;
    try {
      const res = await fetch(getApi(`/api/conversations/${activeConvId}/messages/${msgId}`), { method: 'DELETE' });
      if (!res.ok) return false;
      const idx = messages.findIndex(m => m.id === msgId);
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
    const title = conversations.find(c => c.id === activeConvId)?.title || 'OmniLocal Chat';
    const lines: string[] = [
      `# ${title}`,
      '',
      `*Esportato da OmniLocal AI — ${new Date().toLocaleString('it-IT')}*`,
      '',
    ];
    for (const m of messages) {
      lines.push(`## ${m.role === 'user' ? 'Utente' : 'Assistente'}`, '', m.content, '');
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
    handleExportChat,
  };
}
