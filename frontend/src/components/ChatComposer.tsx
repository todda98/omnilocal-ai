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
    <div className="safe-bottom-padding px-2.5 sm:px-6 pt-1.5 sm:pt-2 pb-2 sm:pb-4 bg-[#F7F5F0] relative">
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
          <div className="max-w-3xl mx-auto mb-2.5 rounded-3xl border border-[#E2DDD4] bg-white shadow-xl overflow-hidden">
            <div className="flex items-center justify-between px-4 py-2 border-b border-[#E2DDD4] text-[11px] text-zinc-700">
              <span className="flex items-center gap-2 font-medium">
                <GeminiSparkle size="sm" />
                Agenti & Workflow Rapidi (`/`)
              </span>
              <button
                type="button"
                onClick={() => setSlashManualOpen(false)}
                className="text-zinc-400 hover:text-zinc-900 px-1.5 cursor-pointer"
              >
                ✕
              </button>
            </div>
            <div className="max-h-60 overflow-y-auto divide-y divide-[#EFECE6]">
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
                    i === safeIdx ? 'bg-[#EFECE6] text-zinc-900' : 'hover:bg-[#F7F5F0] text-zinc-800'
                  }`}
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-semibold text-blue-700">/{cmd.command}</span>
                      <span className="text-xs font-medium text-zinc-900 truncate">{cmd.title}</span>
                    </div>
                    <p className="text-[11px] text-zinc-500 truncate mt-0.5">{cmd.description}</p>
                  </div>
                  <span className="px-2.5 py-0.5 rounded-full text-[10px] font-medium bg-[#F7F5F0] text-zinc-600 shrink-0 border border-[#E2DDD4]">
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
        className="w-full max-w-3xl mx-auto bg-white rounded-[24px] sm:rounded-[28px] border border-[#E2DDD4] px-3 sm:px-4 pt-2.5 sm:pt-3 pb-2 sm:pb-2.5 focus-within:border-blue-600/40 transition-colors shadow-[0_8px_26px_rgba(24,24,27,0.08)]"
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
          className="w-full bg-transparent border-0 text-[15px] text-zinc-900 placeholder-zinc-400 focus:outline-none resize-none max-h-36 min-h-[28px] leading-6 select-text"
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
                  ? 'bg-blue-600/15 text-blue-700'
                  : 'bg-[#EFECE6] text-zinc-700 hover:bg-[#E5E0D6]'
              }`}
              title="Apri comandi rapidi `/` per invocare agenti specializzati"
            >
              <span className="font-mono font-bold">/</span>
              <span className="hidden sm:inline">Agenti</span>
            </button>

            <button
              type="button"
              onClick={() => quickToggleSetting({ agent_mode: settings.agent_mode !== 'off' ? 'off' : 'on' })}
              className={`px-2 sm:px-2.5 py-1 rounded-full text-xs font-semibold transition-colors cursor-pointer shrink-0 whitespace-nowrap ${
                settings.agent_mode !== 'off'
                  ? settings.agent_access_level === 'full'
                    ? 'bg-amber-500/15 text-amber-800'
                    : 'bg-emerald-600/12 text-emerald-800'
                  : 'bg-[#EFECE6] text-zinc-500 hover:bg-[#E5E0D6]'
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
              className={`px-2 sm:px-2.5 py-1 rounded-full text-xs font-semibold transition-colors cursor-pointer shrink-0 whitespace-nowrap ${
                settings.web_search === 'on'
                  ? 'bg-blue-600/12 text-blue-700'
                  : 'bg-[#EFECE6] text-zinc-500 hover:bg-[#E5E0D6]'
              }`}
              title="Attiva/Disattiva ricerca web"
            >
              {settings.web_search === 'on' ? '🌐 Web' : 'Offline'}
            </button>

            <button
              type="button"
              onClick={onToggleAutoVoice}
              className={`flex items-center gap-1 px-2 sm:px-2.5 py-1 rounded-full text-xs font-medium transition-colors cursor-pointer shrink-0 whitespace-nowrap ${
                autoVoiceReply ? 'bg-blue-600/15 text-blue-700' : 'bg-[#EFECE6] text-zinc-500 hover:bg-[#E5E0D6]'
              }`}
              title="Leggi automaticamente ad alta voce le risposte AI"
            >
              {autoVoiceReply ? <Volume2 className="h-3.5 w-3.5" /> : <VolumeX className="h-3.5 w-3.5" />}
              <span className="hidden sm:inline">Voce</span>
            </button>

            <span className="hidden sm:inline text-[11px] font-mono text-zinc-500 px-1.5">
              {status?.context_size ? `${Math.round(status.context_size / 1024)}K` : `${Math.round((settings.context_window || 51200) / 1024)}K`}
            </span>
          </div>

          <div className="flex items-center gap-1 sm:gap-1.5 shrink-0">
            <button
              type="button"
              onClick={onToggleDictation}
              className={`flex h-8 w-8 sm:h-9 sm:w-9 items-center justify-center rounded-full shrink-0 transition-all cursor-pointer ${
                isDictating
                  ? 'bg-red-600/15 text-red-700 border border-red-500/40 animate-pulse'
                  : 'bg-[#EFECE6] hover:bg-[#E5E0D6] text-zinc-700'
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
              className="flex h-8 sm:h-9 px-2.5 sm:px-3 items-center justify-center gap-1.5 rounded-full bg-gradient-to-r from-blue-600/12 to-red-600/12 hover:from-blue-600/20 hover:to-red-600/20 border border-blue-600/30 text-blue-700 text-xs font-semibold shrink-0 transition-all cursor-pointer"
              title="Apri Chat Vocale Live"
            >
              <AudioWaveform className="h-4 w-4" />
              <span className="hidden sm:inline">Live</span>
            </button>

            {isStreaming ? (
              <button
                type="button"
                onClick={onStopStreaming}
                className="flex h-8 w-8 sm:h-9 sm:w-9 items-center justify-center rounded-full bg-red-600 hover:bg-red-500 active:scale-95 text-white shrink-0 transition-all cursor-pointer"
                title="Interrompi generazione"
              >
                <Square className="h-4 w-4" />
              </button>
            ) : (
              <button
                type="submit"
                disabled={!inputText.trim()}
                className="flex h-8 w-8 sm:h-9 sm:w-9 items-center justify-center rounded-full bg-[#2563EB] hover:bg-blue-700 disabled:bg-[#EFECE6] disabled:text-zinc-400 text-white shrink-0 transition-all cursor-pointer shadow-2xs"
                title="Invia messaggio"
              >
                <Send className="h-4 w-4" />
              </button>
            )}
          </div>
        </div>
      </form>
      <div className="text-center text-[10px] leading-tight text-zinc-500 mt-1.5 px-2">
        OmniLocal può commettere errori: controlla i comandi critici e gli output di sistema.
      </div>
    </div>
  );
}
