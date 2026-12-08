import React, { useEffect, useRef, useState } from 'react';
import {
  AudioWaveform,
  Lock,
  Mic,
  MicOff,
  PhoneOff,
  Send,
  Sparkles,
  Volume2,
  VolumeX,
  X,
} from 'lucide-react';
import {
  createStreamingTtsQueue,
  type StreamingTtsQueue,
  unlockSharedAudioSync,
} from './lib/ttsPlayer';

export interface VoiceLiveTurnResult {
  userText: string;
  assistantText: string;
  reasoningText?: string;
  telemetry?: any;
  toolEvents?: any[];
}

interface VoiceOption {
  id: string;
  name: string;
  label: string;
  gender?: string;
  lang?: string;
  engine?: string;
  quality?: string;
  downloaded?: boolean;
}

interface LanguageOption {
  code: string;
  name: string;
  native: string;
  flag: string;
}

interface OmniStatusInfo {
  media_venv_ready?: boolean;
  state?: 'idle' | 'downloading' | 'loading' | 'ready' | 'error';
  loaded?: boolean;
  active_model?: string | null;
  progress_pct?: number;
  message?: string;
  error?: string | null;
  models?: Array<{ id: string; name: string; size_gb: number; vram_gb: number; downloaded?: boolean }>;
  speakers?: Array<{ id: string; name: string; gender: string; label: string }>;
}

interface VoiceLiveModalProps {
  open: boolean;
  onClose: () => void;
  apiBase: (path: string) => string;
  conversationId: string | null;
  ensureConversationId: () => Promise<string | null>;
  selectedModel: string;
  webSearch: boolean;
  agentMode: boolean;
  agentAccessLevel: 'standard' | 'full';
  reasoningEffort: string;
  ttsVoice: string;
  onChangeTtsVoice: (voiceId: string) => void;
  voiceLanguage: string;
  onChangeVoiceLanguage: (langCode: string, nextTtsVoice?: string, nextOmniSpeaker?: string) => void;
  voiceEngine: 'pipeline' | 'qwen_omni';
  omniModel: string;
  omniSpeaker: string;
  onChangeVoiceEngine: (engine: 'pipeline' | 'qwen_omni') => void;
  onChangeOmniModel: (modelId: string) => void;
  onChangeOmniSpeaker: (speaker: string) => void;
  tailscaleDns?: string | null;
  onTurnComplete: (convId: string, result: VoiceLiveTurnResult) => void;
}

function base64ToArrayBuffer(b64: string): ArrayBuffer {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) {
    bytes[i] = bin.charCodeAt(i);
  }
  return bytes.buffer;
}

type LivePhase = 'connecting' | 'listening' | 'transcribing' | 'thinking' | 'speaking' | 'muted' | 'blocked' | 'error';

export const VoiceLiveModal: React.FC<VoiceLiveModalProps> = ({
  open,
  onClose,
  apiBase,
  conversationId,
  ensureConversationId,
  selectedModel,
  webSearch,
  agentMode,
  agentAccessLevel,
  reasoningEffort,
  ttsVoice,
  onChangeTtsVoice,
  voiceLanguage,
  onChangeVoiceLanguage,
  voiceEngine,
  omniModel,
  omniSpeaker,
  onChangeVoiceEngine,
  onChangeOmniModel,
  onChangeOmniSpeaker,
  tailscaleDns,
  onTurnComplete,
}) => {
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
  const [statusNote, setStatusNote] = useState('Avvio microfono, Whisper e voce Piper IT...');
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
    if (ttsMuted) {
      ttsQueueRef.current?.stop();
    }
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
          setStatusNote('Qwen2.5-Omni pronto — parla pure...');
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

        // Rilascia temporaneamente il microfono durante la sintesi/riproduzione vocale
        // così su Android/Bluetooth l'audio esce sempre dalle casse principali anziché dalla capsula chiamata!
        releaseMicHardware();
        await processRecordedTurn(audioBlob, recMime);
      };

      recorderRef.current = rec;
      rec.start(150);
    } catch (e: any) {
      setStatusNote(`Errore registrazione audio: ${e?.message || e}`);
      updatePhase('error');
    }
  };

  const openMicAndListen = async () => {
    if (closedRef.current || mutedRef.current) return;
    if (typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia) {
      updatePhase('blocked');
      setStatusNote(
        !window.isSecureContext
          ? 'Il browser richiede HTTPS per aprire microfono e audio Live da remoto.'
          : 'Microfono non supportato su questo browser.'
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
      setStatusNote('In ascolto... parla naturalmente');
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
            setStatusNote('Ti sto ascoltando...');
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
      setStatusNote(`Permesso microfono negato o non disponibile: ${err?.message || err}`);
    }
  };

  const resumeListeningIfDone = () => {
    if (closedRef.current) return;
    if (streamFinishedRef.current && !ttsQueueRef.current?.isBusy()) {
      if (phaseRef.current === 'speaking' || phaseRef.current === 'thinking' || phaseRef.current === 'transcribing') {
        if (mutedRef.current) {
          updatePhase('muted');
          setStatusNote('Microfono in pausa');
        } else {
          openMicAndListen();
        }
      }
    }
  };

  const processRecordedTurn = async (audioBlob: Blob, mime: string) => {
    if (closedRef.current) return;

    // MODALITÀ NATIVA QWEN2.5-OMNI (Audio-in -> Thinker+Talker -> Audio-out 24kHz)
    if (voiceEngineRef.current === 'qwen_omni') {
      if (!omniStatusRef.current?.loaded) {
        const chosenOmni = omniModelRef.current || 'Qwen/Qwen2.5-Omni-3B';
        if (omniStatusRef.current?.state !== 'downloading' && omniStatusRef.current?.state !== 'loading') {
          fetch(apiBase(`/api/voice/omni/warmup?model=${encodeURIComponent(chosenOmni)}`), { method: 'POST' })
            .then(r => (r.ok ? r.json() : null))
            .then(d => d && setOmniStatus(d))
            .catch(() => {});
        }
        setStatusNote(
          omniStatusRef.current?.message ||
            `Caricamento ${chosenOmni} sulla Tesla V100 in corso (${omniStatusRef.current?.progress_pct || 0}%)...`
        );
        if (!closedRef.current) {
          if (mutedRef.current) updatePhase('muted');
          else openMicAndListen();
        }
        return;
      }

      updatePhase('thinking');
      setStatusNote(`Qwen-Omni (${omniSpeakerRef.current}) sta ascoltando e generando voce...`);
      try {
        const cid = conversationId || (await ensureConversationId());
        if (!cid || closedRef.current) throw new Error('Impossibile creare la conversazione');

        const controller = new AbortController();
        chatAbortRef.current = controller;
        streamFinishedRef.current = false;

        const arrayBuf = await audioBlob.arrayBuffer();
        const url = apiBase(
          `/api/voice/omni/chat?conversation_id=${encodeURIComponent(cid)}&speaker=${encodeURIComponent(
            omniSpeakerRef.current
          )}&model_id=${encodeURIComponent(omniModelRef.current)}&language=${encodeURIComponent(
            voiceLanguageRef.current
          )}&mime=${encodeURIComponent(mime)}`
        );
        const res = await fetch(url, {
          method: 'POST',
          headers: { 'Content-Type': mime || 'audio/webm' },
          body: arrayBuf,
          signal: controller.signal,
        });
        if (!res.ok) {
          const errJson = await res.json().catch(() => ({}));
          throw new Error(errJson.detail || `Errore Qwen-Omni HTTP ${res.status}`);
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

        onTurnComplete(cid, {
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
        setStatusNote(`Errore Qwen-Omni: ${err?.message || err}`);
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
    setStatusNote('Trascrizione vocale con Whisper...');

    try {
      const arrayBuf = await audioBlob.arrayBuffer();
      const sttRes = await fetch(
        apiBase(`/api/voice/stt?language=${encodeURIComponent(voiceLanguageRef.current)}&mime=${encodeURIComponent(mime)}`),
        {
          method: 'POST',
          headers: { 'Content-Type': mime || 'audio/webm' },
          body: arrayBuf,
        }
      );

      if (!sttRes.ok) {
        const errJson = await sttRes.json().catch(() => ({}));
        throw new Error(errJson.detail || `Errore STT HTTP ${sttRes.status}`);
      }

      const sttData = await sttRes.json();
      const spokenText = (sttData.text || '').trim();
      if (!spokenText || spokenText.length < 2 || /^(sottotitoli|amara\.org|grazie\.?|allora\.?)$/i.test(spokenText)) {
        if (!closedRef.current) {
          if (mutedRef.current) {
            updatePhase('muted');
            setStatusNote('Microfono in pausa');
          } else {
            openMicAndListen();
          }
        }
        return;
      }

      setUserTranscript(spokenText);
      setAssistantTranscript('');
      updatePhase('thinking');
      setStatusNote('Elaborazione risposta AI...');

      const cid = conversationId || (await ensureConversationId());
      if (!cid || closedRef.current) {
        throw new Error('Impossibile creare la conversazione');
      }

      const controller = new AbortController();
      chatAbortRef.current = controller;
      streamFinishedRef.current = false;

      const chatRes = await fetch(apiBase(`/api/conversations/${cid}/chat`), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: spokenText,
          model: selectedModel,
          web_search: webSearch,
          agent_mode: agentMode,
          agent_access_level: agentAccessLevel,
          reasoning_effort: reasoningEffort,
          voice_mode: true,
          language: voiceLanguageRef.current,
        }),
        signal: controller.signal,
      });

      if (!chatRes.ok || !chatRes.body) {
        throw new Error(`Errore LLM HTTP ${chatRes.status}`);
      }

      const reader = chatRes.body.getReader();
      const decoder = new TextDecoder('utf-8');
      let sseBuf = '';
      let sentenceBuf = '';
      let fullReply = '';
      let fullReasoning = '';
      let finalTelemetry: any = null;
      let finalTools: any[] = [];

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        sseBuf += decoder.decode(value, { stream: true });
        const lines = sseBuf.split('\n');
        sseBuf = lines.pop() || '';

        for (const rawLine of lines) {
          const line = rawLine.trim();
          if (!line.startsWith('data: ')) continue;
          const payloadStr = line.slice(6);
          if (payloadStr === '[DONE]') continue;
          try {
            const ev = JSON.parse(payloadStr);
            if (ev.type === 'reasoning' && ev.delta) {
              fullReasoning += ev.delta;
            } else if (ev.type === 'content' && ev.delta) {
              fullReply += ev.delta;
              setAssistantTranscript(fullReply);
              sentenceBuf += ev.delta;

              while (true) {
                const match = sentenceBuf.match(/^([\s\S]{18,}?(?:[.!?]+(?:\s+|$)|\n+))/);
                if (!match) break;
                const chunk = match[1];
                sentenceBuf = sentenceBuf.slice(chunk.length);
                if (!ttsMutedRef.current) {
                  ttsQueueRef.current?.enqueue(chunk);
                }
              }
            } else if (ev.type === 'status' && ev.message) {
              setStatusNote(ev.message);
            } else if (ev.type === 'done') {
              if (ev.content) {
                fullReply = ev.content;
                setAssistantTranscript(fullReply);
              }
              if (ev.telemetry) finalTelemetry = ev.telemetry;
              if (ev.tool_events) finalTools = ev.tool_events;
            }
          } catch {}
        }
      }

      if (sentenceBuf.trim() && !ttsMutedRef.current) {
        ttsQueueRef.current?.enqueue(sentenceBuf.trim());
        sentenceBuf = '';
      }

      streamFinishedRef.current = true;
      onTurnComplete(cid, {
        userText: spokenText,
        assistantText: fullReply,
        reasoningText: fullReasoning || undefined,
        telemetry: finalTelemetry,
        toolEvents: finalTools,
      });

      if (ttsMutedRef.current || !ttsQueueRef.current?.isBusy()) {
        resumeListeningIfDone();
      } else {
        setStatusNote('In riproduzione vocale (tocca l’orb per interrompere)...');
      }
    } catch (err: any) {
      if (err?.name === 'AbortError' || closedRef.current) return;
      setStatusNote(`Errore: ${err?.message || err}`);
      if (!closedRef.current) {
        if (mutedRef.current) {
          updatePhase('muted');
        } else {
          openMicAndListen();
        }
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
      return;
    }

    closedRef.current = false;
    setMuted(false);
    mutedRef.current = false;
    setUserTranscript('');
    setAssistantTranscript('');
    updatePhase('connecting');
    setStatusNote('Preparazione microfono e voce neurale...');

    ttsQueueRef.current = createStreamingTtsQueue(
      apiBase,
      () => ttsRateRef.current,
      speaking => {
        if (closedRef.current) return;
        if (speaking) {
          updatePhase('speaking');
          setStatusNote('OmniLocal sta parlando (tocca per interrompere)...');
        }
      },
      () => resumeListeningIfDone(),
      errMsg => setStatusNote(errMsg),
      () => ttsVoiceRef.current,
      () => voiceLanguageRef.current
    );

    if (voiceEngineRef.current === 'qwen_omni') {
      fetch(apiBase(`/api/voice/omni/warmup?model=${encodeURIComponent(omniModelRef.current)}`), { method: 'POST' })
        .then(r => (r.ok ? r.json() : null))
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
      .then(d => d && setOmniStatus(d))
      .catch(() => {});
    fetch(apiBase('/api/voice/voices'))
      .then(r => (r.ok ? r.json() : null))
      .then(d => {
        if (d?.voices?.length) setVoicesList(d.voices);
        if (d?.languages?.length) setLanguagesList(d.languages);
      })
      .catch(() => {});
    fetch(apiBase('/api/voice/status'))
      .then(r => (r.ok ? r.json() : null))
      .then(d => d && setSttInfo(d))
      .catch(() => {});

    openMicAndListen();

    return () => {
      closedRef.current = true;
      stopSpeechAndLlm();
      releaseMicHardware();
    };
  }, [open]);

  if (!open) return null;

  const httpsTargetUrl =
    sttInfo?.tailscale_https_url || (tailscaleDns ? `https://${tailscaleDns}:8443` : null);

  const handleOrbTap = () => {
    unlockSharedAudioSync();
    if (audioCtxRef.current && audioCtxRef.current.state === 'suspended') {
      audioCtxRef.current.resume().catch(() => {});
    }
    if (phase === 'speaking' || phase === 'thinking') {
      stopSpeechAndLlm();
      if (muted) {
        updatePhase('muted');
        setStatusNote('Microfono in pausa');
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
        setStatusNote('Microfono disattivato');
      }
    } else {
      if (phase === 'muted' || phase === 'listening') {
        openMicAndListen();
      }
    }
  };

  const orbScale =
    phase === 'listening'
      ? 1 + micLevel * 0.42
      : phase === 'speaking'
      ? 1.15
      : phase === 'thinking' || phase === 'transcribing'
      ? 1.06
      : 0.95;

  return (
    <div className="fixed inset-0 z-50 bg-[#131314] text-[#e3e3e3] flex flex-col justify-between p-4 sm:p-6 select-none">
      {/* Top Bar */}
      <div className="flex items-center justify-between gap-2 max-w-2xl w-full mx-auto">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="w-8 h-8 rounded-full bg-[#1e1f20] border border-white/10 flex items-center justify-center shrink-0">
            <Sparkles className="h-4 w-4 text-blue-400" />
          </div>
          <div className="min-w-0">
            <div className="text-sm font-semibold text-[#e3e3e3] flex items-center gap-2 flex-wrap">
              <span>OmniLocal Live</span>
              <select
                value={voiceLanguage || 'it'}
                onChange={e => {
                  const nextLang = e.target.value;
                  unlockSharedAudioSync();
                  voiceLanguageRef.current = nextLang;
                  const matchingEdge = voicesList.find(v => v.engine === 'edge' && v.lang === nextLang);
                  const keepTtsQwen3 = (ttsVoiceRef.current || '').startsWith('qwen3:');
                  const keepOmniQwen3 = (omniSpeakerRef.current || '').startsWith('qwen3:');
                  const nextTts = keepTtsQwen3 ? ttsVoiceRef.current : (matchingEdge?.id || ttsVoiceRef.current);
                  const nextOmni = keepOmniQwen3 ? omniSpeakerRef.current : (matchingEdge?.id || omniSpeakerRef.current);
                  if (nextTts) ttsVoiceRef.current = nextTts;
                  if (nextOmni) omniSpeakerRef.current = nextOmni;
                  onChangeVoiceLanguage(nextLang, nextTts, nextOmni);
                }}
                className="text-[11px] bg-[#1e1f20] border border-cyan-500/30 rounded-full px-2 py-0.5 text-cyan-200 focus:outline-none cursor-pointer"
                title="Seleziona lingua conversazione"
              >
                {languagesList.map(l => (
                  <option key={l.code} value={l.code} className="bg-[#1e1f20] text-[#e3e3e3]">
                    {l.flag} {l.native}
                  </option>
                ))}
              </select>

              <div className="inline-flex rounded-full bg-[#1e1f20] border border-white/10 p-0.5 text-[10px]">
                <button
                  type="button"
                  onClick={() => {
                    unlockSharedAudioSync();
                    onChangeVoiceEngine('pipeline');
                    fetch(apiBase('/api/voice/omni/unload?restore_llm=true'), { method: 'POST' }).catch(() => {});
                    fetch(apiBase(`/api/voice/warmup?voice=${encodeURIComponent(ttsVoiceRef.current)}`), { method: 'POST' }).catch(() => {});
                    setStatusNote('Modalità Whisper + Voce Neurale attiva');
                  }}
                  className={`px-2 py-0.5 rounded-full transition-colors cursor-pointer ${
                    voiceEngine === 'pipeline' ? 'bg-blue-500/25 text-blue-200 font-semibold' : 'text-[#8e918f] hover:text-white'
                  }`}
                >
                  Neurale + LLM
                </button>
                <button
                  type="button"
                  onClick={() => {
                    unlockSharedAudioSync();
                    onChangeVoiceEngine('qwen_omni');
                    fetch(apiBase(`/api/voice/omni/warmup?model=${encodeURIComponent(omniModelRef.current)}`), { method: 'POST' })
                      .then(r => (r.ok ? r.json() : null))
                      .then(d => {
                        if (d) {
                          setOmniStatus(d);
                          if (d.message) setStatusNote(d.message);
                        }
                      })
                      .catch(() => {});
                  }}
                  className={`px-2 py-0.5 rounded-full transition-colors cursor-pointer ${
                    voiceEngine === 'qwen_omni' ? 'bg-emerald-500/25 text-emerald-200 font-semibold' : 'text-[#8e918f] hover:text-white'
                  }`}
                >
                  Qwen-Omni
                </button>
              </div>

              {voiceEngine === 'qwen_omni' ? (
                <>
                  <select
                    value={omniModel || 'Qwen/Qwen2.5-Omni-3B'}
                    onChange={e => {
                      const mid = e.target.value;
                      unlockSharedAudioSync();
                      onChangeOmniModel(mid);
                      fetch(apiBase(`/api/voice/omni/warmup?model=${encodeURIComponent(mid)}`), { method: 'POST' })
                        .then(r => (r.ok ? r.json() : null))
                        .then(d => d && setOmniStatus(d))
                        .catch(() => {});
                    }}
                    className="text-[11px] bg-[#1e1f20] border border-emerald-500/30 rounded-full px-2.5 py-0.5 text-emerald-200 focus:outline-none cursor-pointer"
                    title="Modello Qwen-Omni"
                  >
                    <option value="Qwen/Qwen2.5-Omni-3B" className="bg-[#1e1f20] text-[#e3e3e3]">
                      Qwen2.5-Omni 3B (Veloce)
                    </option>
                    <option value="Qwen/Qwen2.5-Omni-7B" className="bg-[#1e1f20] text-[#e3e3e3]">
                      Qwen2.5-Omni 7B (Pro)
                    </option>
                  </select>
                  <select
                    value={omniSpeaker || 'edge:it-IT-IsabellaNeural'}
                    onChange={e => {
                      const spk = e.target.value;
                      unlockSharedAudioSync();
                      omniSpeakerRef.current = spk;
                      onChangeOmniSpeaker(spk);
                      if (spk.startsWith('qwen3:')) {
                        fetch(apiBase('/api/voice/qwen3/warmup'), { method: 'POST' }).catch(() => {});
                        setStatusNote('Caricamento Qwen3-TTS 1.7B sulla V100 in corso...');
                      }
                    }}
                    className="text-[11px] bg-[#1e1f20] border border-purple-500/30 rounded-full px-2.5 py-0.5 text-purple-200 focus:outline-none cursor-pointer"
                    title="Voce output multilingua"
                  >
                    {voicesList
                      .filter(v => !v.lang || v.lang === 'all' || v.lang === (voiceLanguage || 'it'))
                      .map(v => (
                        <option key={v.id} value={v.id} className="bg-[#1e1f20] text-[#e3e3e3]">
                          {v.label}
                        </option>
                      ))}
                    <option value="Chelsie" className="bg-[#1e1f20] text-[#e3e3e3]">
                      Chelsie · Qwen Nativa (EN)
                    </option>
                    <option value="Ethan" className="bg-[#1e1f20] text-[#e3e3e3]">
                      Ethan · Qwen Nativo (EN)
                    </option>
                  </select>
                  <span
                    className={`text-[10px] font-mono px-2 py-0.5 rounded-full ${
                      omniStatus?.loaded
                        ? 'bg-emerald-500/20 text-emerald-300'
                        : omniStatus?.state === 'error'
                        ? 'bg-red-500/20 text-red-300'
                        : 'bg-amber-500/20 text-amber-200'
                    }`}
                  >
                    {omniStatus?.loaded
                      ? 'V100 Pronto'
                      : omniStatus?.state === 'downloading'
                      ? `Download ${omniStatus.progress_pct || 0}%`
                      : omniStatus?.state === 'loading'
                      ? `Caricamento ${omniStatus.progress_pct || 0}%`
                      : omniStatus?.state === 'error'
                      ? 'Errore'
                      : 'In avvio...'}
                  </span>
                </>
              ) : (
                <>
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-blue-500/15 text-blue-300">
                    {sttInfo?.stt_ready ? `Whisper ${sttInfo.model || 'base'}` : 'Whisper...'}
                  </span>
                  <select
                    value={ttsVoice || 'edge:it-IT-IsabellaNeural'}
                    onChange={e => {
                      const vid = e.target.value;
                      unlockSharedAudioSync();
                      ttsVoiceRef.current = vid;
                      onChangeTtsVoice(vid);
                      fetch(apiBase(`/api/voice/warmup?voice=${encodeURIComponent(vid)}`), { method: 'POST' }).catch(() => {});
                    }}
                    className="text-[11px] bg-[#1e1f20] border border-purple-500/30 rounded-full px-2.5 py-0.5 text-purple-200 focus:outline-none cursor-pointer"
                    title="Cambia voce AI"
                  >
                    {voicesList
                      .filter(v => !v.lang || v.lang === 'all' || v.lang === (voiceLanguage || 'it'))
                      .map(v => (
                        <option key={v.id} value={v.id} className="bg-[#1e1f20] text-[#e3e3e3]">
                          {v.label}
                        </option>
                      ))}
                  </select>
                </>
              )}
            </div>
            <div className="text-[11px] text-[#8e918f] truncate">
              {voiceEngine === 'qwen_omni' ? `${omniModel} · End-to-End GPU` : selectedModel}
            </div>
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setTtsRate(r => (r >= 1.25 ? 0.95 : Number((r + 0.15).toFixed(2))))}
            className="px-2.5 py-1.5 rounded-full bg-[#1e1f20] hover:bg-[#282a2c] text-xs font-mono text-[#c4c7c5] cursor-pointer"
            title="Velocità voce AI"
          >
            {ttsRate.toFixed(2)}x
          </button>
          <button
            type="button"
            onClick={() => setTtsMuted(v => !v)}
            className="p-2 rounded-full bg-[#1e1f20] hover:bg-[#282a2c] text-[#c4c7c5] cursor-pointer"
            title={ttsMuted ? 'Riattiva voce AI' : 'Silenzia voce AI'}
          >
            {ttsMuted ? <VolumeX className="h-4 w-4 text-amber-400" /> : <Volume2 className="h-4 w-4 text-blue-300" />}
          </button>
          <button
            type="button"
            onClick={onClose}
            className="p-2 rounded-full bg-[#1e1f20] hover:bg-[#282a2c] text-[#c4c7c5] cursor-pointer"
            title="Chiudi Live"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Center Gemini Orb & Live Transcripts */}
      <div className="flex-1 flex flex-col items-center justify-center max-w-xl w-full mx-auto gap-6 py-4 overflow-hidden">
        {phase === 'blocked' ? (
          <div className="w-full rounded-2xl bg-[#1e1f20] border border-amber-500/30 p-5 text-center space-y-3">
            <div className="w-12 h-12 rounded-full bg-amber-500/15 text-amber-300 flex items-center justify-center mx-auto">
              <Lock className="h-6 w-6" />
            </div>
            <h3 className="text-base font-semibold text-white">Microfono bloccato su HTTP non cifrato</h3>
            <p className="text-xs text-[#c4c7c5] leading-relaxed">{statusNote}</p>
            {httpsTargetUrl && (
              <a
                href={httpsTargetUrl}
                className="inline-flex items-center gap-2 px-4 py-2.5 rounded-full bg-blue-600 hover:bg-blue-500 text-xs font-semibold text-white transition-colors"
              >
                <Lock className="h-3.5 w-3.5" />
                Apri su HTTPS Tailscale ({httpsTargetUrl})
              </a>
            )}
          </div>
        ) : (
          <>
            <button
              type="button"
              onClick={handleOrbTap}
              className="relative flex items-center justify-center w-48 h-48 cursor-pointer focus:outline-none group"
              title={
                phase === 'speaking' || phase === 'thinking'
                  ? 'Tocca per interrompere'
                  : 'Tocca per inviare subito'
              }
            >
              <div
                className="absolute inset-0 rounded-full blur-2xl opacity-55 transition-transform duration-150"
                style={{
                  transform: `scale(${orbScale})`,
                  background:
                    phase === 'speaking'
                      ? 'radial-gradient(circle, #a8c7fa 0%, #9b72cb 45%, #d96570 80%, transparent 100%)'
                      : phase === 'thinking' || phase === 'transcribing'
                      ? 'radial-gradient(circle, #c2e7ff 0%, #7c3aed 55%, transparent 100%)'
                      : 'radial-gradient(circle, #4285f4 0%, #1a73e8 45%, #004a77 75%, transparent 100%)',
                }}
              />
              <div
                className={`relative w-32 h-32 rounded-full flex items-center justify-center border border-white/20 shadow-2xl transition-transform duration-150 ${
                  phase === 'thinking' || phase === 'transcribing' ? 'animate-pulse' : ''
                }`}
                style={{
                  transform: `scale(${Math.min(1.22, 0.94 + micLevel * 0.25)})`,
                  background:
                    phase === 'muted'
                      ? '#282a2c'
                      : 'linear-gradient(135deg, rgba(66,133,244,0.88), rgba(155,114,203,0.85), rgba(217,101,112,0.82))',
                }}
              >
                {phase === 'muted' ? (
                  <MicOff className="h-10 w-10 text-zinc-400" />
                ) : phase === 'speaking' ? (
                  <Volume2 className="h-10 w-10 text-white animate-pulse" />
                ) : (
                  <AudioWaveform className="h-10 w-10 text-white" />
                )}
              </div>
            </button>

            <div className="text-xs font-medium text-[#c2e7ff] tracking-wide text-center px-4">
              {statusNote}
            </div>

            {(userTranscript || assistantTranscript) && (
              <div className="w-full max-h-48 overflow-y-auto rounded-2xl bg-[#1e1f20]/90 border border-white/[0.08] p-4 space-y-2.5 text-left">
                {userTranscript && (
                  <p className="text-xs text-[#9aa0a6]">
                    <span className="font-semibold text-[#c2e7ff]">Tu: </span>
                    {userTranscript}
                  </p>
                )}
                {assistantTranscript && (
                  <p className="text-sm text-[#e3e3e3] leading-relaxed">
                    {assistantTranscript}
                  </p>
                )}
              </div>
            )}
          </>
        )}
      </div>

      {/* Bottom Controls */}
      <div className="flex items-center justify-center gap-5 pb-2 max-w-md w-full mx-auto">
        <button
          type="button"
          onClick={toggleMute}
          className={`h-14 w-14 rounded-full flex items-center justify-center transition-all cursor-pointer ${
            muted ? 'bg-amber-500/20 text-amber-300 border border-amber-400/40' : 'bg-[#1e1f20] hover:bg-[#282a2c] text-[#e3e3e3] border border-white/10'
          }`}
          title={muted ? 'Riattiva microfono' : 'Metti in muto'}
        >
          {muted ? <MicOff className="h-6 w-6" /> : <Mic className="h-6 w-6" />}
        </button>

        {phase === 'listening' && (
          <button
            type="button"
            onClick={handleOrbTap}
            className="h-14 px-5 rounded-full bg-[#004a77] hover:bg-[#005f99] text-[#c2e7ff] text-xs font-semibold flex items-center gap-2 cursor-pointer transition-all"
            title="Invia frase registrata subito"
          >
            <Send className="h-4 w-4" />
            Invia ora
          </button>
        )}

        {(phase === 'speaking' || phase === 'thinking') && (
          <button
            type="button"
            onClick={handleOrbTap}
            className="h-14 px-5 rounded-full bg-[#282a2c] hover:bg-[#333537] text-[#e3e3e3] text-xs font-semibold flex items-center gap-2 cursor-pointer border border-white/10 transition-all"
          >
            Interrompi
          </button>
        )}

        <button
          type="button"
          onClick={onClose}
          className="h-14 w-14 rounded-full bg-red-600 hover:bg-red-500 text-white flex items-center justify-center shadow-lg cursor-pointer transition-all"
          title="Termina Live"
        >
          <PhoneOff className="h-6 w-6" />
        </button>
      </div>
    </div>
  );
};
