import { useEffect, useState } from 'react';
import {
  AlertTriangle,
  Bot,
  Globe,
  MousePointerClick,
  RotateCcw,
  Settings,
  Sliders,
  Sparkles,
  X,
} from 'lucide-react';
import type { GlobalSettings, PersonaSpec } from '../types';
import type { ChatTurnOverrides } from '../lib/settingsRegistry';

interface SettingsModalProps {
  settingsOpen: boolean;
  setSettingsOpen: (open: boolean) => void;
  activeConvId: string | null;
  chatSettings: GlobalSettings;
  globalSettings: GlobalSettings;
  personas?: PersonaSpec[];
  serverUrl: string;
  onSaveChatOverrides: (patch: ChatTurnOverrides) => void;
  onResetChatOverrides: () => void;
  onOpenGlobalSettings: () => void;
}

/**
 * Modale rapida della chat corrente (OL-16):
 * - Modifica SOLO i parametri per-turno realmente supportati dall'API di chat
 *   (`reasoning_effort`, `web_search`, `agent_mode`, `agent_access_level`,
 *   `pc_control`, `persona`).
 * - Mantiene una bozza locale isolata: "Annulla" ripristina tutto e la chat B
 *   non eredita mai le modifiche applicate solo alla chat A.
 * - I valori globali (`temperature`, `max_tokens`, `context_window`, modelli
 *   predefiniti, server URL) restano dichiarati chiaramente come globali.
 */
export function SettingsModal({
  settingsOpen,
  setSettingsOpen,
  activeConvId,
  chatSettings,
  globalSettings,
  personas = [],
  serverUrl,
  onSaveChatOverrides,
  onResetChatOverrides,
  onOpenGlobalSettings,
}: SettingsModalProps) {
  const [draft, setDraft] = useState<Required<ChatTurnOverrides>>({
    reasoning_effort: chatSettings.reasoning_effort || 'medium',
    web_search: chatSettings.web_search === 'on' ? 'on' : 'off',
    agent_mode: chatSettings.agent_mode === 'off' ? 'off' : 'on',
    agent_access_level: chatSettings.agent_access_level === 'standard' ? 'standard' : 'full',
    pc_control: chatSettings.pc_control === 'on' ? 'on' : 'off',
    persona: chatSettings.persona || 'default',
  });
  const [errorMsg, setErrorMsg] = useState('');

  useEffect(() => {
    if (!settingsOpen) return;
    setDraft({
      reasoning_effort: chatSettings.reasoning_effort || 'medium',
      web_search: chatSettings.web_search === 'on' ? 'on' : 'off',
      agent_mode: chatSettings.agent_mode === 'off' ? 'off' : 'on',
      agent_access_level: chatSettings.agent_access_level === 'standard' ? 'standard' : 'full',
      pc_control: chatSettings.pc_control === 'on' ? 'on' : 'off',
      persona: chatSettings.persona || 'default',
    });
    setErrorMsg('');
  }, [settingsOpen, activeConvId, chatSettings]);

  if (!settingsOpen) return null;

  const isDirty =
    draft.reasoning_effort !== (chatSettings.reasoning_effort || 'medium') ||
    draft.web_search !== (chatSettings.web_search === 'on' ? 'on' : 'off') ||
    draft.agent_mode !== (chatSettings.agent_mode === 'off' ? 'off' : 'on') ||
    draft.agent_access_level !== (chatSettings.agent_access_level === 'standard' ? 'standard' : 'full') ||
    draft.pc_control !== (chatSettings.pc_control === 'on' ? 'on' : 'off') ||
    draft.persona !== (chatSettings.persona || 'default');

  const handleSave = () => {
    try {
      onSaveChatOverrides(draft);
      setSettingsOpen(false);
    } catch (e: any) {
      setErrorMsg(e?.message || 'Impossibile salvare le regolazioni della chat.');
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-zinc-900/35 p-3 sm:p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Regolazioni di questa chat"
    >
      <div className="w-full max-w-lg rounded-3xl border border-[#ECE9E2] bg-white p-5 sm:p-6 space-y-4 shadow-[0_8px_40px_rgba(16,16,16,0.12)] overflow-y-auto max-h-[88dvh]">
        <div className="flex items-center justify-between border-b border-[#ECE9E2] pb-3 gap-2">
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <Sliders className="h-4 w-4 text-emerald-700 shrink-0" />
              <h3 className="font-semibold text-base tracking-tight text-zinc-900 truncate">
                Regolazioni chat
              </h3>
              <span className="rounded-full bg-emerald-50 border border-emerald-200 px-2 py-0.5 text-[10px] font-semibold text-emerald-800 shrink-0">
                Solo questa chat
              </span>
            </div>
            <p className="text-[11px] text-zinc-500 mt-0.5">
              Le altre chat restano invariate e seguono le preferenze globali.
            </p>
          </div>
          <button
            type="button"
            onClick={() => setSettingsOpen(false)}
            className="min-h-[44px] min-w-[44px] sm:min-h-[36px] sm:min-w-[36px] inline-flex items-center justify-center text-zinc-500 hover:text-zinc-900 rounded-full hover:bg-[#F3F1EA] cursor-pointer"
            aria-label="Chiudi"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        {errorMsg && (
          <div className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800 flex items-center gap-2">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            <span>{errorMsg}</span>
          </div>
        )}

        {/* 1. LIVELLO DI RAGIONAMENTO */}
        <div className="space-y-1.5">
          <label className="text-xs font-medium text-zinc-900 flex items-center gap-1.5">
            <Sparkles className="h-3.5 w-3.5 text-zinc-500" />
            Livello di pensiero (Ragionamento)
          </label>
          <div className="grid grid-cols-4 gap-2">
            {(['off', 'low', 'medium', 'high'] as const).map(effort => (
              <button
                key={effort}
                type="button"
                onClick={() => setDraft({ ...draft, reasoning_effort: effort })}
                className={`min-h-[44px] sm:min-h-[36px] px-2 rounded-xl text-xs font-medium border transition-colors cursor-pointer ${
                  draft.reasoning_effort === effort
                    ? 'bg-zinc-900 text-white border-zinc-900 font-semibold'
                    : 'bg-[#FBFAF7] border-[#ECE9E2] text-zinc-600 hover:text-zinc-900'
                }`}
              >
                {effort === 'off' && 'Spento'}
                {effort === 'low' && 'Basso'}
                {effort === 'medium' && 'Medio'}
                {effort === 'high' && 'Alto'}
              </button>
            ))}
          </div>
        </div>

        {/* 2. ACCESSO WEB */}
        <div className="flex items-center justify-between p-3 rounded-2xl bg-[#FBFAF7] border border-[#ECE9E2] gap-3">
          <div className="space-y-0.5 min-w-0">
            <div className="flex items-center gap-2 text-xs font-medium text-zinc-900">
              <Globe className="h-4 w-4 text-zinc-500 shrink-0" />
              <span>Ricerca web in tempo reale</span>
            </div>
            <p className="text-[11px] text-zinc-500">Abilita Google News / Web per i prossimi messaggi di questa chat.</p>
          </div>
          <button
            type="button"
            onClick={() => setDraft({ ...draft, web_search: draft.web_search === 'on' ? 'off' : 'on' })}
            className={`min-w-[48px] h-7 rounded-full transition-colors relative p-0.5 cursor-pointer shrink-0 ${
              draft.web_search === 'on' ? 'bg-emerald-600' : 'bg-[#D8D5CC]'
            }`}
            aria-label="Attiva ricerca web in questa chat"
          >
            <span
              className={`block w-6 h-6 rounded-full bg-white shadow-xs transition-transform ${
                draft.web_search === 'on' ? 'translate-x-5' : 'translate-x-0'
              }`}
            />
          </button>
        </div>

        {/* 3. AGENTE WORKSPACE & CONTROLLO PC */}
        <div className="space-y-2.5 p-3 rounded-2xl bg-[#FBFAF7] border border-[#ECE9E2]">
          <div className="flex items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-xs font-medium text-zinc-900">
              <Bot className="h-4 w-4 text-zinc-500 shrink-0" />
              <span>Agente PC (file e comandi)</span>
            </div>
            <button
              type="button"
              onClick={() => setDraft({ ...draft, agent_mode: draft.agent_mode === 'on' ? 'off' : 'on' })}
              className={`min-w-[48px] h-7 rounded-full transition-colors relative p-0.5 cursor-pointer shrink-0 ${
                draft.agent_mode === 'on' ? 'bg-emerald-600' : 'bg-[#D8D5CC]'
              }`}
              aria-label="Attiva agente in questa chat"
            >
              <span
                className={`block w-6 h-6 rounded-full bg-white shadow-xs transition-transform ${
                  draft.agent_mode === 'on' ? 'translate-x-5' : 'translate-x-0'
                }`}
              />
            </button>
          </div>

          <div className="flex items-center justify-between gap-3 pt-2 border-t border-[#ECE9E2]">
            <div className="flex items-center gap-2 text-xs font-medium text-zinc-900">
              <MousePointerClick className="h-4 w-4 text-zinc-500 shrink-0" />
              <span>Controllo GUI (mouse / tastiera)</span>
            </div>
            <button
              type="button"
              onClick={() => setDraft({ ...draft, pc_control: draft.pc_control === 'on' ? 'off' : 'on' })}
              className={`min-w-[48px] h-7 rounded-full transition-colors relative p-0.5 cursor-pointer shrink-0 ${
                draft.pc_control === 'on' ? 'bg-emerald-600' : 'bg-[#D8D5CC]'
              }`}
              aria-label="Attiva controllo PC in questa chat"
            >
              <span
                className={`block w-6 h-6 rounded-full bg-white shadow-xs transition-transform ${
                  draft.pc_control === 'on' ? 'translate-x-5' : 'translate-x-0'
                }`}
              />
            </button>
          </div>

          <div className="flex items-center justify-between gap-2 pt-2 border-t border-[#ECE9E2]">
            <span className="text-xs font-medium text-zinc-800">Livello accesso</span>
            <div className="inline-flex rounded-full bg-white border border-[#ECE9E2] p-0.5 text-[11px]">
              {(['standard', 'full'] as const).map(lvl => (
                <button
                  key={lvl}
                  type="button"
                  onClick={() => setDraft({ ...draft, agent_access_level: lvl })}
                  className={`px-3 py-1 rounded-full cursor-pointer transition-colors ${
                    draft.agent_access_level === lvl
                      ? 'bg-zinc-900 text-white font-semibold'
                      : 'text-zinc-600 hover:text-zinc-900'
                  }`}
                >
                  {lvl === 'full' ? 'Full' : 'Standard'}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* 4. PROFILO AGENTE PER QUESTA CHAT */}
        {personas.length > 0 && (
          <div className="space-y-1.5">
            <label className="text-xs font-medium text-zinc-900">Profilo / Agente della chat</label>
            <select
              value={draft.persona}
              onChange={e => setDraft({ ...draft, persona: e.target.value })}
              className="w-full min-h-[44px] sm:min-h-[38px] bg-[#FBFAF7] border border-[#ECE9E2] rounded-xl px-3 text-xs text-zinc-900"
            >
              {personas.map(p => (
                <option key={p.id} value={p.id}>{p.label}</option>
              ))}
            </select>
          </div>
        )}

        {/* SEZIONE TRASPARENTE: VALORI GLOBALI */}
        <div className="rounded-2xl border border-[#ECE9E2] bg-[#FBFAF7] p-3.5 space-y-2 text-xs">
          <div className="flex items-center justify-between gap-2">
            <span className="font-semibold text-zinc-800">Valori globali (tutte le chat)</span>
            <span className="rounded-full bg-zinc-200/70 px-2 py-0.5 text-[10px] font-medium text-zinc-700">
              Globale
            </span>
          </div>
          <div className="grid grid-cols-2 gap-x-3 gap-y-1 text-[11px] text-zinc-600">
            <span className="truncate">Temperatura: <strong>{globalSettings.temperature}</strong></span>
            <span className="truncate">Max token: <strong>{globalSettings.max_tokens}</strong></span>
            <span className="truncate">Contesto: <strong>{Math.round((globalSettings.context_window || 51200) / 1024)}K</strong></span>
            <span className="truncate">Modello: <strong>{(globalSettings.default_chat_model || 'Predefinito').split('.')[0]}</strong></span>
            <span className="col-span-2 truncate">Server: <code className="text-[10px]">{serverUrl || 'auto'}</code></span>
          </div>
          <button
            type="button"
            onClick={() => {
              setSettingsOpen(false);
              onOpenGlobalSettings();
            }}
            className="inline-flex items-center gap-1.5 text-[11px] font-semibold text-emerald-800 hover:underline cursor-pointer pt-0.5"
          >
            <Settings className="h-3.5 w-3.5" /> Modifica parametri globali nelle Impostazioni
          </button>
        </div>

        {/* PULSANTI AZIONE MODALE */}
        <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-[#ECE9E2]">
          <button
            type="button"
            onClick={() => {
              onResetChatOverrides();
              setSettingsOpen(false);
            }}
            className="inline-flex items-center gap-1.5 min-h-[44px] sm:min-h-[38px] px-3 rounded-full text-xs font-medium text-zinc-600 hover:text-zinc-900 hover:bg-[#F3F1EA] cursor-pointer"
          >
            <RotateCcw className="h-3.5 w-3.5" /> Ripristina default
          </button>
          <div className="flex items-center gap-2 ml-auto">
            <button
              type="button"
              onClick={() => setSettingsOpen(false)}
              className="min-h-[44px] sm:min-h-[38px] px-4 rounded-full text-xs font-medium text-zinc-600 hover:text-zinc-900 hover:bg-[#F3F1EA] transition-colors cursor-pointer"
            >
              Annulla
            </button>
            <button
              type="button"
              onClick={handleSave}
              className="min-h-[44px] sm:min-h-[38px] px-4 rounded-full bg-zinc-900 hover:bg-zinc-800 text-white text-xs font-medium transition-colors cursor-pointer"
            >
              {isDirty ? 'Salva per questa chat' : 'Fatto'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
