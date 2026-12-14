import { useState } from 'react';
import {
  Bot,
  CalendarClock,
  ChevronDown,
  ChevronRight,
  MessageCircle,
  Pencil,
  Play,
  Plus,
  Send,
  ShieldAlert,
  ShieldCheck,
  Square,
  Trash2,
  Volume2,
  X,
} from 'lucide-react';
import type { ApiUrlResolver } from '../lib/api';
import { EMPTY_AGENT_FORM, useAgents, type AgentFormState } from '../hooks/useAgents';
import type { CustomAgent } from '../types';

const DAY_LABELS = ['Lunedì', 'Martedì', 'Mercoledì', 'Giovedì', 'Venerdì', 'Sabato', 'Domenica'];

const ACCESS_LABELS: Record<string, string> = {
  sandbox: 'Sandbox (sola lettura)',
  standard: 'Standard (protetto)',
  full: 'Completo (fidato)',
};

function scheduleLabel(agent: CustomAgent): string {
  if (agent.schedule === 'daily') return `Ogni giorno alle ${agent.schedule_time}`;
  if (agent.schedule === 'weekly') {
    return `${DAY_LABELS[agent.schedule_day % 7] ?? '?'} alle ${agent.schedule_time}`;
  }
  return 'Solo manuale';
}

function formatDateTime(iso: string | null): string {
  if (!iso) return '—';
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}

export function AgentsView({ getApi }: { getApi: ApiUrlResolver }) {
  const {
    agents,
    runs,
    loading,
    runningId,
    error,
    setError,
    saveAgent,
    toggleEnabled,
    deleteAgent,
    runAgent,
    chatAgentId,
    chatMessages,
    chatSending,
    openChat,
    closeChat,
    sendChat,
    clearChat,
    interactions,
    voiceOptions,
    speakingMsgId,
    speakMessage,
  } = useAgents(getApi);

  const [formOpen, setFormOpen] = useState(false);
  const [editingId, setEditingId] = useState<string | null>(null);
  const [form, setForm] = useState<AgentFormState>(EMPTY_AGENT_FORM);
  const [saving, setSaving] = useState(false);
  const [expandedRunId, setExpandedRunId] = useState<string | null>(null);
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [chatInput, setChatInput] = useState('');

  const openCreate = () => {
    setForm(EMPTY_AGENT_FORM);
    setEditingId(null);
    setFormOpen(true);
    setError('');
  };

  const openEdit = (agent: CustomAgent) => {
    setForm({
      name: agent.name,
      purpose: agent.purpose,
      tasks: (agent.tasks || []).join('\n'),
      schedule: agent.schedule,
      schedule_time: agent.schedule_time,
      schedule_day: agent.schedule_day,
      access_level: agent.access_level,
      voice: agent.voice || '',
    });
    setEditingId(agent.id);
    setFormOpen(true);
    setError('');
  };

  const handleSave = async () => {
    if (!form.name.trim()) {
      setError('Il nome è obbligatorio');
      return;
    }
    setSaving(true);
    const ok = await saveAgent(form, editingId);
    setSaving(false);
    if (ok) setFormOpen(false);
  };

  return (
    <div className="flex-1 overflow-y-auto pb-24 md:pb-8">
      <div className="max-w-3xl mx-auto px-4 pt-6">
        {/* Header */}
        <div className="flex items-center justify-between mb-5">
          <div>
            <h1 className="text-xl font-semibold text-zinc-900 flex items-center gap-2">
              <Bot className="h-5 w-5 text-emerald-600" />
              I miei agenti
            </h1>
            <p className="text-sm text-zinc-500 mt-1">
              Agenti personalizzati con scopo, task ricorrenti e chat personale.
            </p>
          </div>
          <button
            onClick={openCreate}
            className="flex items-center gap-1.5 px-4 py-2 rounded-full bg-emerald-600 text-white text-sm font-medium hover:bg-emerald-700 transition-colors cursor-pointer"
          >
            <Plus className="h-4 w-4" />
            Nuovo agente
          </button>
        </div>

        {error && (
          <div className="mb-4 px-4 py-2.5 rounded-xl bg-red-50 border border-red-200 text-sm text-red-700 flex items-center justify-between">
            <span>{error}</span>
            <button onClick={() => setError('')} className="cursor-pointer" aria-label="Chiudi errore">
              <X className="h-4 w-4" />
            </button>
          </div>
        )}

        {/* Lista agenti */}
        {loading && agents.length === 0 ? (
          <div className="text-sm text-zinc-500 py-8 text-center">Carico agenti…</div>
        ) : agents.length === 0 ? (
          <div className="text-center py-12 px-6 rounded-2xl border border-dashed border-zinc-300">
            <Bot className="h-8 w-8 mx-auto text-zinc-400 mb-3" />
            <p className="text-sm text-zinc-600 font-medium">Nessun agente creato</p>
            <p className="text-xs text-zinc-500 mt-1">
              Crea il tuo primo agente: dargli un nome, uno scopo e dei task da eseguire a mano o a orario fisso.
            </p>
          </div>
        ) : (
          <div className="space-y-3">
            {agents.map(agent => (
              <div
                key={agent.id}
                className="rounded-2xl border border-zinc-200 bg-white p-4 shadow-sm"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2 flex-wrap">
                      <span className="font-semibold text-zinc-900">{agent.name}</span>
                      {!agent.enabled && (
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-zinc-100 text-zinc-500 font-medium">
                          in pausa
                        </span>
                      )}
                      <span className="text-[10px] px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 font-medium flex items-center gap-1">
                        <CalendarClock className="h-3 w-3" />
                        {scheduleLabel(agent)}
                      </span>
                      <span className="text-[10px] px-2 py-0.5 rounded-full bg-zinc-50 text-zinc-500 flex items-center gap-1">
                        {agent.access_level === 'full' ? (
                          <ShieldAlert className="h-3 w-3 text-amber-600" />
                        ) : (
                          <ShieldCheck className="h-3 w-3 text-emerald-600" />
                        )}
                        {ACCESS_LABELS[agent.access_level] ?? agent.access_level}
                      </span>
                      {agent.voice && (
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-purple-50 text-purple-700 font-medium flex items-center gap-1">
                          <Volume2 className="h-3 w-3" />
                          {voiceOptions.find(v => v.id === agent.voice)?.label || agent.voice}
                        </span>
                      )}
                    </div>
                    {agent.purpose && (
                      <p className="text-sm text-zinc-600 mt-1.5">{agent.purpose}</p>
                    )}
                    {agent.tasks && agent.tasks.length > 0 && (
                      <ul className="mt-2 space-y-0.5">
                        {agent.tasks.map((t, i) => (
                          <li key={i} className="text-xs text-zinc-500 truncate">
                            • {t}
                          </li>
                        ))}
                      </ul>
                    )}
                    <p className="text-[11px] text-zinc-400 mt-2">
                      Ultima esecuzione: {formatDateTime(agent.last_run_at)}
                    </p>
                  </div>
                  <div className="flex items-center gap-1.5 shrink-0">
                    <button
                      onClick={() => void openChat(agent.id)}
                      className="flex items-center gap-1 px-3 py-1.5 rounded-full border border-emerald-200 text-emerald-700 text-xs font-medium hover:bg-emerald-50 transition-colors cursor-pointer"
                      title="Apri la chat con questo agente"
                    >
                      <MessageCircle className="h-3.5 w-3.5" />
                      Chat
                    </button>
                    <button
                      onClick={() => void runAgent(agent.id)}
                      disabled={runningId === agent.id}
                      className="flex items-center gap-1 px-3 py-1.5 rounded-full bg-emerald-600 text-white text-xs font-medium hover:bg-emerald-700 disabled:opacity-50 transition-colors cursor-pointer"
                      title="Esegui ora"
                    >
                      <Play className="h-3.5 w-3.5" />
                      {runningId === agent.id ? 'In corso…' : 'Esegui'}
                    </button>
                    <button
                      onClick={() => void toggleEnabled(agent)}
                      className="px-2.5 py-1.5 rounded-full text-xs font-medium border border-zinc-200 text-zinc-600 hover:bg-zinc-50 transition-colors cursor-pointer"
                      title={agent.enabled ? 'Metti in pausa' : 'Riattiva'}
                    >
                      {agent.enabled ? 'Pausa' : 'Riattiva'}
                    </button>
                    <button
                      onClick={() => openEdit(agent)}
                      className="p-1.5 rounded-full text-zinc-500 hover:bg-zinc-100 transition-colors cursor-pointer"
                      title="Modifica"
                    >
                      <Pencil className="h-4 w-4" />
                    </button>
                    <button
                      onClick={() => setConfirmDeleteId(agent.id)}
                      className="p-1.5 rounded-full text-zinc-500 hover:bg-red-50 hover:text-red-600 transition-colors cursor-pointer"
                      title="Elimina"
                    >
                      <Trash2 className="h-4 w-4" />
                    </button>
                  </div>
                </div>

                {confirmDeleteId === agent.id && (
                  <div className="mt-3 flex items-center justify-between gap-2 px-3 py-2 rounded-xl bg-red-50 border border-red-200">
                    <span className="text-xs text-red-700">
                      Eliminare "{agent.name}"? Lo storico delle esecuzioni verrà rimosso.
                    </span>
                    <div className="flex gap-2">
                      <button
                        onClick={() => setConfirmDeleteId(null)}
                        className="px-3 py-1 rounded-full text-xs border border-zinc-200 text-zinc-600 cursor-pointer"
                      >
                        Annulla
                      </button>
                      <button
                        onClick={() => {
                          void deleteAgent(agent.id);
                          setConfirmDeleteId(null);
                        }}
                        className="px-3 py-1 rounded-full text-xs bg-red-600 text-white cursor-pointer"
                      >
                        Elimina
                      </button>
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}

        {/* Storico esecuzioni */}
        <div className="mt-8">
          <h2 className="text-sm font-semibold text-zinc-700 mb-3">Storico esecuzioni</h2>
          {runs.length === 0 ? (
            <p className="text-xs text-zinc-500">Nessuna esecuzione registrata.</p>
          ) : (
            <div className="space-y-2">
              {runs.map(run => {
                const agent = agents.find(a => a.id === run.agent_id);
                const expanded = expandedRunId === run.id;
                return (
                  <div key={run.id} className="rounded-xl border border-zinc-200 bg-white">
                    <button
                      onClick={() => setExpandedRunId(expanded ? null : run.id)}
                      className="w-full flex items-center gap-3 px-4 py-2.5 text-left cursor-pointer"
                    >
                      {expanded ? (
                        <ChevronDown className="h-4 w-4 text-zinc-400 shrink-0" />
                      ) : (
                        <ChevronRight className="h-4 w-4 text-zinc-400 shrink-0" />
                      )}
                      <span className="text-sm font-medium text-zinc-800 truncate">
                        {agent?.name ?? run.agent_id.slice(0, 8)}
                      </span>
                      <span
                        className={`text-[10px] px-2 py-0.5 rounded-full font-medium ${
                          run.status === 'ok'
                            ? 'bg-emerald-50 text-emerald-700'
                            : run.status === 'error'
                              ? 'bg-red-50 text-red-700'
                              : 'bg-amber-50 text-amber-700'
                        }`}
                      >
                        {run.status === 'ok' ? 'completato' : run.status === 'error' ? 'errore' : 'in corso'}
                      </span>
                      <span className="text-[10px] px-2 py-0.5 rounded-full bg-zinc-50 text-zinc-500">
                        {run.trigger === 'schedule' ? 'pianificato' : 'manuale'}
                      </span>
                      <span className="text-[11px] text-zinc-400 ml-auto shrink-0">
                        {formatDateTime(run.started_at)}
                      </span>
                    </button>
                    {expanded && (
                      <div className="px-4 pb-3">
                        <pre className="text-xs text-zinc-600 whitespace-pre-wrap bg-zinc-50 rounded-lg p-3 max-h-64 overflow-y-auto">
                          {run.output || '(nessun output)'}
                        </pre>
                      </div>
                    )}
                  </div>
                );
              })}
            </div>
          )}
        </div>

        {/* Conversazioni tra agenti */}
        <div className="mt-8">
          <h2 className="text-sm font-semibold text-zinc-700 mb-1">Cosa si dicono</h2>
          <p className="text-[11px] text-zinc-500 mb-3">
            Quando un agente consulta un altro agente durante un task o una chat, lo scambio finisce qui.
          </p>
          {interactions.length === 0 ? (
            <p className="text-xs text-zinc-500">Nessuna conversazione tra agenti registrata.</p>
          ) : (
            <div className="space-y-2">
              {interactions.map(it => {
                const from = agents.find(a => a.id === it.from_agent);
                const to = agents.find(a => a.id === it.to_agent);
                return (
                  <div key={it.id} className="rounded-xl border border-zinc-200 bg-white px-4 py-3">
                    <div className="flex items-center gap-2 text-xs">
                      <span className="font-semibold text-zinc-800">{from?.name ?? '?'}</span>
                      <span className="text-zinc-400">→</span>
                      <span className="font-semibold text-zinc-800">{to?.name ?? '?'}</span>
                      <span className="text-[10px] text-zinc-400 ml-auto shrink-0">
                        {formatDateTime(it.created_at)}
                      </span>
                    </div>
                    <p className="text-xs text-zinc-600 mt-1.5 whitespace-pre-wrap">
                      <span className="text-zinc-400">Domanda: </span>
                      {it.message}
                    </p>
                    <pre className="text-xs text-zinc-700 whitespace-pre-wrap bg-zinc-50 rounded-lg p-2.5 mt-1.5 max-h-40 overflow-y-auto">
                      {it.reply || '(nessuna risposta)'}
                    </pre>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      {/* Form crea/modifica */}
      {formOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-lg max-h-[85vh] overflow-y-auto rounded-2xl bg-white p-5 shadow-xl">
            <div className="flex items-center justify-between mb-4">
              <h2 className="text-base font-semibold text-zinc-900">
                {editingId ? 'Modifica agente' : 'Nuovo agente'}
              </h2>
              <button
                onClick={() => setFormOpen(false)}
                className="p-1.5 rounded-full text-zinc-500 hover:bg-zinc-100 cursor-pointer"
                aria-label="Chiudi"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="space-y-3.5">
              <div>
                <label className="block text-xs font-medium text-zinc-600 mb-1">Nome *</label>
                <input
                  value={form.name}
                  onChange={e => setForm(f => ({ ...f, name: e.target.value }))}
                  maxLength={80}
                  placeholder="Es. Assistente News"
                  className="w-full px-3 py-2 rounded-xl border border-zinc-300 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-zinc-600 mb-1">Scopo</label>
                <textarea
                  value={form.purpose}
                  onChange={e => setForm(f => ({ ...f, purpose: e.target.value }))}
                  maxLength={2000}
                  rows={2}
                  placeholder="Es. Tenere d'occhio le notizie di tecnologia AI e fare riassunti brevi."
                  className="w-full px-3 py-2 rounded-xl border border-zinc-300 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500 resize-none"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-zinc-600 mb-1">
                  Task (uno per riga — opzionale)
                </label>
                <textarea
                  value={form.tasks}
                  onChange={e => setForm(f => ({ ...f, tasks: e.target.value }))}
                  rows={4}
                  placeholder={'Cerca le notizie AI più importanti di oggi\nFai un riassunto in 5 punti\nSalva in memoria i punti chiave'}
                  className="w-full px-3 py-2 rounded-xl border border-zinc-300 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500 resize-none"
                />
              </div>
              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block text-xs font-medium text-zinc-600 mb-1">Frequenza</label>
                  <select
                    value={form.schedule}
                    onChange={e =>
                      setForm(f => ({ ...f, schedule: e.target.value as AgentFormState['schedule'] }))
                    }
                    className="w-full px-3 py-2 rounded-xl border border-zinc-300 text-sm bg-white cursor-pointer"
                  >
                    <option value="off">Solo manuale</option>
                    <option value="daily">Giornaliero</option>
                    <option value="weekly">Settimanale</option>
                  </select>
                </div>
                {form.schedule !== 'off' && (
                  <div>
                    <label className="block text-xs font-medium text-zinc-600 mb-1">Ora</label>
                    <input
                      type="time"
                      value={form.schedule_time}
                      onChange={e => setForm(f => ({ ...f, schedule_time: e.target.value }))}
                      className="w-full px-3 py-2 rounded-xl border border-zinc-300 text-sm bg-white"
                    />
                  </div>
                )}
                {form.schedule === 'weekly' && (
                  <div>
                    <label className="block text-xs font-medium text-zinc-600 mb-1">Giorno</label>
                    <select
                      value={form.schedule_day}
                      onChange={e =>
                        setForm(f => ({ ...f, schedule_day: Number(e.target.value) }))
                      }
                      className="w-full px-3 py-2 rounded-xl border border-zinc-300 text-sm bg-white cursor-pointer"
                    >
                      {DAY_LABELS.map((d, i) => (
                        <option key={i} value={i}>
                          {d}
                        </option>
                      ))}
                    </select>
                  </div>
                )}
              </div>
              <div>
                <label className="block text-xs font-medium text-zinc-600 mb-1">Livello di accesso</label>
                <select
                  value={form.access_level}
                  onChange={e =>
                    setForm(f => ({ ...f, access_level: e.target.value as AgentFormState['access_level'] }))
                  }
                  className="w-full px-3 py-2 rounded-xl border border-zinc-300 text-sm bg-white cursor-pointer"
                >
                  <option value="sandbox">Sandbox (sola lettura)</option>
                  <option value="standard">Standard (protetto)</option>
                  <option value="full">Completo (fidato)</option>
                </select>
                <p className="text-[11px] text-zinc-400 mt-1">
                  Le esecuzioni pianificate usano sempre solo strumenti sicuri (lettura + web + memoria).
                </p>
              </div>
              <div>
                <label className="block text-xs font-medium text-zinc-600 mb-1">Voce</label>
                <select
                  value={form.voice}
                  onChange={e => setForm(f => ({ ...f, voice: e.target.value }))}
                  className="w-full px-3 py-2 rounded-xl border border-zinc-300 text-sm bg-white cursor-pointer"
                >
                  <option value="">Voce di sistema (predefinita)</option>
                  {voiceOptions.map(v => (
                    <option key={v.id} value={v.id}>
                      {v.label || v.name}
                      {v.downloaded === false ? ' (non scaricata)' : ''}
                    </option>
                  ))}
                </select>
                <p className="text-[11px] text-zinc-400 mt-1">
                  Voce usata quando ascolti i messaggi di questo agente nella chat. “TARS · Robot” è lo stile robotico piatto.
                </p>
              </div>
            </div>

            <div className="flex justify-end gap-2 mt-5">
              <button
                onClick={() => setFormOpen(false)}
                className="px-4 py-2 rounded-full text-sm border border-zinc-300 text-zinc-600 hover:bg-zinc-50 cursor-pointer"
              >
                Annulla
              </button>
              <button
                onClick={() => void handleSave()}
                disabled={saving}
                className="px-4 py-2 rounded-full text-sm bg-emerald-600 text-white font-medium hover:bg-emerald-700 disabled:opacity-50 cursor-pointer"
              >
                {saving ? 'Salvo…' : 'Salva'}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* Chat personale dell'agente */}
      {chatAgentId && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-lg h-[80vh] flex flex-col rounded-2xl bg-white shadow-xl overflow-hidden">
            <div className="flex items-center justify-between px-5 py-3.5 border-b border-zinc-200">
              <div className="min-w-0">
                <h2 className="text-base font-semibold text-zinc-900 flex items-center gap-2">
                  <MessageCircle className="h-4 w-4 text-emerald-600 shrink-0" />
                  {agents.find(a => a.id === chatAgentId)?.name ?? 'Chat agente'}
                </h2>
                <p className="text-[11px] text-zinc-500 truncate">
                  {agents.find(a => a.id === chatAgentId)?.purpose || 'Chat personale con memoria'}
                </p>
              </div>
              <div className="flex items-center gap-1.5 shrink-0">
                <button
                  onClick={() => void clearChat()}
                  className="px-2.5 py-1 rounded-full text-[11px] border border-zinc-200 text-zinc-500 hover:bg-zinc-50 cursor-pointer"
                  title="Svuota la conversazione"
                >
                  Svuota
                </button>
                <button
                  onClick={closeChat}
                  className="p-1.5 rounded-full text-zinc-500 hover:bg-zinc-100 cursor-pointer"
                  aria-label="Chiudi chat"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>
            </div>

            <div className="flex-1 overflow-y-auto px-4 py-3 space-y-3 bg-zinc-50">
              {chatMessages.length === 0 ? (
                <p className="text-xs text-zinc-500 text-center py-8">
                  Chiedi ciò che vuoi al tuo agente: ricorda il suo scopo e la conversazione precedente.
                  Con @Nome citi un altro agente e questo può consultarlo.
                </p>
              ) : (
                chatMessages.map(m => (
                  <div
                    key={m.id}
                    className={`flex items-end gap-1.5 ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}
                  >
                    <div
                      className={`max-w-[85%] rounded-2xl px-3.5 py-2 text-sm whitespace-pre-wrap ${
                        m.role === 'user'
                          ? 'bg-emerald-600 text-white'
                          : 'bg-white border border-zinc-200 text-zinc-800'
                      }`}
                    >
                      {m.content}
                    </div>
                    {m.role === 'assistant' && !m.id.startsWith('tmp-') && (
                      <button
                        onClick={() => void speakMessage(m)}
                        className="p-1.5 rounded-full text-zinc-400 hover:bg-zinc-100 hover:text-emerald-600 transition-colors cursor-pointer shrink-0"
                        title={speakingMsgId === m.id ? 'Ferma' : 'Ascolta con la voce dell\'agente'}
                        aria-label="Ascolta messaggio"
                      >
                        {speakingMsgId === m.id ? (
                          <Square className="h-3.5 w-3.5 text-emerald-600" />
                        ) : (
                          <Volume2 className="h-3.5 w-3.5" />
                        )}
                      </button>
                    )}
                  </div>
                ))
              )}
              {chatSending && (
                <div className="flex justify-start">
                  <div className="rounded-2xl px-3.5 py-2 text-sm bg-white border border-zinc-200 text-zinc-400">
                    Sta scrivendo…
                  </div>
                </div>
              )}
            </div>

            <form
              className="flex items-center gap-2 px-4 py-3 border-t border-zinc-200 bg-white"
              onSubmit={async e => {
                e.preventDefault();
                if (!chatInput.trim() || chatSending) return;
                const text = chatInput;
                setChatInput('');
                await sendChat(text);
              }}
            >
              <input
                value={chatInput}
                onChange={e => setChatInput(e.target.value)}
                placeholder="Scrivi un messaggio… (@Nome per citare un agente)"
                maxLength={8000}
                className="flex-1 px-3.5 py-2 rounded-full border border-zinc-300 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500"
              />
              <button
                type="submit"
                disabled={chatSending || !chatInput.trim()}
                className="p-2.5 rounded-full bg-emerald-600 text-white hover:bg-emerald-700 disabled:opacity-50 transition-colors cursor-pointer"
                aria-label="Invia"
              >
                <Send className="h-4 w-4" />
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}