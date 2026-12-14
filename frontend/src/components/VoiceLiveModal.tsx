import React from 'react';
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
import { unlockSharedAudioSync } from '../lib/ttsPlayer';
import { useVoiceLiveSession, type VoiceLiveTurnResult } from '../hooks/useVoiceLiveSession';

export type { VoiceLiveTurnResult };

interface VoiceLiveModalProps {
  open: boolean;
  onClose: () => void;
  apiBase: (path: string) => string;
  conversationId: string | null;
  ensureConversationId: () => Promise<string | null>;
  selectedModel: string;
  webSearch: boolean;
  agentMode: boolean;
  agentAccessLevel: 'sandbox' | 'standard' | 'full';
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

export const VoiceLiveModal: React.FC<VoiceLiveModalProps> = props => {
  const {
    open,
    onClose,
    apiBase,
    selectedModel,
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
  } = props;

  const {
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
  } = useVoiceLiveSession(props);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 bg-[#F7F5F0] text-[#18181B] flex flex-col justify-between p-4 sm:p-6 select-none">
      {/* Top Bar */}
      <div className="flex items-center justify-between gap-2 max-w-2xl w-full mx-auto">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="w-8 h-8 rounded-full bg-white border border-[#E2DDD4] shadow-2xs flex items-center justify-center shrink-0">
            <Sparkles className="h-4 w-4 text-blue-600" />
          </div>
          <div className="min-w-0">
            <div className="text-sm font-semibold text-zinc-900 flex items-center gap-2 flex-wrap">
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
                  const nextTts = keepTtsQwen3 ? ttsVoiceRef.current : matchingEdge?.id || ttsVoiceRef.current;
                  const nextOmni = keepOmniQwen3 ? omniSpeakerRef.current : matchingEdge?.id || omniSpeakerRef.current;
                  if (nextTts) ttsVoiceRef.current = nextTts;
                  if (nextOmni) omniSpeakerRef.current = nextOmni;
                  onChangeVoiceLanguage(nextLang, nextTts, nextOmni);
                }}
                className="text-[11px] bg-white border border-[#D6D0C4] rounded-full px-2 py-0.5 text-zinc-800 focus:outline-none cursor-pointer"
                title="Seleziona lingua conversazione"
              >
                {languagesList.map(l => (
                  <option key={l.code} value={l.code} className="bg-white text-zinc-900">
                    {l.flag} {l.native}
                  </option>
                ))}
              </select>

              <div className="inline-flex rounded-full bg-[#EFECE6] border border-[#E2DDD4] p-0.5 text-[10px]">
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
                    voiceEngine === 'pipeline' ? 'bg-white text-blue-700 font-semibold shadow-2xs' : 'text-zinc-600 hover:text-zinc-900'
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
                    voiceEngine === 'qwen_omni' ? 'bg-emerald-600/15 text-emerald-800 font-semibold' : 'text-zinc-600 hover:text-zinc-900'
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
                    className="text-[11px] bg-white border border-emerald-600/30 rounded-full px-2.5 py-0.5 text-emerald-800 focus:outline-none cursor-pointer"
                    title="Modello Qwen-Omni"
                  >
                    <option value="Qwen/Qwen2.5-Omni-3B" className="bg-white text-zinc-900">
                      Qwen2.5-Omni 3B (Veloce)
                    </option>
                    <option value="Qwen/Qwen2.5-Omni-7B" className="bg-white text-zinc-900">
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
                        setStatusNote('Caricamento Qwen3-TTS 1.7B sulla GPU in corso...');
                      }
                    }}
                    className="text-[11px] bg-white border border-blue-600/30 rounded-full px-2.5 py-0.5 text-blue-800 focus:outline-none cursor-pointer"
                    title="Voce output multilingua"
                  >
                    {voicesList
                      .filter(v => !v.lang || v.lang === 'all' || v.lang === (voiceLanguage || 'it'))
                      .map(v => (
                        <option key={v.id} value={v.id} className="bg-white text-zinc-900">
                          {v.label}
                        </option>
                      ))}
                    <option value="Chelsie" className="bg-white text-zinc-900">
                      Chelsie · Qwen Nativa (EN)
                    </option>
                    <option value="Ethan" className="bg-white text-zinc-900">
                      Ethan · Qwen Nativo (EN)
                    </option>
                  </select>
                  <span
                    className={`text-[10px] font-mono px-2 py-0.5 rounded-full ${
                      omniStatus?.loaded
                        ? 'bg-emerald-600/12 text-emerald-800'
                        : omniStatus?.state === 'error'
                          ? 'bg-red-600/12 text-red-700'
                          : 'bg-amber-600/12 text-amber-800'
                    }`}
                  >
                    {omniStatus?.loaded
                      ? 'GPU Pronto'
                      : omniStatus?.state === 'downloading'
                        ? `Download ${omniStatus.progress_pct || 0}% · voce classica`
                        : omniStatus?.state === 'loading'
                          ? `Omni in avvio ${omniStatus.progress_pct || 0}% · voce classica`
                          : omniStatus?.state === 'error'
                            ? 'Errore · voce classica'
                            : 'In avvio...'}
                  </span>
                </>
              ) : (
                <>
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-blue-600/12 text-blue-700">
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
                    className="text-[11px] bg-white border border-blue-600/30 rounded-full px-2.5 py-0.5 text-blue-800 focus:outline-none cursor-pointer"
                    title="Cambia voce AI"
                  >
                    {voicesList
                      .filter(v => !v.lang || v.lang === 'all' || v.lang === (voiceLanguage || 'it'))
                      .map(v => (
                        <option key={v.id} value={v.id} className="bg-white text-zinc-900">
                          {v.label}
                        </option>
                      ))}
                  </select>
                </>
              )}
            </div>
            <div className="text-[11px] text-zinc-500 truncate">
              {voiceEngine === 'qwen_omni' ? `${omniModel} · End-to-End GPU` : selectedModel}
            </div>
          </div>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setTtsRate(r => (r >= 1.25 ? 0.95 : Number((r + 0.15).toFixed(2))))}
            className="px-2.5 py-1.5 rounded-full bg-white hover:bg-[#EFECE6] border border-[#E2DDD4] text-xs font-mono text-zinc-700 cursor-pointer"
            title="Velocità voce AI"
          >
            {ttsRate.toFixed(2)}x
          </button>
          <button
            type="button"
            onClick={() => setTtsMuted(v => !v)}
            className="p-2 rounded-full bg-white hover:bg-[#EFECE6] border border-[#E2DDD4] text-zinc-700 cursor-pointer"
            title={ttsMuted ? 'Riattiva voce AI' : 'Silenzia voce AI'}
          >
            {ttsMuted ? <VolumeX className="h-4 w-4 text-amber-600" /> : <Volume2 className="h-4 w-4 text-blue-600" />}
          </button>
          <button
            type="button"
            onClick={onClose}
            className="p-2 rounded-full bg-white hover:bg-[#EFECE6] border border-[#E2DDD4] text-zinc-700 cursor-pointer"
            title="Chiudi Live"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      </div>

      {/* Center Orb & Live Transcripts */}
      <div className="flex-1 flex flex-col items-center justify-center max-w-xl w-full mx-auto gap-6 py-4 overflow-hidden">
        {phase === 'blocked' ? (
          <div className="w-full rounded-2xl bg-white border border-amber-500/35 p-5 text-center space-y-3 shadow-sm">
            <div className="w-12 h-12 rounded-full bg-amber-500/15 text-amber-700 flex items-center justify-center mx-auto">
              <Lock className="h-6 w-6" />
            </div>
            <h3 className="text-base font-semibold text-zinc-900">
              {statusNote && /HTTPS|HTTP|contesto sicuro|cifrato/i.test(statusNote)
                ? 'Microfono bloccato su HTTP non cifrato'
                : 'Live vocale non avviata'}
            </h3>
            <p className="text-xs text-zinc-600 leading-relaxed">{statusNote}</p>
            {httpsTargetUrl && (
              <a
                href={httpsTargetUrl}
                className="inline-flex items-center gap-2 px-4 py-2.5 rounded-full bg-[#2563EB] hover:bg-blue-700 text-xs font-semibold text-white transition-colors"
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
              title={phase === 'speaking' || phase === 'thinking' ? 'Tocca per interrompere' : 'Tocca per inviare subito'}
            >
              <div
                className="absolute inset-0 rounded-full blur-2xl opacity-45 transition-transform duration-150"
                style={{
                  transform: `scale(${orbScale})`,
                  background:
                    phase === 'speaking'
                      ? 'radial-gradient(circle, #60a5fa 0%, #059669 45%, #d97706 80%, transparent 100%)'
                      : phase === 'thinking' || phase === 'transcribing'
                        ? 'radial-gradient(circle, #93c5fd 0%, #2563eb 55%, transparent 100%)'
                        : 'radial-gradient(circle, #3b82f6 0%, #1d4ed8 45%, #059669 75%, transparent 100%)',
                }}
              />
              <div
                className={`relative w-32 h-32 rounded-full flex items-center justify-center border border-white/60 shadow-xl transition-transform duration-150 ${
                  phase === 'thinking' || phase === 'transcribing' ? 'animate-pulse' : ''
                }`}
                style={{
                  transform: `scale(${Math.min(1.22, 0.94 + micLevel * 0.25)})`,
                  background:
                    phase === 'muted'
                      ? '#E5E0D6'
                      : 'linear-gradient(135deg, #2563EB, #059669, #D97706)',
                }}
              >
                {phase === 'muted' ? (
                  <MicOff className="h-10 w-10 text-zinc-600" />
                ) : phase === 'speaking' ? (
                  <Volume2 className="h-10 w-10 text-white animate-pulse" />
                ) : (
                  <AudioWaveform className="h-10 w-10 text-white" />
                )}
              </div>
            </button>

            <div className="text-xs font-medium text-blue-700 tracking-wide text-center px-4">{statusNote}</div>

            {(userTranscript || assistantTranscript) && (
              <div className="w-full max-h-48 overflow-y-auto rounded-2xl bg-white border border-[#E2DDD4] shadow-sm p-4 space-y-2.5 text-left">
                {userTranscript && (
                  <p className="text-xs text-zinc-500">
                    <span className="font-semibold text-blue-700">Tu: </span>
                    {userTranscript}
                  </p>
                )}
                {assistantTranscript && (
                  <p className="text-sm text-zinc-900 leading-relaxed">{assistantTranscript}</p>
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
            muted ? 'bg-amber-500/15 text-amber-800 border border-amber-500/40' : 'bg-white hover:bg-[#EFECE6] text-zinc-800 border border-[#E2DDD4] shadow-xs'
          }`}
          title={muted ? 'Riattiva microfono' : 'Metti in muto'}
        >
          {muted ? <MicOff className="h-6 w-6" /> : <Mic className="h-6 w-6" />}
        </button>

        <button
          type="button"
          onClick={() => setBargeEnabled(!bargeEnabled)}
          className={`h-14 w-14 rounded-full flex items-center justify-center transition-all cursor-pointer ${
            bargeEnabled
              ? 'bg-white hover:bg-[#EFECE6] text-blue-700 border border-[#E2DDD4] shadow-xs'
              : 'bg-[#EFECE6] text-zinc-400 border border-[#E2DDD4]'
          }`}
          title={
            bargeEnabled
              ? 'Interruzione vocale attiva: parla per fermare OmniLocal (clic per disattivare)'
              : 'Interruzione vocale disattivata: clic per riattivarla'
          }
        >
          <AudioWaveform className="h-6 w-6" />
        </button>

        {phase === 'listening' && (
          <button
            type="button"
            onClick={handleOrbTap}
            className="h-14 px-5 rounded-full bg-[#2563EB] hover:bg-blue-700 text-white text-xs font-semibold flex items-center gap-2 cursor-pointer shadow-sm transition-all"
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
            className="h-14 px-5 rounded-full bg-white hover:bg-[#EFECE6] text-zinc-900 text-xs font-semibold flex items-center gap-2 cursor-pointer border border-[#E2DDD4] shadow-xs transition-all"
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
