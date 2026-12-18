import React, { useRef } from 'react';
import { AudioWaveform, Brain, ChevronDown, Cpu, FileDown, FileText, Globe, Image as ImageIcon, Lock, Mic, Paperclip, Send, Square, Volume2, VolumeX, X } from 'lucide-react';
import type { AgentMeta, ChatAttachmentItem, ExtensionClipItem, GlobalSettings, Message, PersonaSpec, ServerStatus, SlashCommandSpec } from '../types';
import type { ChatRouteDecision } from '../lib/chatRouting';
import { unlockSharedAudioSync } from '../lib/ttsPlayer';
import { useI18n } from '../lib/i18n';
import { getPersonaColorTheme } from '../lib/personaColors';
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
  lastTurnAgentMeta?: AgentMeta | null;
  onClearLastTurnAgentMeta?: () => void;
  autoVoiceReply: boolean;
  onToggleAutoVoice: () => void;
  isDictating: boolean;
  onToggleDictation: () => void;
  onOpenVoiceLive: () => void;
  isStreaming: boolean;
  onSendMessage: (textToSend?: string) => void;
  queuedMessages?: Array<{ id: string; text: string; attachments: ChatAttachmentItem[] }>;
  onRemoveQueuedMessage?: (id: string) => void;
  btwOpen?: boolean;
  setBtwOpen?: (open: boolean) => void;
  btwMessages?: Message[];
  btwStreamingContent?: string;
  btwStreaming?: boolean;
  onSendBtw?: (text: string) => void;
  onStopBtw?: () => void;
  onStopStreaming: () => void;
  attachments?: ChatAttachmentItem[];
  onAddFiles?: (files: FileList | File[]) => void;
  onRemoveAttachment?: (id: string) => void;
  extensionClip?: ExtensionClipItem | null;
  onAttachExtensionClip?: () => void;
  onDismissExtensionClip?: () => void;
  onExportChat?: () => void;
  canExportChat?: boolean;
  routePreview?: ChatRouteDecision | null;
  pendingRouteConfirm?: { decision: ChatRouteDecision } | null;
  routeBlockedNotice?: string | null;
  onConfirmPendingRoute?: () => void;
  onCancelPendingRoute?: () => void;
  onDismissRouteBlockedNotice?: () => void;
  modelBadgeLabel?: string;
  onOpenModelPicker?: () => void;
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
  lastTurnAgentMeta = null,
  onClearLastTurnAgentMeta,
  autoVoiceReply,
  onToggleAutoVoice,
  isDictating,
  onToggleDictation,
  onOpenVoiceLive,
  isStreaming,
  onSendMessage,
  queuedMessages = [],
  onRemoveQueuedMessage,
  btwOpen = false,
  setBtwOpen,
  btwMessages = [],
  btwStreamingContent = '',
  btwStreaming = false,
  onSendBtw,
  onStopBtw,
  onStopStreaming,
  attachments = [],
  onAddFiles,
  onRemoveAttachment,
  extensionClip,
  onAttachExtensionClip,
  onDismissExtensionClip,
  onExportChat,
  canExportChat = false,
  routePreview = null,
  pendingRouteConfirm = null,
  routeBlockedNotice = null,
  onConfirmPendingRoute,
  onCancelPendingRoute,
  onDismissRouteBlockedNotice,
  modelBadgeLabel = 'Modello',
  onOpenModelPicker,
}: ChatComposerProps) {
  const { t } = useI18n();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  // "/btw <domanda>" manda nella corsia laterale parallela (stile Antigravity):
  // la chat principale — anche se sta generando — non viene toccata.
  const submitCurrent = () => {
    const m = inputText.trim().match(/^\/btw\s+([\s\S]+)$/i);
    if (m && onSendBtw) {
      onSendBtw(m[1].trim());
      setInputText('');
      setSlashManualOpen(false);
      return;
    }
    onSendMessage();
  };
  const lastBtwAnswer = [...btwMessages].reverse().find(m => m.role === 'assistant')?.content || '';
  const personaOptions: PersonaSpec[] = (status?.personas && status.personas.length > 0)
    ? status.personas
    : [
        { id: 'default', label: 'Predefinita', domain: 'global', local_only: false, tier: 'free', unlocked: true },
        { id: 'salute', label: '🩺 Salute', domain: 'health', local_only: true, tier: 'free', unlocked: true },
        { id: 'coach', label: '🏋️ Personal Trainer', domain: 'fitness', local_only: true, tier: 'free', unlocked: true },
        { id: 'casa', label: '🏠 Casa', domain: 'home', local_only: false, tier: 'paid', unlocked: true },
        { id: 'mail', label: '📬 Mail & Agenda', domain: 'mail', local_only: true, tier: 'paid', unlocked: true },
        { id: 'assistente', label: 'Assistente personale', domain: 'profile', local_only: false, tier: 'free', unlocked: true },
        { id: 'programmatore', label: '💻 Programmatore senior', domain: 'dev', local_only: false, tier: 'free', unlocked: true },
      ];
  const activePersonaSpec = personaOptions.find(p => p.id === (settings.persona || 'default')) || personaOptions[0];
  const isAutoHandoffPill =
    (settings.persona || 'default') === 'default' &&
    Boolean(lastTurnAgentMeta && lastTurnAgentMeta.persona_id && lastTurnAgentMeta.persona_id !== 'default');
  const displayPersonaId = isAutoHandoffPill ? lastTurnAgentMeta!.persona_id : activePersonaSpec.id;
  const displayPersonaSpec = personaOptions.find(p => p.id === displayPersonaId) || activePersonaSpec;
  const displayColorTheme = getPersonaColorTheme(
    isAutoHandoffPill ? (lastTurnAgentMeta?.color || displayPersonaSpec.color) : displayPersonaSpec.color,
  );
  const displayLocalOnly = isAutoHandoffPill ? Boolean(lastTurnAgentMeta?.local_only ?? displayPersonaSpec.local_only) : displayPersonaSpec.local_only;

  // --- Tag agente con @ (es. @coach, @TheRock): palette come quella `/...` ---
  const mentionTokenForPersona = (p: PersonaSpec): string => {
    if (p.customized) {
      const joined = (p.label || '').replace(/^[^\wÀ-ÿ]+/, '').replace(/[^A-Za-z0-9_-]+/g, '');
      if (joined.length >= 2) return joined;
    }
    return p.id;
  };
  const mentionMatch = (() => {
    const m = inputText.match(/(^|\s)@([A-Za-z0-9_-]*)$/);
    return m ? { start: inputText.length - (m[0].length - m[1].length), token: m[2].toLowerCase() } : null;
  })();
  const mentionAliases: Record<string, string> = {
    salute: 'salute medico health',
    coach: 'coach trainer fitness palestra therock rock',
    casa: 'casa home domotica',
    mail: 'mail email agenda calendario',
    programmatore: 'programmatore coder dev codice',
  };
  const matchedMentions = mentionMatch
    ? personaOptions.filter(p => {
        if (p.id === 'default') return false;
        const hay = `${p.id} ${p.label} ${p.domain} ${mentionTokenForPersona(p)} ${mentionAliases[p.id] || ''}`
          .toLowerCase();
        return !mentionMatch.token || hay.includes(mentionMatch.token);
      })
    : [];
  const showMentionPalette = Boolean(mentionMatch && matchedMentions.length > 0);
  const applyMention = (p: PersonaSpec) => {
    if (!mentionMatch) return;
    const next = `${inputText.slice(0, mentionMatch.start)}@${mentionTokenForPersona(p)} `;
    setInputText(next);
    onClearLastTurnAgentMeta?.();
    quickToggleSetting({ persona: p.id });
    setTimeout(() => chatInputRef.current?.focus(), 20);
  };
  return (
    <div className="safe-bottom-padding px-2.5 sm:px-6 pt-1.5 sm:pt-2 pb-2 sm:pb-4 bg-[#FBFAF7] relative">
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
          <div className="max-w-3xl mx-auto mb-2.5 rounded-3xl border border-[#ECE9E2] bg-white shadow-xl overflow-hidden">
            <div className="flex items-center justify-between px-4 py-2 border-b border-[#ECE9E2] text-[11px] text-zinc-700">
              <span className="flex items-center gap-2 font-medium">
                <GeminiSparkle size="sm" />
                {t('agentsLabel')}
              </span>
              <button
                type="button"
                onClick={() => setSlashManualOpen(false)}
                className="text-zinc-400 hover:text-zinc-900 px-1.5 cursor-pointer"
              >
                ✕
              </button>
            </div>
            <div className="max-h-60 overflow-y-auto divide-y divide-[#F3F1EA]">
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
                    i === safeIdx ? 'bg-[#F3F1EA] text-zinc-900' : 'hover:bg-[#FBFAF7] text-zinc-800'
                  }`}
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-semibold text-blue-700">/{cmd.command}</span>
                      <span className="text-xs font-medium text-zinc-900 truncate">{cmd.title}</span>
                    </div>
                    <p className="text-[11px] text-zinc-500 truncate mt-0.5">{cmd.description}</p>
                  </div>
                  <span className="px-2.5 py-0.5 rounded-full text-[10px] font-medium bg-[#FBFAF7] text-zinc-600 shrink-0 border border-[#ECE9E2]">
                    {cmd.badge}
                  </span>
                </button>
              ))}
            </div>
          </div>
        );
      })()}

      {showMentionPalette && (
        <div className="max-w-3xl mx-auto mb-2.5 rounded-3xl border border-[#ECE9E2] bg-white shadow-xl overflow-hidden">
          <div className="px-4 py-2 border-b border-[#ECE9E2] text-[11px] text-zinc-500">
            Tagga un agente — comparirà come <span className="font-mono font-semibold text-blue-700">@nome</span> nel messaggio
          </div>
          <div className="max-h-60 overflow-y-auto divide-y divide-[#F3F1EA]">
            {matchedMentions.map((p, i) => (
              <button
                key={p.id}
                type="button"
                onMouseDown={e => { e.preventDefault(); applyMention(p); }}
                className={`w-full px-4 py-2.5 text-left flex items-center justify-between gap-3 transition-colors cursor-pointer ${
                  i === Math.min(slashActiveIdx, matchedMentions.length - 1) ? 'bg-[#F3F1EA] text-zinc-900' : 'hover:bg-[#FBFAF7] text-zinc-800'
                }`}
              >
                <span className="min-w-0 flex items-center gap-2">
                  <span className="font-mono text-xs font-semibold text-blue-700">@{mentionTokenForPersona(p)}</span>
                  <span className="text-xs font-medium text-zinc-900 truncate">{p.label}</span>
                </span>
                <span className="px-2.5 py-0.5 rounded-full text-[10px] font-medium bg-[#FBFAF7] text-zinc-600 shrink-0">
                  {p.domain}
                </span>
              </button>
            ))}
          </div>
        </div>
      )}

      {extensionClip && (
        <div className="max-w-3xl mx-auto mb-2 px-3.5 py-2 rounded-2xl bg-white border border-blue-200 shadow-2xs flex items-center justify-between gap-2 text-xs">
          <div className="flex items-center gap-2 min-w-0">
            <Globe className="h-3.5 w-3.5 text-blue-600 shrink-0" />
            <span className="truncate font-medium text-zinc-800">
              Scheda Chrome: {extensionClip.title || extensionClip.url}
            </span>
          </div>
          <div className="flex items-center gap-1.5 shrink-0">
            {onAttachExtensionClip && (
              <button
                type="button"
                onClick={onAttachExtensionClip}
                className="px-2.5 py-1 rounded-full bg-blue-600 text-white text-[11px] font-medium hover:bg-blue-700 cursor-pointer"
              >
                Allega
              </button>
            )}
            {onDismissExtensionClip && (
              <button
                type="button"
                onClick={onDismissExtensionClip}
                className="p-1 rounded-full text-zinc-400 hover:text-zinc-800 cursor-pointer"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
        </div>
      )}

      <input
        ref={fileInputRef}
        type="file"
        multiple
        accept="image/*,.html,.htm,.css,.js,.ts,.tsx,.py,.md,.json,.txt,.csv,.sql,.xml,.yaml,.yml,.svg,.log"
        className="hidden"
        onChange={e => {
          if (e.target.files && e.target.files.length > 0 && onAddFiles) {
            onAddFiles(e.target.files);
          }
          e.target.value = '';
        }}
      />

      <form
        onSubmit={e => {
          e.preventDefault();
          setSlashManualOpen(false);
          submitCurrent();
        }}
        onDragOver={e => e.preventDefault()}
        onDrop={e => {
          if (e.dataTransfer?.files && e.dataTransfer.files.length > 0 && onAddFiles) {
            e.preventDefault();
            onAddFiles(e.dataTransfer.files);
          }
        }}
        className="w-full max-w-3xl mx-auto bg-white rounded-[24px] sm:rounded-[28px] border border-[#ECE9E2] px-3 sm:px-4 pt-2.5 sm:pt-3 pb-2 sm:pb-2.5 focus-within:border-zinc-300 transition-colors shadow-[0_8px_26px_rgba(24,24,27,0.08)]"
      >
        {btwOpen && (
          <div className="mb-2 rounded-3xl border border-[#ECE9E2] bg-[#FBFAF7] px-3 py-2">
            <div className="flex items-center gap-2 pb-1.5">
              <span className="text-[11px] font-semibold text-zinc-500 tracking-wide">
                DOMANDE A LATO · /btw
              </span>
              <span className="flex-1" />
              {btwStreaming && onStopBtw && (
                <button
                  type="button"
                  onClick={onStopBtw}
                  className="inline-flex items-center gap-1 rounded-full bg-red-600 hover:bg-red-500 text-white text-[10px] font-semibold px-2 py-0.5 cursor-pointer"
                  title="Ferma la risposta a lato"
                >
                  <Square className="h-3 w-3" /> Stop
                </button>
              )}
              {lastBtwAnswer && (
                <button
                  type="button"
                  onClick={() => setInputText(`${inputText.trim() ? `${inputText.trim()} ` : ''}[Da /btw: ${lastBtwAnswer.slice(0, 600)}] `)}
                  className="rounded-full bg-white border border-[#ECE9E2] text-zinc-800 text-[10px] font-semibold px-2 py-0.5 hover:bg-[#F3F1EA] cursor-pointer"
                  title="Inserisce l'ultima risposta a lato nel messaggio principale"
                >
                  Porta nella chat principale
                </button>
              )}
              {setBtwOpen && (
                <button
                  type="button"
                  onClick={() => setBtwOpen(false)}
                  className="text-zinc-400 hover:text-zinc-800 cursor-pointer"
                  title="Chiudi pannello /btw"
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              )}
            </div>
            <div className="max-h-52 overflow-y-auto flex flex-col gap-1.5 pr-1">
              {btwMessages.length === 0 && !btwStreamingContent && (
                <div className="text-[11px] text-zinc-500">
                  Scrivi <span className="font-mono font-semibold">/btw la tua domanda</span> e premi Invio:
                  risponde qui in parallelo, senza toccare la chat principale.
                </div>
              )}
              {btwMessages.map(m => (
                <div
                  key={m.id}
                  className={`rounded-xl px-2.5 py-1.5 text-[12px] leading-snug whitespace-pre-wrap break-words ${
                    m.role === 'user'
                      ? 'bg-zinc-900 text-white self-end max-w-[90%]'
                      : 'bg-white border border-violet-200 text-zinc-800 self-start max-w-[95%]'
                  }`}
                >
                  {m.content}
                </div>
              ))}
              {btwStreamingContent && (
                <div className="rounded-xl px-2.5 py-1.5 text-[12px] leading-snug whitespace-pre-wrap break-words bg-white border border-violet-200 text-zinc-800 self-start max-w-[95%]">
                  {btwStreamingContent}
                  <span className="text-violet-500"> ▍</span>
                </div>
              )}
            </div>
          </div>
        )}
        {queuedMessages.length > 0 && (
          <div className="flex flex-col gap-1 pb-2 mb-1.5 border-b border-[#F3F1EA]">
            <div className="text-[10px] font-semibold tracking-wide text-zinc-400">
              IN CODA — PARTE APPENA FINISCE LA RISPOSTA ATTUALE
            </div>
            {queuedMessages.map(q => (
              <div
                key={q.id}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-xl bg-blue-50 border border-blue-200 text-[11px] text-zinc-800 max-w-full"
              >
                <Send className="h-3 w-3 text-blue-600 shrink-0" />
                <span className="truncate">{q.text || 'Allegati'}</span>
                {q.attachments.length > 0 && (
                  <span className="text-zinc-400 shrink-0">+{q.attachments.length} 📎</span>
                )}
                {onRemoveQueuedMessage && (
                  <button
                    type="button"
                    onClick={() => onRemoveQueuedMessage(q.id)}
                    className="text-zinc-400 hover:text-zinc-900 cursor-pointer shrink-0"
                    title="Rimuovi dalla coda"
                  >
                    <X className="h-3 w-3" />
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
        {attachments.length > 0 && (
          <div className="flex flex-wrap gap-1.5 pb-2 mb-1.5 border-b border-[#F3F1EA]">
            {attachments.map(att => (
              <div
                key={att.id}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] text-[11px] text-zinc-800 max-w-[210px]"
              >
                {att.kind === 'image' && att.data_url ? (
                  <img src={att.data_url} alt={att.name} className="h-5 w-5 rounded object-cover shrink-0" />
                ) : att.kind === 'image' ? (
                  <ImageIcon className="h-3.5 w-3.5 text-emerald-600 shrink-0" />
                ) : (
                  <FileText className="h-3.5 w-3.5 text-blue-600 shrink-0" />
                )}
                <span className="truncate font-medium">{att.name}</span>
                {onRemoveAttachment && (
                  <button
                    type="button"
                    onClick={() => onRemoveAttachment(att.id)}
                    className="text-zinc-400 hover:text-zinc-900 cursor-pointer shrink-0"
                  >
                    <X className="h-3 w-3" />
                  </button>
                )}
              </div>
            ))}
          </div>
        )}

        {pendingRouteConfirm && (
          <div className="mb-2 rounded-xl border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-950 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
            <div className="min-w-0">
              <div className="font-semibold">{pendingRouteConfirm.decision.badgeLabel}</div>
              <div className="text-amber-900 mt-0.5">{pendingRouteConfirm.decision.reason}</div>
            </div>
            <div className="flex items-center gap-1.5 shrink-0">
              <button
                type="button"
                onClick={onCancelPendingRoute}
                className="px-2.5 py-1 rounded-lg bg-white border border-amber-300 text-amber-950 font-medium hover:bg-amber-100 cursor-pointer"
              >
                Annulla
              </button>
              <button
                type="button"
                onClick={onConfirmPendingRoute}
                className="px-2.5 py-1 rounded-lg bg-amber-700 text-white font-semibold hover:bg-amber-800 cursor-pointer"
              >
                Conferma e invia
              </button>
            </div>
          </div>
        )}

        {routeBlockedNotice && (
          <div className="mb-2 rounded-xl border border-rose-200 bg-rose-50 px-3 py-2 text-xs text-rose-900 flex items-center justify-between gap-2">
            <span>{routeBlockedNotice}</span>
            {onDismissRouteBlockedNotice && (
              <button
                type="button"
                onClick={onDismissRouteBlockedNotice}
                className="text-rose-500 hover:text-rose-900 cursor-pointer shrink-0"
                aria-label="Chiudi avviso"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
        )}

        <textarea
          ref={chatInputRef}
          value={inputText}
          onPaste={e => {
            const pastedFiles = e.clipboardData?.files;
            if (pastedFiles && pastedFiles.length > 0 && onAddFiles) {
              onAddFiles(pastedFiles);
            }
          }}
          onChange={e => {
            setInputText(e.target.value);
            setSlashActiveIdx(0);
            if (slashManualOpen && e.target.value.includes(' ')) {
              setSlashManualOpen(false);
            }
          }}
          onKeyDown={e => {
            if (showMentionPalette) {
              if (e.key === 'ArrowDown') {
                e.preventDefault();
                setSlashActiveIdx(prev => (prev + 1) % matchedMentions.length);
                return;
              }
              if (e.key === 'ArrowUp') {
                e.preventDefault();
                setSlashActiveIdx(prev => (prev - 1 + matchedMentions.length) % matchedMentions.length);
                return;
              }
              if (e.key === 'Tab' || (e.key === 'Enter' && !e.shiftKey)) {
                e.preventDefault();
                applyMention(matchedMentions[Math.min(slashActiveIdx, matchedMentions.length - 1)]);
                return;
              }
              if (e.key === 'Escape') {
                e.preventDefault();
                setInputText(inputText.replace(/@([A-Za-z0-9_-]*)$/, ''));
                return;
              }
            }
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
              submitCurrent();
            }
          }}
          placeholder={t('composerPlaceholder')}
          rows={1}
          className="w-full bg-transparent border-0 text-[15px] text-zinc-900 placeholder-zinc-400 focus:outline-none resize-none max-h-36 min-h-[28px] leading-6 select-text"
        />

        <div className="flex items-end justify-between gap-1.5 sm:gap-2 pt-1.5 sm:pt-2">
          <div className="flex flex-1 flex-wrap items-center gap-1 sm:gap-1.5 min-w-0">
            {onOpenModelPicker && (
              <button
                type="button"
                onClick={onOpenModelPicker}
                className={`inline-flex items-center gap-1 px-2.5 py-1.5 sm:py-1 min-h-[36px] rounded-full text-xs font-semibold border transition-colors cursor-pointer shrink-0 max-w-[165px] sm:max-w-[210px] ${
                  settings.llm_provider === 'strata'
                    ? 'bg-emerald-600/10 border-emerald-600/30 text-emerald-800 hover:bg-emerald-600/15'
                    : settings.llm_provider === 'api'
                      ? 'bg-blue-600/10 border-blue-600/30 text-blue-800 hover:bg-blue-600/15'
                      : 'bg-[#F3F1EA] border-[#E3E0D6] text-zinc-800 hover:bg-[#ECE9E2]'
                }`}
                title="Scegli modello o motore per questa chat"
              >
                <Cpu className="h-3.5 w-3.5 shrink-0" />
                <span className="truncate">{modelBadgeLabel}</span>
                <ChevronDown className="h-3 w-3 shrink-0 opacity-70" />
              </button>
            )}

            <button
              type="button"
              onClick={() => {
                setSlashManualOpen(v => !v);
                setSlashActiveIdx(0);
              }}
              className={`flex items-center gap-1 px-2 sm:px-2.5 py-1 rounded-full text-xs font-medium transition-colors cursor-pointer shrink-0 whitespace-nowrap ${
                slashManualOpen || inputText.trimStart().startsWith('/')
                  ? 'bg-zinc-900 text-white'
                  : 'bg-[#F3F1EA] text-zinc-700 hover:bg-[#ECE9E2]'
              }`}
              title="Apri comandi rapidi `/` per invocare agenti specializzati"
            >
              <span className="font-mono font-bold">/</span>
              <span className="hidden sm:inline">Agenti</span>
            </button>

            <button
              type="button"
              onClick={() => {
                setInputText(inputText && !/\s$/.test(inputText) ? `${inputText} @` : `${inputText}@`);
                setSlashActiveIdx(0);
                setTimeout(() => chatInputRef.current?.focus(), 20);
              }}
              className={`flex items-center gap-1 px-2 sm:px-2.5 py-1 rounded-full text-xs font-medium transition-colors cursor-pointer shrink-0 whitespace-nowrap ${
                showMentionPalette
                  ? 'bg-zinc-900 text-white'
                  : 'bg-[#F3F1EA] text-zinc-700 hover:bg-[#ECE9E2]'
              }`}
              title="Tagga un agente con @ (es. @coach, @TheRock)"
            >
              <span className="font-mono font-bold">@</span>
              <span className="hidden sm:inline">Tagga agente</span>
            </button>

            <span
              className={`inline-flex items-center gap-1 px-2 sm:px-2.5 py-1 rounded-full text-xs font-medium shrink-0 whitespace-nowrap transition-colors ${displayColorTheme.pill}`}
              title={
                isAutoHandoffPill
                  ? `Ha risposto ${displayPersonaSpec.label} in automatico — seleziona Predefinita o un altro agente per cambiare`
                  : displayLocalOnly
                    ? `${displayPersonaSpec.label} (🔒 Privacy Lock 100% locale)`
                    : 'Seleziona profilo dominio o agente'
              }
            >
              {displayPersonaSpec?.avatar_url ? (
                <img src={displayPersonaSpec.avatar_url} alt={displayPersonaSpec.label} className="h-4 w-4 rounded-full object-cover shrink-0" />
              ) : displayLocalOnly ? (
                <Lock className="h-3 w-3 shrink-0" />
              ) : (
                <span className={`h-2 w-2 rounded-full shrink-0 ${displayColorTheme.swatch}`} />
              )}
              <select
                value={displayPersonaId}
                onChange={e => {
                  onClearLastTurnAgentMeta?.();
                  quickToggleSetting({ persona: e.target.value });
                }}
                className="bg-transparent border-0 outline-none font-medium cursor-pointer text-current max-w-[140px] truncate"
                aria-label="Profilo dominio assistente"
              >
                {personaOptions.map(p => (
                  <option key={p.id} value={p.id}>
                    {isAutoHandoffPill && p.id === displayPersonaId ? `⚡ ${p.label}` : p.label}
                  </option>
                ))}
              </select>
            </span>

            <span
              className="inline-flex items-center gap-1 px-2 sm:px-2.5 py-1 rounded-full text-xs font-medium bg-[#F3F1EA] text-zinc-700 shrink-0 whitespace-nowrap"
              title="Livello di pensiero del modello (ragionamento)"
            >
              <Brain className="h-3.5 w-3.5" />
              <select
                value={settings.reasoning_effort || 'medium'}
                onChange={e => quickToggleSetting({ reasoning_effort: e.target.value as GlobalSettings['reasoning_effort'] })}
                className="bg-transparent border-0 outline-none font-medium cursor-pointer text-zinc-700"
                aria-label="Livello di pensiero"
              >
                <option value="off">Spento</option>
                <option value="low">Basso</option>
                <option value="medium">Medio</option>
                <option value="high">Alto</option>
              </select>
            </span>

            <button
              type="button"
              onClick={() => quickToggleSetting({ agent_mode: settings.agent_mode !== 'off' ? 'off' : 'on' })}
              className={`px-2 sm:px-2.5 py-1 rounded-full text-xs font-semibold transition-colors cursor-pointer shrink-0 whitespace-nowrap ${
                settings.agent_mode !== 'off'
                  ? settings.agent_access_level === 'full'
                    ? 'bg-amber-500/15 text-amber-800'
                    : 'bg-emerald-600/12 text-emerald-800'
                  : 'bg-[#F3F1EA] text-zinc-500 hover:bg-[#ECE9E2]'
              }`}
              title="Agente PC (tool su file, codice e sistema). Il controllo del mouse/tastiera/desktop si abilita con l'interruttore Controllo PC ON oppure chiedendolo esplicitamente."
            >
              {settings.agent_mode !== 'off'
                ? settings.agent_access_level === 'full'
                  ? '🤖 Agente PC · Full'
                  : '🤖 Agente PC'
                : 'Agente PC off'}
            </button>

            <button
              type="button"
              onClick={() => quickToggleSetting({ pc_control: settings.pc_control === 'on' ? 'off' : 'on' })}
              className={`px-2 sm:px-2.5 py-1 rounded-full text-xs font-semibold transition-colors cursor-pointer shrink-0 whitespace-nowrap ${
                settings.pc_control === 'on'
                  ? 'bg-emerald-600/15 text-emerald-800'
                  : 'bg-[#F3F1EA] text-zinc-500 hover:bg-[#ECE9E2]'
              }`}
              title="Controllo PC (mouse/tastiera/GUI). ON: sempre disponibile in chat. OFF: solo se lo chiedi esplicitamente. Le azioni rischiose chiedono comunque conferma."
            >
              {settings.pc_control === 'on' ? '🖱️ Controllo PC ON' : '🖱️ Controllo PC OFF'}
            </button>

            <button
              type="button"
              onClick={() => quickToggleSetting({ web_search: settings.web_search === 'on' ? 'off' : 'on' })}
              className={`px-2 sm:px-2.5 py-1 rounded-full text-xs font-semibold transition-colors cursor-pointer shrink-0 whitespace-nowrap ${
                settings.web_search === 'on'
                  ? 'bg-zinc-900 text-white'
                  : 'bg-[#F3F1EA] text-zinc-500 hover:bg-[#ECE9E2]'
              }`}
              title="Attiva/Disattiva ricerca web in tempo reale (usata per notizie, prezzi, voli, meteo...)"
            >
              {settings.web_search === 'on' ? '🌐 Web' : 'Offline'}
            </button>

            <button
              type="button"
              onClick={onToggleAutoVoice}
              className={`flex items-center gap-1 px-2 sm:px-2.5 py-1 rounded-full text-xs font-medium transition-colors cursor-pointer shrink-0 whitespace-nowrap ${
                autoVoiceReply ? 'bg-zinc-900 text-white' : 'bg-[#F3F1EA] text-zinc-500 hover:bg-[#ECE9E2]'
              }`}
              title="Leggi automaticamente ad alta voce le risposte AI"
            >
              {autoVoiceReply ? <Volume2 className="h-3.5 w-3.5" /> : <VolumeX className="h-3.5 w-3.5" />}
              <span className="hidden sm:inline">Voce</span>
            </button>

            <span className="hidden sm:inline text-[11px] font-mono text-zinc-500 px-1.5">
              {status?.context_size ? `${Math.round(status.context_size / 1024)}K` : `${Math.round((settings.context_window || 51200) / 1024)}K`}
            </span>

            {routePreview && (
              <span
                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-medium max-w-[230px] truncate ${
                  routePreview.target === 'blocked'
                    ? 'bg-amber-100 text-amber-900'
                    : routePreview.target === 'device'
                      ? 'bg-emerald-50 text-emerald-800'
                      : 'bg-[#F3F1EA] text-zinc-600'
                }`}
                title={routePreview.reason}
              >
                <span className="truncate">{routePreview.badgeLabel}</span>
              </span>
            )}
          </div>

          <div className="flex items-center gap-1 sm:gap-1.5 shrink-0">
            {onAddFiles && (
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="flex h-11 w-11 sm:h-9 sm:w-9 items-center justify-center rounded-full bg-[#F3F1EA] hover:bg-[#ECE9E2] text-zinc-700 shrink-0 transition-all cursor-pointer"
                title="Allega file o immagine"
                aria-label="Allega file o immagine"
              >
                <Paperclip className="h-4 w-4" />
              </button>
            )}

            {onExportChat && (
              <button
                type="button"
                onClick={onExportChat}
                disabled={!canExportChat}
                className="hidden sm:flex h-9 w-9 items-center justify-center rounded-full bg-[#F3F1EA] hover:bg-[#ECE9E2] text-zinc-700 shrink-0 transition-all cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed"
                title="Esporta la chat corrente in Markdown (.md)"
                aria-label="Esporta chat in Markdown"
              >
                <FileDown className="h-4 w-4" />
              </button>
            )}

            <button
              type="button"
              onClick={onToggleDictation}
              className={`flex h-11 w-11 sm:h-9 sm:w-9 items-center justify-center rounded-full shrink-0 transition-all cursor-pointer ${
                isDictating
                  ? 'bg-red-600/15 text-red-700 border border-red-500/40 animate-pulse'
                  : 'bg-[#F3F1EA] hover:bg-[#ECE9E2] text-zinc-700'
              }`}
              title={isDictating ? 'Ferma dettatura' : 'Detta con microfono'}
              aria-label={isDictating ? 'Ferma dettatura' : 'Detta con microfono'}
            >
              <Mic className="h-4 w-4" />
            </button>

            <button
              type="button"
              onClick={() => {
                unlockSharedAudioSync();
                onOpenVoiceLive();
              }}
              className="flex h-11 sm:h-9 px-3 items-center justify-center gap-1.5 rounded-full bg-[#F1EFE9] hover:bg-[#ECE9E2] border border-[#ECE9E2] text-zinc-800 text-xs font-medium shrink-0 transition-all cursor-pointer"
              title="Apri Chat Vocale Live"
              aria-label="Apri Chat Vocale Live"
            >
              <AudioWaveform className="h-4 w-4" />
              <span className="hidden sm:inline">Live</span>
            </button>

            {isStreaming ? (
              <>
                <button
                  type="submit"
                  disabled={!inputText.trim() && attachments.length === 0}
                  className="flex h-11 w-11 sm:h-9 sm:w-9 items-center justify-center rounded-full bg-zinc-900 hover:bg-zinc-800 disabled:bg-[#F3F1EA] disabled:text-zinc-400 text-white shrink-0 transition-all cursor-pointer shadow-2xs"
                  title={queuedMessages.length > 0 ? 'Invia altro messaggio in coda' : 'Invia: parte appena finisce la risposta attuale'}
                  aria-label="Invia messaggio in coda"
                >
                  <Send className="h-4 w-4" />
                </button>
                <button
                  type="button"
                  onClick={onStopStreaming}
                  className="flex h-11 w-11 sm:h-9 sm:w-9 items-center justify-center rounded-full bg-red-600 hover:bg-red-500 active:scale-95 text-white shrink-0 transition-all cursor-pointer"
                  title="Interrompi generazione"
                  aria-label="Interrompi generazione"
                >
                  <Square className="h-4 w-4" />
                </button>
              </>
            ) : (
              <button
                type="submit"
                disabled={!inputText.trim() && attachments.length === 0}
                className="flex h-11 w-11 sm:h-9 sm:w-9 items-center justify-center rounded-full bg-zinc-900 hover:bg-zinc-800 disabled:bg-[#F3F1EA] disabled:text-zinc-400 text-white shrink-0 transition-all cursor-pointer shadow-2xs"
                title="Invia messaggio"
                aria-label="Invia messaggio"
              >
                <Send className="h-4 w-4" />
              </button>
            )}
          </div>
        </div>
      </form>
      <div className="text-center text-[10px] leading-tight text-zinc-500 mt-1.5 px-2">
        {t('composerDisclaimer')}
      </div>
    </div>
  );
}
