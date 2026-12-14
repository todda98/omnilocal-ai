import React, { useRef, useState } from 'react';
import type { GlobalSettings, VoiceStyleConfig } from '../types';
import { createStreamingTtsQueue, type StreamingTtsQueue, unlockSharedAudioSync } from '../lib/ttsPlayer';
import { ensureMicPermission, micBlockReason } from '../lib/micPermission';
import type { ApiUrlResolver } from '../lib/api';

export function useVoice(deps: {
  getApi: ApiUrlResolver;
  settings: GlobalSettings;
  setInputText: React.Dispatch<React.SetStateAction<string>>;
  chatInputRef: React.RefObject<HTMLTextAreaElement | null>;
  setWebSearchProgress: (msg: string) => void;
}) {
  const { getApi, settings, setInputText, chatInputRef, setWebSearchProgress } = deps;

  const [voiceLiveOpen, setVoiceLiveOpen] = useState(false);
  const [isDictating, setIsDictating] = useState(false);
  const dictationRecRef = useRef<{ stop: () => void } | null>(null);
  const [autoVoiceReply, setAutoVoiceReply] = useState<boolean>(() => {
    try {
      return localStorage.getItem('omnilocal_auto_voice') === '1';
    } catch {
      return false;
    }
  });
  const [speakingMsgId, setSpeakingMsgId] = useState<string | null>(null);
  const chatTtsRef = useRef<StreamingTtsQueue | null>(null);

  const [availableVoices, setAvailableVoices] = useState<
    Array<{ id: string; name: string; label: string; gender?: string; lang?: string; engine?: string; quality?: string; downloaded?: boolean }>
  >([
    { id: 'edge:it-IT-IsabellaNeural', name: 'Isabella', label: 'Isabella · Neural (IT)', gender: 'F', lang: 'it', engine: 'edge', downloaded: true },
    { id: 'edge:it-IT-GiuseppeMultilingualNeural', name: 'Giuseppe', label: 'Giuseppe · Neural (IT)', gender: 'M', lang: 'it', engine: 'edge', downloaded: true },
    { id: 'qwen3:serena', name: 'Serena · Qwen3', label: 'Serena · Qwen3 1.7B (GPU)', gender: 'F', lang: 'all', engine: 'qwen3', downloaded: false },
    { id: 'piper:it_IT-paola-medium', name: 'Paola · Piper', label: 'Paola · Piper Offline (CPU)', gender: 'F', lang: 'it', engine: 'piper', downloaded: true },
  ]);

  const [availableLanguages, setAvailableLanguages] = useState<Array<{ code: string; name: string; native: string; flag: string }>>([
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

  const fetchVoicesCatalog = async () => {
    try {
      const r = await fetch(getApi('/api/voice/voices'));
      const d = r.ok ? await r.json() : null;
      if (d?.voices?.length) setAvailableVoices(d.voices);
      if (d?.languages?.length) setAvailableLanguages(d.languages);
    } catch {}
  };

  const handleToggleDictation = async () => {
    if (isDictating && dictationRecRef.current) {
      dictationRecRef.current.stop();
      dictationRecRef.current = null;
      setIsDictating(false);
      return;
    }
    const insecureHint = await micBlockReason();
    if (insecureHint) {
      alert(insecureHint);
      return;
    }
    const micOk = await ensureMicPermission();
    if (!micOk) {
      alert('Permesso microfono negato. Su Android: Impostazioni › App › OmniLocal AI › Autorizzazioni › Microfono, oppure tocca di nuovo il tasto e scegli "Consenti".');
      return;
    }
    if (typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia) {
      // Resta nella chat: mai aprire la Live come ripiego dalla dettatura.
      alert('Microfono non disponibile in questo browser (getUserMedia assente). Prova Chrome/Edge aggiornati; resti in questa chat.');
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mimeCandidates = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4'];
      const chosenMime = mimeCandidates.find(m => MediaRecorder.isTypeSupported(m)) || '';
      const rec = chosenMime ? new MediaRecorder(stream, { mimeType: chosenMime }) : new MediaRecorder(stream);
      const chunks: Blob[] = [];
      rec.ondataavailable = e => {
        if (e.data.size > 0) chunks.push(e.data);
      };
      rec.onstop = async () => {
        stream.getTracks().forEach(t => t.stop());
        setIsDictating(false);
        const blob = new Blob(chunks, { type: rec.mimeType || chosenMime || 'audio/webm' });
        if (blob.size < 800) {
          setWebSearchProgress('Registrazione troppo corta/vuota: parla più a lungo e vicino al microfono.');
          return;
        }
        setWebSearchProgress('Trascrizione Whisper...');
        let showErr = false;
        try {
          const buf = await blob.arrayBuffer();
          const res = await fetch(getApi(`/api/voice/stt?language=it&mime=${encodeURIComponent(blob.type)}`), {
            method: 'POST',
            headers: { 'Content-Type': blob.type || 'audio/webm' },
            body: buf,
          });
          if (!res.ok) {
            let detail = `HTTP ${res.status}`;
            try {
              const errBody = await res.json();
              if (errBody?.detail) detail = String(errBody.detail);
            } catch {}
            showErr = true;
            setWebSearchProgress(`Trascrizione fallita (${detail}). Riprova a dettare da questa chat.`);
            return;
          }
          const data = await res.json();
          if (data.text) {
            setInputText(prev => (prev ? `${prev.trim()} ${data.text}` : data.text));
            setTimeout(() => chatInputRef.current?.focus(), 30);
          } else {
            showErr = true;
            setWebSearchProgress('Nessuna parola riconosciuta: riprova parlando più vicino al microfono.');
          }
        } catch (e: any) {
          showErr = true;
          setWebSearchProgress(`Trascrizione non riuscita (${e?.message || 'errore di rete'}). Riprova a dettare da questa chat.`);
        } finally {
          window.setTimeout(() => setWebSearchProgress(''), showErr ? 15000 : 0);
        }
      };
      dictationRecRef.current = rec;
      rec.start(150);
      setIsDictating(true);
    } catch (err: any) {
      setIsDictating(false);
      // Resta nella chat: niente apertura Live come ripiego. Messaggio con
      // la causa esatta e cosa controllare, visibile anche dopo l'alert.
      const name = String(err?.name || '');
      const msg =
        name === 'NotFoundError' || name === 'OverconstrainedError'
          ? 'Nessun microfono trovato ("Requested device not found"). Controlla: microfono collegato/integrato, Windows Impostazioni > Privacy e sicurezza > Microfono (accesso app desktop), e brave://settings/content/microphone (dispositivo predefinito). Poi riprova Dettala da questa chat.'
          : name === 'NotAllowedError'
            ? 'Permesso microfono negato per questo sito. Consenti il microfono per il sito (icona a sinistra dell\'indirizzo, oppure brave://settings/content/microphone), poi riprova.'
            : `Microfono non avviato${name ? ` (${name})` : ''}. Resti in questa chat: controlla il dispositivo audio e riprova.`;
      setWebSearchProgress(msg);
      alert(msg);
    }
  };

  const handleSpeakText = (
    msgId: string,
    text: string,
    voiceOverride?: string,
    voiceStyleOverride?: VoiceStyleConfig,
  ) => {
    unlockSharedAudioSync();
    if (speakingMsgId === msgId) {
      chatTtsRef.current?.stop();
      setSpeakingMsgId(null);
      return;
    }
    chatTtsRef.current?.stop();
    setSpeakingMsgId(msgId);
    const chosenVoice = (voiceOverride || '').trim();
    const q = createStreamingTtsQueue(
      getApi,
      () => voiceStyleOverride?.speed || 1.05,
      speaking => {
        if (!speaking) {
          setSpeakingMsgId(prev => (prev === msgId ? null : prev));
        }
      },
      () => setSpeakingMsgId(prev => (prev === msgId ? null : prev)),
      errMsg => setWebSearchProgress(errMsg),
      () => chosenVoice || settings.tts_voice || 'edge:it-IT-IsabellaNeural',
      () => settings.voice_language || 'it',
      () => voiceStyleOverride,
    );
    chatTtsRef.current = q;
    const sentences = text.match(/[\s\S]{1,350}?(?:[.!?]+(?:\s+|$)|\n+|$)/g) || [text];
    sentences.forEach(s => {
      if (s.trim()) q.enqueue(s.trim());
    });
  };

  const handleToggleAutoVoice = () => {
    unlockSharedAudioSync();
    const next = !autoVoiceReply;
    setAutoVoiceReply(next);
    try {
      localStorage.setItem('omnilocal_auto_voice', next ? '1' : '0');
    } catch {}
    if (next) {
      fetch(getApi('/api/voice/warmup'), { method: 'POST' }).catch(() => {});
    } else {
      chatTtsRef.current?.stop();
      setSpeakingMsgId(null);
    }
  };

  return {
    voiceLiveOpen,
    setVoiceLiveOpen,
    isDictating,
    autoVoiceReply,
    speakingMsgId,
    setSpeakingMsgId,
    chatTtsRef,
    availableVoices,
    availableLanguages,
    fetchVoicesCatalog,
    handleToggleDictation,
    handleSpeakText,
    handleToggleAutoVoice,
  };
}
