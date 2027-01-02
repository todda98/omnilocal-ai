import { useEffect, useRef, useState } from 'react';
import {
  createStreamingTtsQueue,
  type StreamingTtsQueue,
  unlockSharedAudioSync,
} from '../lib/ttsPlayer';
import { consumeSseJsonStream, type ChatSseEvent } from '../lib/sse';
import { ensureMicPermission, micBlockReason } from '../lib/micPermission';
import { pickLang } from '../lib/i18n';
import { getApiToken } from '../lib/token';
import {
  createVoiceTurnId,
  decideInterruptAction,
  shouldAcceptWsBinaryChunk,
  shouldAcceptWsTurnMessage,
} from '../lib/voiceLiveState';

export interface VoiceLiveTurnResult {
  userText: string;
  assistantText: string;
  reasoningText?: string;
  telemetry?: any;
  toolEvents?: any[];
}

export interface VoiceOption {
  id: string;
  name: string;
  label: string;
  gender?: string;
  lang?: string;
  engine?: string;
  quality?: string;
  downloaded?: boolean;
}

export interface LanguageOption {
  code: string;
  name: string;
  native: string;
  flag: string;
}

export interface OmniStatusInfo {
  media_venv_ready?: boolean;
  state?: 'idle' | 'downloading' | 'loading' | 'ready' | 'error';
  loaded?: boolean;
  active_model?: string | null;
  progress_pct?: number;
  message?: string;
  error?: string | null;
  models?: Array<{ id: string; name: string; size_gb: number; vram_gb: number; downloaded?: boolean }>;
  speakers?: Array<{ id: string; name: string; gender: string; label: string }>;
  free_vram_gb?: number | null;
  auto_note?: string;
}

export type LivePhase = 'connecting' | 'listening' | 'transcribing' | 'thinking' | 'speaking' | 'muted' | 'blocked' | 'error';

function base64ToArrayBuffer(b64: string): ArrayBuffer {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) {
    bytes[i] = bin.charCodeAt(i);
  }
  return bytes.buffer;
}

export interface UseVoiceLiveSessionParams {
  open: boolean;
  apiBase: (path: string) => string;
  conversationId: string | null;
  ensureConversationId: () => Promise<string | null>;
  selectedModel: string;
  webSearch: boolean;
  agentMode: boolean;
  agentAccessLevel: 'sandbox' | 'standard' | 'full';
  reasoningEffort: string;
  persona?: string;
  ttsVoice: string;
  voiceLanguage: string;
  voiceEngine: 'pipeline' | 'qwen_omni';
  omniModel: string;
  omniSpeaker: string;
  tailscaleDns?: string | null;
  onTurnComplete: (convId: string, result: VoiceLiveTurnResult) => void;
}

export function useVoiceLiveSession(params: UseVoiceLiveSessionParams) {
  const {
    open,
    apiBase,
    conversationId,
    ensureConversationId,
    selectedModel,
    webSearch,
    agentMode,
    agentAccessLevel,
    reasoningEffort,
    persona,
    ttsVoice,
    voiceLanguage,
    voiceEngine,
    omniModel,
    omniSpeaker,
    tailscaleDns,
    onTurnComplete,
  } = params;

  const [phase, setPhase] = useState<LivePhase>('connecting');
  const [micLevel, setMicLevel] = useState(0);
  const [muted, setMuted] = useState(false);
  const [ttsMuted, setTtsMuted] = useState(false);
  const [ttsRate, setTtsRate] = useState(1.05);
  const [voicesList, setVoicesList] = useState<VoiceOption[]>([
    { id: 'edge:it-IT-IsabellaNeural', name: 'Isabella', label: 'Isabella · Neural (IT)', gender: 'F', lang: 'it', engine: 'edge', downloaded: true },
    { id: 'edge:it-IT-GiuseppeMultilingualNeural', name: 'Giuseppe', label: 'Giuseppe · Neural (IT)', gender: 'M', lang: 'it', engine: 'edge', downloaded: true },
    { id: 'qwen3:serena', name: 'Serena · Qwen3', label: 'Serena · Qwen3 1.7B (GPU)', gender: 'F', lang: 'all', engine: 'qwen3', downloaded: false },
    { id: 'piper:it_IT-paola-medium', name: 'Paola · Piper', label: 'Paola · Piper Offline (CPU)', gender: 'F', lang: 'it', engine: 'piper', downloaded: true },
  ]);
  const [languagesList, setLanguagesList] = useState<LanguageOption[]>([
    { code: 'it', name: 'Italiano', native: 'Italiano', flag: '🇮🇹' },
    { code: 'en', name: 'Inglese', native: 'English', flag: '🇺🇸' },
    { code: 'es', name: 'Spagnolo', native: 'Español', flag: '🇪🇸' },
    { code: 'fr', name: 'Francese', native: 'Français', flag: '🇫🇷' },
    { code: 'de', name: 'Tedesco', native: 'Deutsch', flag: '🇩🇪' },
    { code: 'pt', name: 'Portoghese', native: 'Português', flag: '🇵🇹' },
    { code: 'zh', name: 'Cinese', native: '中文', flag: '🇨🇳' },
    { code: 'ja', name: 'Giapponese', native: '日本語', flag: '🇯🇵' },
    { code: 'ko', name: 'Coreano', native: '한국어', flag: '🇰🇷' },
    { code: 'ru', name: 'Russo', native: 'Русский', flag: '🇷🇺' },
  ]);
  const [userTranscript, setUserTranscript] = useState('');
  const [assistantTranscript, setAssistantTranscript] = useState('');
  const [statusNote, setStatusNote] = useState(() =>
    pickLang('Avvio microfono, Whisper e voce neurale...', 'Starting microphone, Whisper, and neural voice...'),
  );
  const [sttInfo, setSttInfo] = useState<{
    stt_ready?: boolean;
    tts_ready?: boolean;
    tts_voice?: string;
    model?: string;
    device?: string;
    tailscale_https_url?: string | null;
  } | null>(null);
  const [omniStatus, setOmniStatus] = useState<OmniStatusInfo | null>(null);

  const phaseRef = useRef<LivePhase>('connecting');
  const mutedRef = useRef(false);
  const ttsMutedRef = useRef(false);
  const ttsRateRef = useRef(1.05);
  const ttsVoiceRef = useRef(ttsVoice || 'edge:it-IT-IsabellaNeural');
  const voiceLanguageRef = useRef(voiceLanguage || 'it');
  const voiceEngineRef = useRef<'pipeline' | 'qwen_omni'>(voiceEngine || 'pipeline');
  const omniModelRef = useRef(omniModel || 'Qwen/Qwen2.5-Omni-3B');
  const omniSpeakerRef = useRef(omniSpeaker || 'edge:it-IT-IsabellaNeural');
  const omniStatusRef = useRef<OmniStatusInfo | null>(null);
  const closedRef = useRef(false);
  // Keep latest session params in refs so long-lived recorder/VAD/WS closures
  // never reuse a stale conversationId=null across turns (multi-turn Voice Live).
  const conversationIdRef = useRef<string | null>(conversationId);
  const ensureConversationIdRef = useRef(ensureConversationId);
  const selectedModelRef = useRef(selectedModel);
  const webSearchRef = useRef(webSearch);
  const agentModeRef = useRef(agentMode);
  const agentAccessLevelRef = useRef(agentAccessLevel);
  const reasoningEffortRef = useRef(reasoningEffort);
  const personaRef = useRef(persona || 'default');
  const onTurnCompleteRef = useRef(onTurnComplete);

  const streamRef = useRef<MediaStream | null>(null);
  const audioCtxRef = useRef<AudioContext | null>(null);
  const analyserRef = useRef<AnalyserNode | null>(null);
  const recorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const speechStartedRef = useRef(false);
  const speechStartTsRef = useRef(0);
  const lastVoiceTsRef = useRef(0);
  const recorderStartTsRef = useRef(0);
  const discardOnStopRef = useRef(false);
  const vadTimerRef = useRef<number | null>(null);

  // WebSocket voce live (Fase 1): connessione persistente con fallback HTTP.
  const wsRef = useRef<WebSocket | null>(null);
  const wsReadyRef = useRef(false);
  const wsFailedRef = useRef(false);
  const wsStreamedRef = useRef(false);
  const wsWavPartsRef = useRef<ArrayBuffer[]>([]);
  const wsResultRef = useRef<any>(null);
  // Fase 2 + OL-09: streaming token, identita' per turno (`turn_id`) e barge-in.
  const wsTurnActiveRef = useRef(false);
  const wsTurnSeqRef = useRef(0);
  const wsRecordingTurnIdRef = useRef<string | null>(null);
  const wsActiveTurnIdRef = useRef<string | null>(null);
  const wsGotTokenRef = useRef(false);
  const wsSentenceBufRef = useRef('');

  const chatAbortRef = useRef<AbortController | null>(null);
  const streamFinishedRef = useRef(false);
  const ttsQueueRef = useRef<StreamingTtsQueue | null>(null);

  const updatePhase = (next: LivePhase) => {
    phaseRef.current = next;
    setPhase(next);
  };

  useEffect(() => {
    mutedRef.current = muted;
  }, [muted]);

  useEffect(() => {
    ttsMutedRef.current = ttsMuted;
    if (ttsMuted) ttsQueueRef.current?.stop();
  }, [ttsMuted]);

  useEffect(() => {
    ttsRateRef.current = ttsRate;
  }, [ttsRate]);

  useEffect(() => {
    ttsVoiceRef.current = ttsVoice || 'edge:it-IT-IsabellaNeural';
  }, [ttsVoice]);

  useEffect(() => {
    voiceLanguageRef.current = voiceLanguage || 'it';
  }, [voiceLanguage]);

  useEffect(() => {
    voiceEngineRef.current = voiceEngine || 'pipeline';
  }, [voiceEngine]);

  useEffect(() => {
    omniModelRef.current = omniModel || 'Qwen/Qwen2.5-Omni-3B';
  }, [omniModel]);

  useEffect(() => {
    omniSpeakerRef.current = omniSpeaker || 'edge:it-IT-IsabellaNeural';
  }, [omniSpeaker]);

  useEffect(() => {
    omniStatusRef.current = omniStatus;
  }, [omniStatus]);

  useEffect(() => {
    conversationIdRef.current = conversationId;
  }, [conversationId]);

  useEffect(() => {
    ensureConversationIdRef.current = ensureConversationId;
  }, [ensureConversationId]);

  useEffect(() => {
    selectedModelRef.current = selectedModel;
  }, [selectedModel]);

  useEffect(() => {
    webSearchRef.current = webSearch;
  }, [webSearch]);

  useEffect(() => {
    agentModeRef.current = agentMode;
  }, [agentMode]);

  useEffect(() => {
    agentAccessLevelRef.current = agentAccessLevel;
  }, [agentAccessLevel]);

  useEffect(() => {
    reasoningEffortRef.current = reasoningEffort;
  }, [reasoningEffort]);

  useEffect(() => {
    personaRef.current = persona || 'default';
  }, [persona]);

  useEffect(() => {
    onTurnCompleteRef.current = onTurnComplete;
  }, [onTurnComplete]);

  const resolveConversationId = async (): Promise<string | null> => {
    if (conversationIdRef.current) return conversationIdRef.current;
    const cid = await ensureConversationIdRef.current();
    if (cid) conversationIdRef.current = cid;
    return cid;
  };

  useEffect(() => {
    if (!open || voiceEngine !== 'qwen_omni') return;
    let alive = true;
    const poll = async () => {
      try {
        const res = await fetch(apiBase('/api/voice/omni/status'));
        if (!res.ok || !alive) return;
        const d: OmniStatusInfo = await res.json();
        setOmniStatus(d);
        if ((d.state === 'downloading' || d.state === 'loading') && d.message) {
          setStatusNote(d.message);
        } else if (d.state === 'ready' && phaseRef.current === 'listening' && !speechStartedRef.current) {
          setStatusNote(pickLang('Qwen2.5-Omni pronto — parla pure...', 'Qwen2.5-Omni ready — go ahead and speak...'));
        } else if (d.state === 'error' && d.error) {
          setStatusNote(`Qwen-Omni: ${d.error}`);
        }
      } catch {}
    };
    poll();
    const timer = window.setInterval(poll, 1800);
    return () => {
      alive = false;
      window.clearInterval(timer);
    };
  }, [open, voiceEngine]);

  const releaseMicHardware = () => {
    if (vadTimerRef.current !== null) {
      window.clearInterval(vadTimerRef.current);
      vadTimerRef.current = null;
    }
    try {
      if (recorderRef.current && recorderRef.current.state !== 'inactive') {
        discardOnStopRef.current = true;
        recorderRef.current.stop();
      }
    } catch {}
    recorderRef.current = null;
    try {
      streamRef.current?.getTracks().forEach(t => t.stop());
    } catch {}
    streamRef.current = null;
    try {
      audioCtxRef.current?.close();
    } catch {}
    audioCtxRef.current = null;
    analyserRef.current = null;
    setMicLevel(0);
  };

  const stopSpeechAndLlm = () => {
    try {
      chatAbortRef.current?.abort();
    } catch {}
    chatAbortRef.current = null;
    ttsQueueRef.current?.stop();
    streamFinishedRef.current = true;
  };

  const concatWsAudio = (): ArrayBuffer | null => {
    const parts = wsWavPartsRef.current;
    wsWavPartsRef.current = [];
    if (!parts.length) return null;
    const total = parts.reduce((s, p) => s + p.byteLength, 0);
    const out = new Uint8Array(total);
    let off = 0;
    for (const p of parts) {
      out.set(new Uint8Array(p), off);
      off += p.byteLength;
    }
    return out.buffer;
  };

  const handleWsMessage = (msg: any) => {
    if (!shouldAcceptWsTurnMessage(msg, wsActiveTurnIdRef.current, wsRecordingTurnIdRef.current)) {
      return;
    }
    if (msg.type === 'ready') {
      wsReadyRef.current = true;
      wsFailedRef.current = false;
      return;
    }
    if (msg.type === 'token') {
      // Fase 2: testo progressivo dal worker Qwen-Omni.
      if (!wsTurnActiveRef.current || closedRef.current) return;
      wsGotTokenRef.current = true;
      const tokText = String(msg.text || '');
      if (!tokText) return;
      setAssistantTranscript(prev => prev + tokText);
      // Con le voci esterne (edge/qwen3/piper) il client sintetizza le frasi
      // in diretta mentre il modello continua a generare.
      const spk = omniSpeakerRef.current || '';
      if (spk.startsWith('edge:') || spk.startsWith('qwen3:') || spk.startsWith('piper:')) {
        wsSentenceBufRef.current += tokText;
        const parts = wsSentenceBufRef.current.split(/([.!?…]+\s)/);
        wsSentenceBufRef.current = parts.pop() || '';
        for (const part of parts) {
          const sent = part.trim();
          if (sent) ttsQueueRef.current?.enqueue(sent);
        }
      }
      return;
    }
    if (msg.type === 'cancelled') {
      wsTurnActiveRef.current = false;
      wsActiveTurnIdRef.current = null;
      wsGotTokenRef.current = false;
      wsSentenceBufRef.current = '';
      wsResultRef.current = null;
      wsWavPartsRef.current = [];
      if (!closedRef.current) {
        setStatusNote(pickLang('Interruzione: ti ascolto di nuovo.', 'Interrupted: listening again.'));
        if (mutedRef.current) updatePhase('muted');
        else openMicAndListen();
      }
      return;
    }
    if (msg.type === 'busy') {
      wsTurnActiveRef.current = false;
      wsActiveTurnIdRef.current = null;
      wsGotTokenRef.current = false;
      wsSentenceBufRef.current = '';
      wsResultRef.current = null;
      wsWavPartsRef.current = [];
      setStatusNote(msg.detail || pickLang('Occupato, riprova tra un attimo.', 'Busy, try again in a moment.'));
      if (!closedRef.current) {
        if (mutedRef.current) updatePhase('muted');
        else openMicAndListen();
      }
      return;
    }
    if (msg.type === 'result') {
      wsResultRef.current = msg;
      setUserTranscript(msg.user_text || '🎙️ Messaggio vocale (Qwen-Omni)');
      setAssistantTranscript(msg.assistant_text || '');
      return;
    }
    if (msg.type === 'empty_audio' || msg.type === 'error') {
      if (msg.type === 'error' && msg.code === 'audio_too_large') {
        wsStreamedRef.current = false;
        wsRecordingTurnIdRef.current = null;
        discardOnStopRef.current = true;
        try {
          if (recorderRef.current && recorderRef.current.state !== 'inactive') {
            recorderRef.current.stop();
          }
        } catch {}
      }
      wsResultRef.current = null;
      wsTurnActiveRef.current = false;
      wsActiveTurnIdRef.current = null;
      wsGotTokenRef.current = false;
      wsSentenceBufRef.current = '';
      wsWavPartsRef.current = [];
      if (msg.type === 'error') setStatusNote(`Qwen-Omni: ${msg.detail || pickLang('errore', 'error')}`);
      if (!closedRef.current) {
        if (mutedRef.current) updatePhase('muted');
        else openMicAndListen();
      }
      return;
    }
    if (msg.type === 'turn_done') {
      const res = wsResultRef.current;
      wsResultRef.current = null;
      wsTurnActiveRef.current = false;
      wsActiveTurnIdRef.current = null;
      streamFinishedRef.current = true;
      // Fase 2: svuota l'eventuale frase rimasta in coda al flusso di token.
      const remSentence = wsSentenceBufRef.current.trim();
      wsSentenceBufRef.current = '';
      if (remSentence && !ttsMutedRef.current) ttsQueueRef.current?.enqueue(remSentence);
      const spokeLive = wsGotTokenRef.current;
      wsGotTokenRef.current = false;
      if (!res || closedRef.current) return;
      const wav = concatWsAudio();
      const aText = res.assistant_text || '';
      if (wav && !spokeLive && !ttsMutedRef.current) {
        ttsQueueRef.current?.enqueueWavBytes(wav, aText);
      }
      onTurnCompleteRef.current(res.conversation_id || conversationIdRef.current || '', {
        userText: res.user_text || '🎙️ Messaggio vocale (Qwen-Omni)',
        assistantText: aText,
        telemetry: {
          voice_engine: 'qwen_omni_ws',
          speaker: res.speaker || omniSpeakerRef.current,
          duration_ms: res.duration_ms || 0,
          model_id: res.model_id || omniModelRef.current,
        },
      });
      if (ttsMutedRef.current || !ttsQueueRef.current?.isBusy()) {
        resumeListeningIfDone();
      } else {
        setStatusNote(
          pickLang(
            `Qwen-Omni (${res.speaker || omniSpeakerRef.current}) sta parlando...`,
            `Qwen-Omni (${res.speaker || omniSpeakerRef.current}) is speaking...`,
          ),
        );
      }
    }
  };

  const connectVoiceWs = () => {
    wsReadyRef.current = false;
    wsFailedRef.current = false;
    wsWavPartsRef.current = [];
    wsResultRef.current = null;
    try {
      const wsUrl = apiBase('/api/voice/ws').replace(/^http/, 'ws');
      const ws = new WebSocket(wsUrl);
      ws.binaryType = 'arraybuffer';
      wsRef.current = ws;
      ws.onopen = () => {
        try {
          ws.send(JSON.stringify({ type: 'auth', token: getApiToken() }));
        } catch {}
      };
      ws.onmessage = ev => {
        if (typeof ev.data !== 'string') {
          if (ev.data && shouldAcceptWsBinaryChunk(wsActiveTurnIdRef.current, wsResultRef.current !== null)) {
            wsWavPartsRef.current.push(ev.data as ArrayBuffer);
          }
          return;
        }
        let msg: any;
        try {
          msg = JSON.parse(ev.data);
        } catch {
          return;
        }
        handleWsMessage(msg);
      };
      ws.onclose = () => {
        if (wsRef.current === ws) wsRef.current = null;
        wsReadyRef.current = false;
        wsStreamedRef.current = false;
        wsTurnActiveRef.current = false;
        wsActiveTurnIdRef.current = null;
        wsRecordingTurnIdRef.current = null;
      };
      ws.onerror = () => {
        wsFailedRef.current = true;
        wsReadyRef.current = false;
      };
    } catch {
      wsFailedRef.current = true;
    }
  };

  const startFreshRecorder = () => {
    if (closedRef.current || !streamRef.current || mutedRef.current) return;
    if (phaseRef.current !== 'listening') return;

    try {
      if (recorderRef.current && recorderRef.current.state !== 'inactive') {
        return;
      }
      const mimeCandidates = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4', 'audio/ogg;codecs=opus'];
      const chosenMime = mimeCandidates.find(m => typeof MediaRecorder !== 'undefined' && MediaRecorder.isTypeSupported(m)) || '';
      const rec = chosenMime ? new MediaRecorder(streamRef.current, { mimeType: chosenMime }) : new MediaRecorder(streamRef.current);

      chunksRef.current = [];
      speechStartedRef.current = false;
      speechStartTsRef.current = 0;
      lastVoiceTsRef.current = 0;
      recorderStartTsRef.current = Date.now();
      discardOnStopRef.current = false;

      rec.ondataavailable = ev => {
        if (ev.data && ev.data.size > 0) {
          chunksRef.current.push(ev.data);
          const ws = wsRef.current;
          if (wsStreamedRef.current && ws && ws.readyState === WebSocket.OPEN) {
            ev.data
              .arrayBuffer()
              .then(buf => {
                if (ws.readyState === WebSocket.OPEN) ws.send(buf);
              })
              .catch(() => {});
          }
        }
      };

      rec.onstop = async () => {
        const shouldDiscard = discardOnStopRef.current || closedRef.current;
        const hadSpeech = speechStartedRef.current;
        const blobParts = chunksRef.current.slice();
        const recMime = rec.mimeType || chosenMime || 'audio/webm';
        chunksRef.current = [];
        recorderRef.current = null;

        if (shouldDiscard || !hadSpeech || !blobParts.length) {
          if (!closedRef.current && !mutedRef.current && phaseRef.current === 'listening') {
            startFreshRecorder();
          }
          return;
        }

        const audioBlob = new Blob(blobParts, { type: recMime });
        if (audioBlob.size < 350) {
          if (!closedRef.current && !mutedRef.current && phaseRef.current === 'listening') {
            startFreshRecorder();
          }
          return;
        }

        releaseMicHardware();
        await processRecordedTurn(audioBlob, recMime);
      };

      recorderRef.current = rec;
      rec.start(150);

      const ws = wsRef.current;
      if (ws && wsReadyRef.current && ws.readyState === WebSocket.OPEN) {
        wsStreamedRef.current = true;
        wsTurnSeqRef.current += 1;
        const turnId = createVoiceTurnId(wsTurnSeqRef.current);
        wsRecordingTurnIdRef.current = turnId;
        try {
          ws.send(JSON.stringify({ type: 'start', mime: chosenMime, turn_id: turnId }));
        } catch {
          wsStreamedRef.current = false;
          wsRecordingTurnIdRef.current = null;
        }
      } else {
        wsStreamedRef.current = false;
        wsRecordingTurnIdRef.current = null;
      }
    } catch (e: any) {
      setStatusNote(pickLang(`Errore registrazione audio: ${e?.message || e}`, `Audio recording error: ${e?.message || e}`));
      updatePhase('error');
    }
  };

  const openMicAndListen = async () => {
    if (closedRef.current || mutedRef.current) return;
    const insecureHint = await micBlockReason();
    if (insecureHint) {
      updatePhase('blocked');
      setStatusNote(insecureHint);
      return;
    }
    const micOk = await ensureMicPermission();
    if (!micOk) {
      updatePhase('blocked');
      setStatusNote(
        pickLang(
          'Permesso microfono negato. Su Android: Impostazioni › App › Omniko › Autorizzazioni › Microfono, poi riprova.',
          'Microphone permission denied. On Android: Settings › Apps › Omniko › Permissions › Microphone, then retry.',
        ),
      );
      return;
    }
    if (typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia) {
      updatePhase('blocked');
      setStatusNote(
        !window.isSecureContext
          ? pickLang(
              'Il browser richiede HTTPS per aprire microfono e audio Live da remoto.',
              'Your browser requires HTTPS to use the microphone and Live voice remotely.',
            )
          : pickLang('Microfono non supportato su questo browser.', 'Microphone is not supported in this browser.'),
      );
      return;
    }

    try {
      releaseMicHardware();
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          autoGainControl: true,
        },
      });
      if (closedRef.current || mutedRef.current) {
        stream.getTracks().forEach(t => t.stop());
        return;
      }
      streamRef.current = stream;

      const AudioCtx = window.AudioContext || (window as any).webkitAudioContext;
      const ctx = new AudioCtx();
      if (ctx.state === 'suspended') {
        await ctx.resume().catch(() => {});
      }
      const source = ctx.createMediaStreamSource(stream);
      const analyser = ctx.createAnalyser();
      analyser.fftSize = 1024;
      source.connect(analyser);
      audioCtxRef.current = ctx;
      analyserRef.current = analyser;

      const dataArr = new Uint8Array(analyser.fftSize);
      updatePhase('listening');
      setStatusNote(
        omniStatusRef.current?.loaded
          ? pickLang('In ascolto... parla naturalmente', 'Listening... speak naturally')
          : omniStatusRef.current?.state === 'loading' || omniStatusRef.current?.state === 'downloading'
            ? pickLang(
                `Modello vocale in caricamento (${omniStatusRef.current?.progress_pct || 0}%): parla pure, nel frattempo rispondo con la voce classica.`,
                `Loading voice model (${omniStatusRef.current?.progress_pct || 0}%): go ahead and speak, using fallback voice meanwhile.`,
              )
            : pickLang('In ascolto... parla naturalmente', 'Listening... speak naturally'),
      );
      startFreshRecorder();

      vadTimerRef.current = window.setInterval(() => {
        if (closedRef.current || !analyserRef.current) return;
        analyserRef.current.getByteTimeDomainData(dataArr);
        let sumSq = 0;
        for (let i = 0; i < dataArr.length; i++) {
          const norm = (dataArr[i] - 128) / 128;
          sumSq += norm * norm;
        }
        const rms = Math.sqrt(sumSq / dataArr.length);
        const scaled = Math.min(1, rms * 9.5);
        setMicLevel(phaseRef.current === 'listening' && !mutedRef.current ? scaled : 0);

        if (phaseRef.current !== 'listening' || mutedRef.current) return;
        const now = Date.now();

        if (rms > 0.009) {
          if (!speechStartedRef.current) {
            speechStartedRef.current = true;
            speechStartTsRef.current = now;
            setStatusNote(pickLang('Ti sto ascoltando...', 'Listening to you...'));
          }
          lastVoiceTsRef.current = now;
        } else if (speechStartedRef.current) {
          const silenceMs = now - lastVoiceTsRef.current;
          const spokenMs = now - speechStartTsRef.current;
          if (silenceMs >= 950 && spokenMs >= 240) {
            if (recorderRef.current && recorderRef.current.state === 'recording') {
              discardOnStopRef.current = false;
              recorderRef.current.stop();
            }
          }
        } else {
          if (now - recorderStartTsRef.current > 6000 && recorderRef.current?.state === 'recording') {
            discardOnStopRef.current = true;
            recorderRef.current.stop();
          }
        }
      }, 65);
    } catch (err: any) {
      updatePhase('blocked');
      const name = String(err?.name || '');
      setStatusNote(
        name === 'NotFoundError' || name === 'OverconstrainedError'
          ? pickLang(
              'Nessun microfono trovato ("Requested device not found"): controlla microfono collegato, permessi OS e dispositivo predefinito.',
              'No microphone found ("Requested device not found"): check your microphone connection, OS permissions, and default browser device.',
            )
          : name === 'NotAllowedError'
            ? pickLang(
                "Permesso microfono negato per questo sito: consenti il microfono dall'icona a sinistra dell'indirizzo, poi riprova.",
                'Microphone permission denied for this site: allow it from the address bar icon, then retry.',
              )
            : pickLang(
                `Permesso microfono negato o non disponibile: ${err?.message || err}`,
                `Microphone denied or unavailable: ${err?.message || err}`,
              ),
      );
    }
  };

  const resumeListeningIfDone = () => {
    if (closedRef.current) return;
    if (streamFinishedRef.current && !ttsQueueRef.current?.isBusy()) {
      if (phaseRef.current === 'speaking' || phaseRef.current === 'thinking' || phaseRef.current === 'transcribing') {
        if (mutedRef.current) {
          updatePhase('muted');
          setStatusNote(pickLang('Microfono in pausa', 'Microphone paused'));
        } else {
          openMicAndListen();
        }
      }
    }
  };

  const processRecordedTurn = async (audioBlob: Blob, mime: string) => {
    if (closedRef.current) return;

    const omniSt = omniStatusRef.current;
    const omniFits =
      !!omniSt?.loaded ||
      (typeof omniSt?.free_vram_gb === 'number' && omniSt.free_vram_gb >= 12.3);
    if (voiceEngineRef.current === 'qwen_omni' && !omniFits && omniSt) {
      setStatusNote(
        typeof omniSt.free_vram_gb === 'number'
          ? pickLang(
              `Qwen-Omni non sta nella GPU ora (liberi ${omniSt.free_vram_gb.toFixed(1)} GB): uso le voci Neurali senza GPU.`,
              `Qwen-Omni does not fit in GPU memory right now (${omniSt.free_vram_gb.toFixed(1)} GB free): using CPU Neural voices.`,
            )
          : pickLang(
              'Qwen-Omni non disponibile: uso le voci Neurali senza GPU.',
              'Qwen-Omni unavailable: using CPU Neural voices.',
            ),
      );
    } else if (voiceEngineRef.current === 'qwen_omni') {
      if (!omniStatusRef.current?.loaded) {
        const chosenOmni = omniModelRef.current || 'Qwen/Qwen2.5-Omni-3B';
        if (omniStatusRef.current?.state !== 'downloading' && omniStatusRef.current?.state !== 'loading') {
          fetch(apiBase(`/api/voice/omni/warmup?model=${encodeURIComponent(chosenOmni)}`), { method: 'POST' })
            .then(async r =>
              r.ok
                ? r.json()
                : { state: 'error', message: (await r.json().catch(() => ({})))?.detail || pickLang(`Errore warmup ${r.status}`, `Warmup error ${r.status}`) },
            )
            .then(d => d && setOmniStatus(d))
            .catch(() => {});
        }
        setStatusNote(
          omniStatusRef.current?.message ||
            pickLang(
              `Caricamento ${chosenOmni} sulla GPU del server in corso (${omniStatusRef.current?.progress_pct || 0}%)...`,
              `Loading ${chosenOmni} onto server GPU (${omniStatusRef.current?.progress_pct || 0}%)...`,
            ),
        );
        if (!closedRef.current) {
          if (mutedRef.current) updatePhase('muted');
          else openMicAndListen();
        }
        return;
      }

      if (wsReadyRef.current && wsStreamedRef.current) {
        updatePhase('thinking');
        setStatusNote(
          pickLang(
            `Qwen-Omni (${omniSpeakerRef.current}) sta ascoltando e generando voce...`,
            `Qwen-Omni (${omniSpeakerRef.current}) is listening and generating speech...`,
          ),
        );
        const cid = await resolveConversationId();
        if (cid) {
          const ws = wsRef.current;
          const turnId = wsRecordingTurnIdRef.current || createVoiceTurnId(++wsTurnSeqRef.current);
          wsRecordingTurnIdRef.current = null;
          wsStreamedRef.current = false;
          streamFinishedRef.current = false;
          wsTurnActiveRef.current = true;
          wsActiveTurnIdRef.current = turnId;
          wsGotTokenRef.current = false;
          wsSentenceBufRef.current = '';
          wsWavPartsRef.current = [];
          wsResultRef.current = null;
          try {
            ws?.send(
              JSON.stringify({
                type: 'end',
                turn_id: turnId,
                conversation_id: cid,
                speaker: omniSpeakerRef.current,
                model_id: omniModelRef.current,
                language: voiceLanguageRef.current,
              }),
            );
            return;
          } catch {
            wsTurnActiveRef.current = false;
            wsActiveTurnIdRef.current = null;
            // WS interrotto: si ricade sul percorso HTTP classico qui sotto
          }
        }
      }

      updatePhase('thinking');
      setStatusNote(
        pickLang(
          `Qwen-Omni (${omniSpeakerRef.current}) sta ascoltando e generando voce...`,
          `Qwen-Omni (${omniSpeakerRef.current}) is listening and generating speech...`,
        ),
      );
      try {
        const cid = await resolveConversationId();
        if (!cid || closedRef.current) throw new Error(pickLang('Impossibile creare la conversazione', 'Could not create conversation'));

        const controller = new AbortController();
        chatAbortRef.current = controller;
        streamFinishedRef.current = false;

        const arrayBuf = await audioBlob.arrayBuffer();
        const url = apiBase(
          `/api/voice/omni/chat?conversation_id=${encodeURIComponent(cid)}&speaker=${encodeURIComponent(
            omniSpeakerRef.current,
          )}&model_id=${encodeURIComponent(omniModelRef.current)}&language=${encodeURIComponent(
            voiceLanguageRef.current,
          )}&mime=${encodeURIComponent(mime)}`,
        );
        const res = await fetch(url, {
          method: 'POST',
          headers: { 'Content-Type': mime || 'audio/webm' },
          body: arrayBuf,
          signal: controller.signal,
        });
        if (!res.ok) {
          const errJson = await res.json().catch(() => ({}));
          throw new Error(errJson.detail || pickLang(`Errore Qwen-Omni HTTP ${res.status}`, `Qwen-Omni HTTP error ${res.status}`));
        }
        const data = await res.json();
        if (data.empty_audio) {
          if (!closedRef.current) {
            if (mutedRef.current) updatePhase('muted');
            else openMicAndListen();
          }
          return;
        }

        const uText = data.user_text || '🎙️ Messaggio vocale (Qwen-Omni)';
        const aText = data.assistant_text || '';
        setUserTranscript(uText);
        setAssistantTranscript(aText);
        streamFinishedRef.current = true;

        if (data.wav_b64 && !ttsMutedRef.current) {
          ttsQueueRef.current?.enqueueWavBytes(base64ToArrayBuffer(data.wav_b64), aText);
        }

        onTurnCompleteRef.current(cid, {
          userText: uText,
          assistantText: aText,
          telemetry: {
            voice_engine: 'qwen_omni',
            speaker: data.speaker || omniSpeakerRef.current,
            duration_ms: data.duration_ms || 0,
            model_id: data.model_id || omniModelRef.current,
          },
        });

        if (ttsMutedRef.current || !ttsQueueRef.current?.isBusy()) {
          resumeListeningIfDone();
        } else {
          setStatusNote(`Qwen-Omni (${data.speaker || omniSpeakerRef.current}) sta parlando...`);
        }
      } catch (err: any) {
        if (err?.name === 'AbortError' || closedRef.current) return;
        setStatusNote(pickLang(`Errore Qwen-Omni: ${err?.message || err}`, `Qwen-Omni error: ${err?.message || err}`));
        if (!closedRef.current) {
          if (mutedRef.current) updatePhase('muted');
          else openMicAndListen();
        }
      } finally {
        chatAbortRef.current = null;
      }
      return;
    }

    updatePhase('transcribing');
    setStatusNote(pickLang('Trascrizione vocale con Whisper...', 'Transcribing with Whisper...'));

    try {
      const arrayBuf = await audioBlob.arrayBuffer();
      const sttController = new AbortController();
      chatAbortRef.current = sttController;
      const sttTimer = window.setTimeout(() => sttController.abort(), 45_000);
      let sttRes: Response;
      try {
        sttRes = await fetch(
          apiBase(`/api/voice/stt?language=${encodeURIComponent(voiceLanguageRef.current)}&mime=${encodeURIComponent(mime)}`),
          {
            method: 'POST',
            headers: { 'Content-Type': mime || 'audio/webm' },
            body: arrayBuf,
            signal: sttController.signal,
          },
        );
      } finally {
        window.clearTimeout(sttTimer);
      }

      if (!sttRes.ok) {
        const errJson = await sttRes.json().catch(() => ({}));
        throw new Error(errJson.detail || pickLang(`Errore STT HTTP ${sttRes.status}`, `STT HTTP error ${sttRes.status}`));
      }

      const sttData = await sttRes.json();
      const spokenText = (sttData.text || '').trim();
      if (!spokenText || spokenText.length < 2 || /^(sottotitoli|amara\.org|grazie\.?|allora\.?)$/i.test(spokenText)) {
        if (!closedRef.current) {
          if (mutedRef.current) {
            updatePhase('muted');
            setStatusNote(pickLang('Microfono in pausa', 'Microphone paused'));
          } else {
            openMicAndListen();
          }
        }
        return;
      }

      setUserTranscript(spokenText);
      setAssistantTranscript('');
      updatePhase('thinking');
      setStatusNote(pickLang('Elaborazione risposta AI...', 'Generating response...'));

      const cid = await resolveConversationId();
      if (!cid || closedRef.current) {
        throw new Error(pickLang('Impossibile creare la conversazione', 'Could not create conversation'));
      }

      const controller = new AbortController();
      chatAbortRef.current = controller;
      streamFinishedRef.current = false;

      const chatRes = await fetch(apiBase(`/api/conversations/${cid}/chat`), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: spokenText,
          model: selectedModelRef.current,
          web_search: webSearchRef.current,
          agent_mode: agentModeRef.current,
          agent_access_level: agentAccessLevelRef.current,
          reasoning_effort: reasoningEffortRef.current,
          persona: personaRef.current,
          voice_mode: true,
          language: voiceLanguageRef.current,
        }),
        signal: controller.signal,
      });

      if (!chatRes.ok || !chatRes.body) {
        throw new Error(pickLang(`Errore LLM HTTP ${chatRes.status}`, `LLM HTTP error ${chatRes.status}`));
      }

      let fullReply = '';
      let streamError = '';
      let ttsEnqueuedCount = 0;
      let serverTtsSeen = false;
      let fullReasoning = '';
      let finalTelemetry: any = null;
      let finalTools: any[] = [];

      await consumeSseJsonStream<ChatSseEvent>(chatRes, ev => {
        if (ev.type === 'reasoning' && ev.delta) {
          fullReasoning += ev.delta;
        } else if (ev.type === 'content' && ev.delta) {
          fullReply += ev.delta;
          setAssistantTranscript(fullReply);
        } else if (ev.type === 'tts' && ev.wav_b64) {
          // Audio spinto dal server dentro lo stream SSE: nessuna POST separata
          // verso /api/voice/tts (su alcuni WebView mobili non arrivava mai).
          serverTtsSeen = true;
          if (!ttsMutedRef.current) {
            try {
              ttsQueueRef.current?.enqueueWavBytes(base64ToArrayBuffer(ev.wav_b64), ev.text);
              ttsEnqueuedCount += 1;
            } catch (e) {
              console.warn('enqueue tts server-push fallito:', e);
            }
          }
        } else if (ev.type === 'status' && ev.message) {
          setStatusNote(ev.message);
        } else if (ev.type === 'error') {
          const errText = String((ev as any).error || (ev as any).message || pickLang('Errore elaborazione risposta', 'Response processing error'));
          streamError = errText;
          setStatusNote(`${pickLang('Errore', 'Error')}: ${errText}`);
          if (!fullReply.trim()) {
            setAssistantTranscript(`⚠️ ${errText}`);
          }
        } else if (ev.type === 'tool_approval_required') {
          const toolName = String((ev as any).tool || pickLang('azione', 'action'));
          setStatusNote(pickLang(`Richiesta conferma in chat per: ${toolName}`, `Confirmation requested in chat for: ${toolName}`));
        } else if (ev.type === 'done') {
          if (ev.content) {
            fullReply = ev.content;
            setAssistantTranscript(fullReply);
          }
          if (ev.telemetry) finalTelemetry = ev.telemetry;
          if (ev.tool_events) finalTools = ev.tool_events;
        }
      });

      // Safety net: se il server non ha spinto alcun audio (backend vecchio o
      // sintesi fallita), ripiega sulla richiesta TTS classica col testo
      // completo così il telefono non resta in silenzio.
      if (!streamError && !serverTtsSeen && !ttsMutedRef.current && ttsEnqueuedCount === 0 && fullReply.trim().length >= 2) {
        try {
          ttsQueueRef.current?.enqueue(fullReply.trim());
          ttsEnqueuedCount += 1;
        } catch (e) {
          console.warn('enqueue safety-net fallito:', e);
        }
      }

      streamFinishedRef.current = true;
      const effectiveAssistantText = fullReply.trim() ? fullReply : streamError ? `⚠️ ${streamError}` : '';
      onTurnCompleteRef.current(cid, {
        userText: spokenText,
        assistantText: effectiveAssistantText,
        reasoningText: fullReasoning || undefined,
        telemetry: finalTelemetry,
        toolEvents: finalTools,
      });

      if (ttsMutedRef.current || !ttsQueueRef.current?.isBusy()) {
        resumeListeningIfDone();
        if (streamError && !fullReply.trim()) {
          setStatusNote(`${pickLang('Errore', 'Error')}: ${streamError}`);
        }
      } else {
        setStatusNote(pickLang('In riproduzione vocale (tocca l’orb per interrompere)...', 'Playing reply (tap the orb to interrupt)...'));
      }
    } catch (err: any) {
      if (err?.name === 'AbortError' || closedRef.current) return;
      setStatusNote(`${pickLang('Errore', 'Error')}: ${err?.message || err}`);
      if (!closedRef.current) {
        if (mutedRef.current) updatePhase('muted');
        else openMicAndListen();
      }
    } finally {
      chatAbortRef.current = null;
    }
  };

  useEffect(() => {
    if (!open) {
      closedRef.current = true;
      stopSpeechAndLlm();
      releaseMicHardware();
      stopBargeMonitor();
      return;
    }

    closedRef.current = false;
    setMuted(false);
    mutedRef.current = false;
    setUserTranscript('');
    setAssistantTranscript('');
    updatePhase('connecting');
    setStatusNote(pickLang('Preparazione microfono e voce neurale...', 'Preparing microphone and voice engine...'));
    wsReadyRef.current = false;
    wsFailedRef.current = false;
    wsStreamedRef.current = false;
    wsWavPartsRef.current = [];
    wsResultRef.current = null;

    ttsQueueRef.current = createStreamingTtsQueue(
      apiBase,
      () => ttsRateRef.current,
      speaking => {
        if (closedRef.current) return;
        if (speaking) {
          updatePhase('speaking');
          setStatusNote(
            pickLang(
              'Omniko sta parlando (parla o tocca per interrompere)...',
              'Omniko is speaking (speak or tap to interrupt)...',
            ),
          );
          startBargeMonitor();
        } else {
          stopBargeMonitor();
        }
      },
      () => resumeListeningIfDone(),
      errMsg => setStatusNote(errMsg),
      () => ttsVoiceRef.current,
      () => voiceLanguageRef.current,
    );

    if (voiceEngineRef.current === 'qwen_omni') {
      connectVoiceWs();
      fetch(apiBase(`/api/voice/omni/warmup?model=${encodeURIComponent(omniModelRef.current)}`), { method: 'POST' })
        .then(async r =>
          r.ok
            ? r.json()
            : { state: 'error', message: (await r.json().catch(() => ({})))?.detail || `Errore warmup ${r.status}` },
        )
        .then(d => d && setOmniStatus(d))
        .catch(() => {});
    } else {
      fetch(apiBase(`/api/voice/warmup?voice=${encodeURIComponent(ttsVoiceRef.current)}`), { method: 'POST' })
        .then(r => (r.ok ? r.json() : null))
        .then(d => d && setSttInfo(d))
        .catch(() => {});
    }
    fetch(apiBase('/api/voice/omni/status'))
      .then(r => (r.ok ? r.json() : null))
      .then(d => {
        if (!d) return;
        setOmniStatus(d);
        if (
          voiceEngineRef.current === 'qwen_omni' &&
          !d.loaded &&
          typeof d.free_vram_gb === 'number' &&
          d.free_vram_gb < 12.3
        ) {
          setStatusNote(
            pickLang(
              `Qwen-Omni non sta nella GPU ora (liberi ${d.free_vram_gb.toFixed(1)} GB): uso le voci Neurali senza GPU.`,
              `Qwen-Omni does not fit in GPU right now (${d.free_vram_gb.toFixed(1)} GB free): using 0-VRAM neural voices.`,
            ),
          );
        }
      })
      .catch(() => {});
    fetch(apiBase('/api/voice/voices'))
      .then(r => (r.ok ? r.json() : null))
      .then(d => {
        if (d?.voices?.length) setVoicesList(d.voices);
        if (d?.languages?.length) setLanguagesList(d.languages);
      })
      .catch(() => {});
    fetch(apiBase('/api/voice/status')).then(r => (r.ok ? r.json() : null)).then(d => d && setSttInfo(d)).catch(() => {});

    openMicAndListen();

    return () => {
      closedRef.current = true;
      stopSpeechAndLlm();
      releaseMicHardware();
      try {
        wsRef.current?.close();
      } catch {}
      wsRef.current = null;
      wsReadyRef.current = false;
      wsStreamedRef.current = false;
    };
  }, [open]);

  // Watchdog di resilienza: evita che Live Voice resti bloccato in `transcribing` o `thinking`
  // dopo cadute di rete o stalli del motore locale, ripristinando automaticamente l'ascolto.
  useEffect(() => {
    if (!open || (phase !== 'transcribing' && phase !== 'thinking')) return;
    const timeoutMs = phase === 'transcribing' ? 45_000 : 90_000;
    const timer = window.setTimeout(() => {
      if (closedRef.current || (phaseRef.current !== 'transcribing' && phaseRef.current !== 'thinking')) return;
      stopSpeechAndLlm();
      setStatusNote(
        pickLang(
          'Turno vocale scaduto — pronto ad ascoltare di nuovo.',
          'Voice turn timed out — ready to listen again.',
        ),
      );
      if (mutedRef.current) {
        updatePhase('muted');
      } else {
        openMicAndListen();
      }
    }, timeoutMs);
    return () => window.clearTimeout(timer);
  }, [open, phase]);

  const handleOrbTap = () => {
    unlockSharedAudioSync();
    if (audioCtxRef.current && audioCtxRef.current.state === 'suspended') {
      audioCtxRef.current.resume().catch(() => {});
    }
    if (phase === 'speaking' || phase === 'thinking') {
      const action = decideInterruptAction({ activeTurnId: wsActiveTurnIdRef.current });
      if (action.stopPlayback) {
        stopSpeechAndLlm();
      }
      // Fase 2 + OL-09: invia `cancel` con turn_id SOLO se un turno remoto e' ancora attivo
      // (non confondere l'interruzione della sola riproduzione con lo stop del worker).
      if (action.cancelTurnId) {
        wsTurnActiveRef.current = false;
        wsActiveTurnIdRef.current = null;
        wsGotTokenRef.current = false;
        wsSentenceBufRef.current = '';
        wsResultRef.current = null;
        wsWavPartsRef.current = [];
        try {
          if (wsRef.current?.readyState === WebSocket.OPEN) {
            wsRef.current.send(JSON.stringify({ type: 'cancel', turn_id: action.cancelTurnId }));
          }
        } catch {}
      }
      if (muted) {
        updatePhase('muted');
        setStatusNote(pickLang('Microfono in pausa', 'Microphone paused'));
      } else {
        openMicAndListen();
      }
      return;
    }
    if (phase === 'listening' && recorderRef.current?.state === 'recording') {
      speechStartedRef.current = true;
      discardOnStopRef.current = false;
      recorderRef.current.stop();
    }
  };

  const toggleMute = () => {
    unlockSharedAudioSync();
    const next = !muted;
    setMuted(next);
    mutedRef.current = next;
    if (next) {
      releaseMicHardware();
      if (phase === 'listening') {
        updatePhase('muted');
        setStatusNote(pickLang('Microfono disattivato', 'Microphone muted'));
      }
    } else if (phase === 'muted' || phase === 'listening') {
      openMicAndListen();
    }
  };

  // ── Fase 3: barge-in (interruzione vocale) ──
  // Mentre OmniLocal parla il microfono resta "sorbente" con echoCancellation:
  // se il VAD sente una voce umana per ~0.5 s continuous, stoppa la voce e riascolta.
  const bargeStreamRef = useRef<MediaStream | null>(null);
  const bargeCtxRef = useRef<AudioContext | null>(null);
  const bargeTimerRef = useRef<number | null>(null);
  const bargeHotRef = useRef(0);
  // Default OFF: su WebView mobile con vivavoce l'echoCancellation non è
  // affidabile e la voce dell'assistente riaprirebbe il barge-in su se stessa
  // (auto-interruzione dopo 1-2 parole). Il toggle nella modella resta per
  // chi la vuole (es. desktop con cuffie).
  const bargeEnabledRef = useRef(false);
  const [bargeEnabled, setBargeEnabledState] = useState(false);

  const stopBargeMonitor = () => {
    if (bargeTimerRef.current !== null) {
      clearInterval(bargeTimerRef.current);
      bargeTimerRef.current = null;
    }
    if (bargeStreamRef.current) {
      bargeStreamRef.current.getTracks().forEach(t => t.stop());
      bargeStreamRef.current = null;
    }
    if (bargeCtxRef.current) {
      try {
        bargeCtxRef.current.close();
      } catch {}
      bargeCtxRef.current = null;
    }
    bargeHotRef.current = 0;
  };

  const triggerBarge = () => {
    stopBargeMonitor();
    if (closedRef.current) return;
    const action = decideInterruptAction({ activeTurnId: wsActiveTurnIdRef.current });
    if (action.stopPlayback) {
      stopSpeechAndLlm();
    }
    if (action.cancelTurnId) {
      wsTurnActiveRef.current = false;
      wsActiveTurnIdRef.current = null;
      wsGotTokenRef.current = false;
      wsSentenceBufRef.current = '';
      wsResultRef.current = null;
      wsWavPartsRef.current = [];
      try {
        if (wsRef.current?.readyState === WebSocket.OPEN) {
          wsRef.current.send(JSON.stringify({ type: 'cancel', turn_id: action.cancelTurnId }));
        }
      } catch {}
    }
    if (mutedRef.current) {
      updatePhase('muted');
      setStatusNote(pickLang('Interruzione: microfono in pausa', 'Interrupted: microphone paused'));
      return;
    }
    updatePhase('listening');
    setStatusNote(pickLang('Interruzione vocale: ti ascolto.', 'Voice interrupt: listening.'));
    openMicAndListen();
  };

  const startBargeMonitor = () => {
    if (bargeStreamRef.current || !bargeEnabledRef.current || closedRef.current) return;
    navigator.mediaDevices
      .getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } })
      .then(stream => {
        if (closedRef.current || !bargeEnabledRef.current) {
          stream.getTracks().forEach(t => t.stop());
          return;
        }
        bargeStreamRef.current = stream;
        const Ctx = window.AudioContext || (window as any).webkitAudioContext;
        const ctx = new Ctx();
        bargeCtxRef.current = ctx;
        const srcNode = ctx.createMediaStreamSource(stream);
        const analyser = ctx.createAnalyser();
        analyser.fftSize = 512;
        srcNode.connect(analyser);
        const buf = new Uint8Array(analyser.fftSize);
        bargeTimerRef.current = window.setInterval(() => {
          if (!bargeStreamRef.current) return;
          analyser.getByteTimeDomainData(buf);
          let sum = 0;
          for (let i = 0; i < buf.length; i++) {
            const v = (buf[i] - 128) / 128;
            sum += v * v;
          }
          const rms = Math.sqrt(sum / buf.length);
          if (rms > 0.07) bargeHotRef.current += 1;
          else bargeHotRef.current = Math.max(0, bargeHotRef.current - 1);
          if (bargeHotRef.current >= 8) triggerBarge();
        }, 60);
      })
      .catch(() => {});
  };

  const setBargeEnabled = (v: boolean) => {
    bargeEnabledRef.current = v;
    setBargeEnabledState(v);
    if (!v) stopBargeMonitor();
  };

  const httpsTargetUrl = sttInfo?.tailscale_https_url || (tailscaleDns ? `https://${tailscaleDns}:8443` : null);
  const orbScale =
    phase === 'listening' ? 1 + micLevel * 0.42 : phase === 'speaking' ? 1.15 : phase === 'thinking' || phase === 'transcribing' ? 1.06 : 0.95;

  return {
    phase,
    micLevel,
    muted,
    ttsMuted,
    setTtsMuted,
    ttsRate,
    setTtsRate,
    voicesList,
    languagesList,
    userTranscript,
    assistantTranscript,
    statusNote,
    setStatusNote,
    sttInfo,
    omniStatus,
    setOmniStatus,
    ttsVoiceRef,
    voiceLanguageRef,
    omniModelRef,
    omniSpeakerRef,
    httpsTargetUrl,
    orbScale,
    handleOrbTap,
    toggleMute,
    bargeEnabled,
    setBargeEnabled,
  };
}
