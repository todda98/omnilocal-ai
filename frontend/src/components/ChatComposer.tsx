import React from 'react';
import { AudioWaveform, Mic, Send, Square, Volume2, VolumeX } from 'lucide-react';
import type { GlobalSettings, ServerStatus, SlashCommandSpec } from '../types';
import { unlockSharedAudioSync } from '../lib/ttsPlayer';
import { GeminiSparkle } from './GeminiSparkle';

interface ChatComposerProps {
  inputText: string;
  setInputText: (v: string) => void;
  slashCommands: SlashCommandSpec[];
  slashManualOpen: boolean;
  setSlashManualOpen: React.Dispatch<React.SetStateAction<boolean>>;
  slashActiveIdx: number;
  setSlashActiveIdx: React.Dispatch<React.SetStateAction<number>>;
  chatInputRef: React.RefObject<HTMLTextAreaElement | null>;
  settings: GlobalSettings;
  status: ServerStatus | null;
  quickToggleSetting: (patch: Partial<GlobalSettings>) => void;
  autoVoiceReply: boolean;
  onToggleAutoVoice: () => void;
  isDictating: boolean;
  onToggleDictation: () => void;
  onOpenVoiceLive: () => void;
  isStreaming: boolean;
  onSendMessage: (textToSend?: string) => void;
  onStopStreaming: () => void;
}

export function ChatComposer({
  inputText,
  setInputText,
  slashCommands,
  slashManualOpen,
  setSlashManualOpen,
  slashActiveIdx,
  setSlashActiveIdx,
  chatInputRef,
  settings,
  status,
  quickToggleSetting,
  autoVoiceReply,
  onToggleAutoVoice,
  isDictating,
  onToggleDictation,
  onOpenVoiceLive,
  isStreaming,
  onSendMessage,
  onStopStreaming,
}: ChatComposerProps) {
  return (
    <div className="safe-bottom-padding px-2.5 sm:px-6 pt-1.5 sm:pt-2 pb-2 sm:pb-4 bg-[#131314] relative">
      {(() => {
        const trimmed = inputText.trimStart();
        const autoSlash =
          trimmed.startsWith('/') &&
          !trimmed.slice(1).includes(' ') &&
          !trimmed.includes('\n');
        const showPalette = slashManualOpen || autoSlash;
        if (!showPalette) return null;

        const filterToken = autoSlash ? trimmed.slice(1).toLowerCase() : '';
        const matched = slashCommands.filter(
          c =>
            !filterToken ||
            c.command.toLowerCase().includes(filterToken) ||
            c.title.toLowerCase().includes(filterToken) ||
            c.badge.toLowerCase().includes(filterToken),
        );
        if (matched.length === 0) return null;
        const safeIdx = Math.min(slashActiveIdx, matched.length - 1);

        return (
          <div className="max-w-3xl mx-auto mb-2.5 rounded-3xl border border-white/[0.08] bg-[#1e1f20] shadow-2xl overflow-hidden">
            <div className="flex items-center justify-between px-4 py-2 border-b border-white/[0.06] text-[11px] text-[#c4c7c5]">
              <span className="flex items-center gap-2 font-medium">
                <GeminiSparkle size="sm" />
                Agenti & Workflow Rapidi (`/`)
              </span>
              <button
                type="button"
                onClick={() => setSlashManualOpen(false)}
                className="text-[#8e918f] hover:text-white px-1.5 cursor-pointer"
              >
                ✕
              </button>
            </div>
            <div className="max-h-60 overflow-y-auto divide-y divide-white/[0.04]">
              {matched.map((cmd, i) => (
                <button
                  key={cmd.command}
                  type="button"
                  onClick={() => {
                    setInputText(`/${cmd.command} `);
                    setSlashManualOpen(false);
                    setSlashActiveIdx(0);
                    setTimeout(() => chatInputRef.current?.focus(), 20);
                  }}
                  className={`w-full px-4 py-2.5 text-left flex items-start justify-between gap-3 transition-colors cursor-pointer ${
                    i === safeIdx ? 'bg-[#282a2c] text-white' : 'hover:bg-[#282a2c]/60 text-[#e3e3e3]'
                  }`}
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-semibold text-[#c2e7ff]">/{cmd.command}</span>
                      <span className="text-xs font-medium text-[#e3e3e3] truncate">{cmd.title}</span>
                    </div>
                    <p className="text-[11px] text-[#8e918f] truncate mt-0.5">{cmd.description}</p>
                  </div>
                  <span className="px-2.5 py-0.5 rounded-full text-[10px] font-medium bg-[#131314] text-[#c4c7c5] shrink-0 border border-white/[0.06]">
                    {cmd.badge}
                  </span>
                </button>
              ))}
            </div>
          </div>
        );
      })()}

      <form
        onSubmit={e => {
          e.preventDefault();
          setSlashManualOpen(false);
          onSendMessage();
        }}
        className="max-w-3xl mx-auto bg-[#1e1f20] rounded-[24px] sm:rounded-[28px] border border-white/[0.08] px-3.5 sm:px-4 pt-2.5 sm:pt-3 pb-2 sm:pb-2.5 focus-within:border-white/20 transition-colors shadow-xl"
      >
        <textarea
          ref={chatInputRef}
          value={inputText}
          onChange={e => {
            setInputText(e.target.value);
            setSlashActiveIdx(0);
            if (slashManualOpen && e.target.value.includes(' ')) {
              setSlashManualOpen(false);
            }
          }}
          onKeyDown={e => {
            const trimmed = inputText.trimStart();
            const autoSlash =
              trimmed.startsWith('/') &&
              !trimmed.slice(1).includes(' ') &&
              !trimmed.includes('\n');
            const paletteOpen = slashManualOpen || autoSlash;
            if (paletteOpen) {
              const filterToken = autoSlash ? trimmed.slice(1).toLowerCase() : '';
              const matched = slashCommands.filter(
                c =>
                  !filterToken ||
                  c.command.toLowerCase().includes(filterToken) ||
                  c.title.toLowerCase().includes(filterToken) ||
                  c.badge.toLowerCase().includes(filterToken),
              );
              if (matched.length > 0) {
                if (e.key === 'ArrowDown') {
                  e.preventDefault();
                  setSlashActiveIdx(prev => (prev + 1) % matched.length);
                  return;
                }
                if (e.key === 'ArrowUp') {
                  e.preventDefault();
                  setSlashActiveIdx(prev => (prev - 1 + matched.length) % matched.length);
                  return;
                }
                if (e.key === 'Tab' || (e.key === 'Enter' && !e.shiftKey && trimmed.length > 0 && !matched.some(m => trimmed === `/${m.command}`))) {
                  e.preventDefault();
                  const chosen = matched[Math.min(slashActiveIdx, matched.length - 1)];
                  setInputText(`/${chosen.command} `);
                  setSlashManualOpen(false);
                  setSlashActiveIdx(0);
                  return;
                }
              }
              if (e.key === 'Escape') {
                e.preventDefault();
                setSlashManualOpen(false);
                return;
              }
            }
            if (e.key === 'Enter' && !e.shiftKey) {
              e.preventDefault();
              setSlashManualOpen(false);
              onSendMessage();
            }
          }}
          placeholder="Chiedi a OmniLocal (o / per agenti)..."
          rows={1}
          className="w-full bg-transparent border-0 text-[15px] text-[#e3e3e3] placeholder-[#8e918f] focus:outline-none resize-none max-h-36 min-h-[28px] leading-6 select-text"
        />

        <div className="flex items-center justify-between gap-1.5 sm:gap-2 pt-1.5 sm:pt-2">
          <div className="flex items-center gap-1 sm:gap-1.5 min-w-0 overflow-x-auto">
            <button
              type="button"
              onClick={() => {
                setSlashManualOpen(v => !v);
                setSlashActiveIdx(0);
              }}
              className={`flex items-center gap-1 px-2 sm:px-2.5 py-1 rounded-full text-xs font-medium transition-colors cursor-pointer shrink-0 whitespace-nowrap ${
                slashManualOpen || inputText.trimStart().startsWith('/')
                  ? 'bg-[#004a77]/65 text-[#c2e7ff]'
                  : 'text-[#c4c7c5] hover:bg-[#282a2c]'
              }`}
              title="Apri comandi rapidi `/` per invocare agenti specializzati"
            >
              <span className="font-mono font-bold">/</span>
              <span className="hidden sm:inline">Agenti</span>
            </button>

            <button
              type="button"
              onClick={() => quickToggleSetting({ agent_mode: settings.agent_mode !== 'off' ? 'off' : 'on' })}
              className={`px-2 sm:px-2.5 py-1 rounded-full text-xs font-medium transition-colors cursor-pointer shrink-0 whitespace-nowrap ${
                settings.agent_mode !== 'off'
                  ? settings.agent_access_level === 'full'
                    ? 'bg-amber-500/15 text-amber-300'
                    : 'bg-emerald-500/15 text-emerald-300'
                  : 'text-[#8e918f] hover:bg-[#282a2c]'
              }`}
              title="Attiva/Disattiva accesso Agente Sistema"
            >
              {settings.agent_mode !== 'off'
                ? settings.agent_access_level === 'full'
                  ? '⚡ Full'
                  : '⚡ Agent'
                : 'Agent Off'}
            </button>

            <button
              type="button"
              onClick={() => quickToggleSetting({ web_search: settings.web_search === 'on' ? 'off' : 'on' })}
              className={`px-2 sm:px-2.5 py-1 rounded-full text-xs font-medium transition-colors cursor-pointer shrink-0 whitespace-nowrap ${
                settings.web_search === 'on'
                  ? 'bg-[#004a77]/55 text-[#c2e7ff]'
                  : 'text-[#8e918f] hover:bg-[#282a2c]'
              }`}
              title="Attiva/Disattiva ricerca web"
            >
              {settings.web_search === 'on' ? '🌐 Web' : 'Offline'}
            </button>

            <button
              type="button"
              onClick={onToggleAutoVoice}
              className={`flex items-center gap-1 px-2 sm:px-2.5 py-1 rounded-full text-xs font-medium transition-colors cursor-pointer shrink-0 whitespace-nowrap ${
                autoVoiceReply ? 'bg-purple-500/20 text-purple-300' : 'text-[#8e918f] hover:bg-[#282a2c]'
              }`}
              title="Leggi automaticamente ad alta voce le risposte AI"
            >
              {autoVoiceReply ? <Volume2 className="h-3.5 w-3.5" /> : <VolumeX className="h-3.5 w-3.5" />}
              <span className="hidden sm:inline">Voce</span>
            </button>

            <span className="hidden sm:inline text-[11px] font-mono text-[#8e918f] px-1.5">
              {status?.context_size ? `${Math.round(status.context_size / 1024)}K` : `${Math.round((settings.context_window || 51200) / 1024)}K`}
            </span>
          </div>

          <div className="flex items-center gap-1 sm:gap-1.5 shrink-0">
            <button
              type="button"
              onClick={onToggleDictation}
              className={`flex h-9 w-9 items-center justify-center rounded-full shrink-0 transition-all cursor-pointer ${
                isDictating
                  ? 'bg-red-500/20 text-red-300 border border-red-400/50 animate-pulse'
                  : 'bg-[#282a2c] hover:bg-[#333537] text-[#c4c7c5]'
              }`}
              title={isDictating ? 'Ferma dettatura' : 'Detta con microfono'}
            >
              <Mic className="h-4 w-4" />
            </button>

            <button
              type="button"
              onClick={() => {
                unlockSharedAudioSync();
                onOpenVoiceLive();
              }}
              className="flex h-9 px-3 items-center justify-center gap-1.5 rounded-full bg-gradient-to-r from-[#4285f4]/25 via-[#9b72cb]/25 to-[#d96570]/25 hover:from-[#4285f4]/40 hover:to-[#d96570]/40 border border-blue-400/30 text-[#c2e7ff] text-xs font-medium shrink-0 transition-all cursor-pointer"
              title="Apri Chat Vocale Live (stile Gemini Live)"
            >
              <AudioWaveform className="h-4 w-4" />
              <span className="hidden sm:inline">Live</span>
            </button>

            {isStreaming ? (
              <button
                type="button"
                onClick={onStopStreaming}
                className="flex h-9 w-9 items-center justify-center rounded-full bg-red-500 hover:bg-red-400 active:scale-95 text-white shrink-0 transition-all cursor-pointer"
                title="Interrompi generazione"
              >
                <Square className="h-4 w-4" />
              </button>
            ) : (
              <button
                type="submit"
                disabled={!inputText.trim()}
                className="flex h-9 w-9 items-center justify-center rounded-full bg-[#e3e3e3] hover:bg-white disabled:bg-[#282a2c] disabled:text-[#5f6368] text-[#131314] shrink-0 transition-all cursor-pointer"
                title="Invia messaggio"
              >
                <Send className="h-4 w-4" />
              </button>
            )}
          </div>
        </div>
      </form>
      <div className="text-center text-[10px] leading-tight text-[#8e918f] mt-1.5 px-2">
        OmniLocal può commettere errori: controlla i comandi critici e gli output di sistema.
      </div>
    </div>
  );
}
