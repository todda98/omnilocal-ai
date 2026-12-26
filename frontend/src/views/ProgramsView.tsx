import { useCallback, useEffect, useRef, useState } from 'react';
import { AppWindow, ArrowLeft, Brain, CheckCircle2, ExternalLink, Pencil, Play, Plus, RefreshCw, ShieldAlert, ShieldCheck, Sparkles, Terminal, Trash2, XCircle } from 'lucide-react';
import { resolveProgramNavigation } from '../lib/navigation';
import { getApiToken } from '../lib/token';
import { attachIframeBackBridge, registerBackHandler } from '../lib/backNavigation';
import { useI18n } from '../lib/i18n';
import { useAppFactoryConsent } from '../hooks/useAppFactoryConsent';
import { AppFactoryConsentDialog } from '../components/AppFactoryConsentDialog';
import type { AppTab } from '../types';

interface Props {
  getApi: (path: string) => string;
  onOpenTab: (tab: AppTab) => void;
  onEditWithJarvis?: (program: any) => void;
}

const CARD = 'bg-white border border-[#E7E3DA] rounded-2xl';
const INPUT = 'rounded-xl border border-[#E7E3DA] bg-white px-3 py-2 text-sm outline-none focus:border-emerald-500 w-full';
const BTN = 'inline-flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium transition-colors cursor-pointer';
const BTN_DARK = `${BTN} bg-zinc-900 text-white hover:bg-zinc-700 disabled:opacity-50`;
const BTN_SOFT = `${BTN} bg-[#F3F1EA] text-zinc-700 hover:bg-[#E7E3DA] disabled:opacity-50`;

export function ProgramsView({ getApi, onOpenTab, onEditWithJarvis }: Props) {
  const { L, lang } = useI18n();
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [busyId, setBusyId] = useState('');
  const [runResult, setRunResult] = useState<any>(null);
  const [webApp, setWebApp] = useState<any>(null);
  const [pendingWebApp, setPendingWebApp] = useState<any>(null);
  const [allowAppFactory, setAllowAppFactory] = useAppFactoryConsent();
  const webAppIframeRef = useRef<HTMLIFrameElement | null>(null);

  useEffect(() => {
    if (!webApp) return;
    return attachIframeBackBridge(
      () => webAppIframeRef.current,
      () => setWebApp(null),
    );
  }, [webApp]);

  useEffect(() => {
    if (!pendingWebApp) return;
    return registerBackHandler(95, () => {
      setPendingWebApp(null);
      return true;
    });
  }, [pendingWebApp]);
  const [showForm, setShowForm] = useState(false);
  const [training, setTraining] = useState<any>(null);
  const [trainingBusy, setTrainingBusy] = useState('');
  const [trainingMsg, setTrainingMsg] = useState('');
  const [form, setForm] = useState({
    name: '', description: '', kind: 'webapp', template: 'static', command: '', args: '', allowlist: 'python, node, git',
    requires_approval: true, timeout_sec: '30', mcp_server_id: '',
  });

  const load = useCallback(async () => {
    try {
      const res = await fetch(getApi('/api/programs/overview'));
      if (!res.ok) throw new Error(`Errore ${res.status}`);
      setData(await res.json());
      setError('');
    } catch (e: any) {
      setError(e?.message || 'Impossibile caricare i programmi');
    } finally {
      setLoading(false);
    }
  }, [getApi]);

  const loadTraining = useCallback(async () => {
    try {
      const res = await fetch(getApi('/api/training/status'));
      if (res.ok) setTraining(await res.json());
    } catch {
      /* il pannello training è opzionale */
    }
  }, [getApi]);

  useEffect(() => { void load(); void loadTraining(); }, [load, loadTraining]);

  const trainingAction = async (action: string, body?: any) => {
    setTrainingBusy(action);
    setTrainingMsg('');
    try {
      const res = await fetch(getApi(`/api/training/${action}`), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: body ? JSON.stringify(body) : undefined,
      });
      const json = await res.json().catch(() => null);
      if (!res.ok) throw new Error(json?.detail || `Errore ${res.status}`);
      setTrainingMsg(json?.message || json?.run?.message || (action === 'dataset/build' ? `Dataset: ${json?.examples_count ?? 0} esempi` : 'Operazione completata'));
      await loadTraining();
    } catch (e: any) {
      setTrainingMsg(e?.message || 'Operazione non riuscita');
    } finally {
      setTrainingBusy('');
    }
  };

  const requestOpenWebApp = (prog: any) => {
    if (prog?.builtin || allowAppFactory) {
      setWebApp(prog);
      return;
    }
    setPendingWebApp(prog);
  };

  const run = async (prog: any) => {
    const resolved = resolveProgramNavigation(prog);
    if (resolved.type === 'internal') {
      onOpenTab(resolved.tab);
      return;
    }
    if (resolved.type === 'webapp') {
      requestOpenWebApp(prog);
      return;
    }
    if (resolved.type === 'invalid') {
      setError(resolved.message);
      return;
    }
    if (prog.requires_approval) {
      const preview = prog.kind === 'cli' ? `"${prog.command}" ${(prog.args || []).join(' ')}` : 'scoperta strumenti MCP';
      if (!window.confirm(`Approvare l'esecuzione di "${prog.name}"?\n\n${preview}`)) return;
    }
    setBusyId(prog.id);
    try {
      const path = prog.kind === 'mcp' ? `/api/programs/${prog.id}/discover` : `/api/programs/${prog.id}/run`;
      const res = await fetch(getApi(path), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(prog.kind === 'mcp' ? {} : { approved: true }),
      });
      const json = await res.json().catch(() => null);
      if (!res.ok) throw new Error(json?.detail || `Errore ${res.status}`);
      setRunResult({ program: prog.name, ...json });
      await load();
    } catch (e: any) {
      setError(e?.message || 'Esecuzione non riuscita');
    } finally {
      setBusyId('');
    }
  };

  const remove = async (prog: any) => {
    if (!window.confirm(`Eliminare il programma "${prog.name}"?`)) return;
    try {
      const res = await fetch(getApi(`/api/programs/${prog.id}`), { method: 'DELETE' });
      if (!res.ok) {
        const json = await res.json().catch(() => null);
        throw new Error(json?.detail || `Errore ${res.status}`);
      }
      await load();
    } catch (e: any) {
      setError(e?.message || 'Eliminazione non riuscita');
    }
  };

  const create = async () => {
    if (!form.name.trim()) { setError('Il nome è obbligatorio'); return; }
    try {
      if (form.kind === 'webapp') {
        const res = await fetch(getApi('/api/apps/factory/create'), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            name: form.name.trim(),
            description: form.description.trim(),
            template: form.template || 'static',
          }),
        });
        const json = await res.json().catch(() => null);
        if (!res.ok) throw new Error(json?.detail || `Errore ${res.status}`);
        setShowForm(false);
        setForm({ ...form, name: '', description: '', command: '', args: '', mcp_server_id: '' });
        await load();
        if (json?.program) {
          requestOpenWebApp(json.program);
        }
        return;
      }
      const args = form.args.trim() ? form.args.trim().split(/\s+/) : [];
      const allowlist = form.allowlist.split(',').map(s => s.trim()).filter(Boolean);
      const res = await fetch(getApi('/api/programs'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: form.name.trim(), description: form.description.trim(), kind: form.kind,
          command: form.kind === 'cli' ? form.command.trim() : '',
          args, allowlist, requires_approval: form.requires_approval,
          timeout_sec: Number(form.timeout_sec) || 30,
          mcp_server_id: form.kind === 'mcp' ? form.mcp_server_id : '',
        }),
      });
      const json = await res.json().catch(() => null);
      if (!res.ok) throw new Error(json?.detail || `Errore ${res.status}`);
      setShowForm(false);
      setForm({ ...form, name: '', description: '', command: '', args: '', mcp_server_id: '' });
      await load();
    } catch (e: any) {
      setError(e?.message || 'Creazione non riuscita');
    }
  };

  const programs: any[] = data?.programs || [];
  const servers: any[] = data?.mcp_servers || [];
  const runs: any[] = data?.runs || [];

  return (
    <div className="flex-1 overflow-y-auto min-h-0 px-4 md:px-8 py-6 pb-24 md:pb-8">
      <div className="max-w-6xl mx-auto space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-2xl font-semibold tracking-tight text-zinc-900">{L('Programmi', 'Programs')}</h2>
            <p className="text-sm text-zinc-500">{L('App interne, comandi locali e connettori MCP. Nulla parte senza approvazione e allowlist.', 'Internal web apps, local CLI commands, and MCP connectors. Nothing runs without approval and allowlist.')}</p>
          </div>
          <div className="flex gap-2">
            <button type="button" className={BTN_SOFT} onClick={() => void load()} disabled={loading}><RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} /> {L('Aggiorna', 'Refresh')}</button>
            <button type="button" className={BTN_DARK} onClick={() => setShowForm(v => !v)}><Plus className="h-3.5 w-3.5" /> {L('Nuovo programma', 'New Program')}</button>
          </div>
        </div>

        {error && (
          <div className="rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700 flex items-center justify-between gap-3">
            <span>{error}</span>
            <button type="button" onClick={() => setError('')} className="cursor-pointer"><XCircle className="h-4 w-4" /></button>
          </div>
        )}

        <div className="rounded-2xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900 space-y-2">
          <div className="flex items-start gap-2">
            <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5 text-amber-700" />
            <div>
              <div className="font-semibold">{L('App Factory: codice same-origin', 'App Factory: same-origin code')}</div>
              <p className="mt-0.5 text-[11px] text-amber-800">
                {L(
                  "Le app create con App Factory eseguono HTML/JS nel browser con l'origine di OmniLocal e possono leggere il token API locale. Non sono un sandbox: aprile solo se ti fidi del codice. Dettagli in docs/APP_FACTORY_SECURITY.md.",
                  "Apps created with App Factory run HTML/JS in the browser with OmniLocal's origin and can read the local API token. They are not a sandbox: open them only if you trust the code. Details in docs/APP_FACTORY_SECURITY.md.",
                )}
              </p>
            </div>
          </div>
          <label className="flex items-center gap-2 font-medium cursor-pointer">
            <input
              type="checkbox"
              checked={allowAppFactory}
              onChange={e => setAllowAppFactory(e.target.checked)}
              className="accent-emerald-600"
            />
            {L('Consenti App Factory (apri senza chiedere)', 'Allow App Factory (open without asking)')}
          </label>
        </div>

        {showForm && (
          <div className={`${CARD} p-4 space-y-3`}>
            <div className="font-semibold text-zinc-900">{L('Nuovo programma', 'New Program')}</div>
            <div className="grid md:grid-cols-3 gap-2">
              <input className={INPUT} placeholder={L('Nome (es. Bloc Note)', 'Name (e.g. Scratchpad)')} value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} />
              <input className={`${INPUT} md:col-span-2`} placeholder={L('Descrizione (opzionale)', 'Description (optional)')} value={form.description} onChange={e => setForm({ ...form, description: e.target.value })} />
              <select className={INPUT} value={form.kind} onChange={e => setForm({ ...form, kind: e.target.value })}>
                <option value="webapp">{L('App Web Interna (App Factory)', 'Internal Web App (App Factory)')}</option>
                <option value="cli">{L('Comando CLI', 'CLI Command')}</option>
                <option value="mcp">{L('Connettore MCP', 'MCP Connector')}</option>
              </select>
              {form.kind === 'webapp' ? (
                <select className={`${INPUT} md:col-span-2`} value={form.template} onChange={e => setForm({ ...form, template: e.target.value })}>
                  <option value="static">{L('Template Note & Appunti (salvataggio locale in SQLite)', 'Notes & Scratchpad Template (local SQLite sync)')}</option>
                  <option value="checklist">{L('Template Checklist / Lista attività', 'Checklist / Task List Template')}</option>
                </select>
              ) : form.kind === 'cli' ? (
                <>
                  <input className={`${INPUT} md:col-span-2`} placeholder={L('Comando eseguibile (es. "python" o "C:\\...\\script.exe")', 'Executable command (e.g. "python" or "/usr/bin/...")')} value={form.command} onChange={e => setForm({ ...form, command: e.target.value })} />
                  <input className={INPUT} placeholder={L('Argomenti separati da spazio', 'Space-separated arguments')} value={form.args} onChange={e => setForm({ ...form, args: e.target.value })} />
                  <input className={`${INPUT} md:col-span-2`} placeholder={L('Allowlist (separata da virgole)', 'Allowlist (comma-separated)')} value={form.allowlist} onChange={e => setForm({ ...form, allowlist: e.target.value })} />
                  <input className={INPUT} placeholder={L('Timeout secondi', 'Timeout (seconds)')} inputMode="numeric" value={form.timeout_sec} onChange={e => setForm({ ...form, timeout_sec: e.target.value })} />
                </>
              ) : (
                <select className={`${INPUT} md:col-span-2`} value={form.mcp_server_id} onChange={e => setForm({ ...form, mcp_server_id: e.target.value })}>
                  <option value="">{L('Scegli server MCP…', 'Choose MCP server…')}</option>
                  {servers.map(s => <option key={s.id} value={s.id}>{s.name} ({s.transport})</option>)}
                </select>
              )}
            </div>
            {form.kind === 'webapp' ? (
              <div className="text-xs text-zinc-500">
                {L('Crea una mini-app locale in', 'Creates a local micro-app under')} <code className="font-mono">programs/&lt;slug&gt;/</code> {L('servita subito dentro OmniLocal con stato condiviso con gli agenti AI (puoi anche chiedere in chat di personalizzarla).', 'served live inside OmniLocal with shared SQLite state accessible to your AI agents (you can also ask agents in chat to customize it).')}
              </div>
            ) : (
              <>
                <label className="flex items-center gap-2 text-sm text-zinc-700">
                  <input type="checkbox" checked={form.requires_approval} onChange={e => setForm({ ...form, requires_approval: e.target.checked })} />
                  {L('Chiedi conferma prima di ogni esecuzione', 'Ask for approval before every run')}
                </label>
                <div className="text-xs text-zinc-500">{L('Allowlist di default:', 'Default allowlist:')} {(data?.default_allowlist || []).join(', ')}</div>
              </>
            )}
            <div className="flex gap-2">
              <button type="button" className={BTN_DARK} onClick={() => void create()}><Plus className="h-3.5 w-3.5" /> {L('Crea', 'Create')}</button>
              <button type="button" className={BTN_SOFT} onClick={() => setShowForm(false)}>{L('Annulla', 'Cancel')}</button>
            </div>
          </div>
        )}

        {runResult && (
          <div className={`${CARD} p-4 space-y-2`}>
            <div className="flex items-center justify-between gap-2">
              <div className="font-semibold text-zinc-900 flex items-center gap-2">
                {runResult.ok || runResult.status === 'ok' || runResult.tools !== undefined ? <CheckCircle2 className="h-4 w-4 text-emerald-600" /> : <XCircle className="h-4 w-4 text-red-600" />}
                Risultato · {runResult.program}
              </div>
              <button type="button" onClick={() => setRunResult(null)} className="text-zinc-400 hover:text-zinc-700 cursor-pointer"><XCircle className="h-4 w-4" /></button>
            </div>
            {runResult.run?.stdout && <pre className="rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] p-3 text-xs overflow-x-auto max-h-64 whitespace-pre-wrap">{runResult.run.stdout}</pre>}
            {runResult.run?.stderr && <pre className="rounded-xl bg-red-50 border border-red-200 p-3 text-xs text-red-700 overflow-x-auto max-h-48 whitespace-pre-wrap">{runResult.run.stderr}</pre>}
            {runResult.error && <div className="text-sm text-red-700">{runResult.error}</div>}
            {runResult.tools !== undefined && (
              <div className="text-sm text-zinc-700">
                {runResult.count ?? (Array.isArray(runResult.tools) ? runResult.tools.length : 0)} strumenti sincronizzati dal server MCP.
                {Array.isArray(runResult.tools) && runResult.tools.length > 0 && (
                  <div className="mt-1 flex flex-wrap gap-1.5">
                    {runResult.tools.slice(0, 20).map((t: any, i: number) => (
                      <span key={i} className="rounded-full bg-[#F3F1EA] px-2 py-0.5 text-[11px] font-mono text-zinc-600">{typeof t === 'string' ? t : t?.name || 'tool'}</span>
                    ))}
                  </div>
                )}
              </div>
            )}
            {runResult.run && <div className="text-xs text-zinc-500">Stato: {runResult.run.status} · codice {runResult.run.exit_code ?? '—'} · {runResult.run.duration_ms ?? 0} ms</div>}
          </div>
        )}

        {loading ? (
          <div className={`${CARD} p-8 text-sm text-zinc-500`}>Caricamento programmi…</div>
        ) : (
          <div className="grid md:grid-cols-2 gap-4">
            {programs.map((p: any) => {
              const enBuiltins: Record<string, { name: string; desc: string }> = {
                'builtin-pantry': { name: 'Pantry', desc: 'Home inventory, expiration alerts, low-stock thresholds, and shared shopping list with your agents.' },
                'builtin-expense-tracker': { name: 'Expenses — Expense Tracker', desc: 'Full local Expense Tracker app: CSV/Excel import, dashboard, transactions, budgets, net worth, and investments.' },
              };
              const locProg = lang === 'en' ? enBuiltins[p.id] : undefined;
              return (
              <div key={p.id} className={`${CARD} p-4 flex flex-col gap-3`}>
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="font-semibold text-zinc-900 flex items-center gap-2">
                      {p.kind === 'cli' ? <Terminal className="h-4 w-4 text-zinc-500" /> : p.kind === 'mcp' ? <ShieldCheck className="h-4 w-4 text-zinc-500" /> : <AppWindow className="h-4 w-4 text-zinc-500" />}
                      <span className="truncate">{locProg?.name || p.name}</span>
                      {p.builtin && <span className="rounded-full bg-emerald-50 text-emerald-700 px-2 py-0.5 text-[10px] font-medium">{L('Interna', 'Built-in')}</span>}
                    </div>
                    <div className="text-xs text-zinc-500 mt-1 line-clamp-2">{locProg?.desc || p.description || L('Nessuna descrizione', 'No description')}</div>
                  </div>
                  <span className="text-[10px] uppercase tracking-wide text-zinc-400 shrink-0">{p.kind === 'webapp' ? L('app web', 'web app') : p.kind}</span>
                </div>
                {p.available === false && (
                  <div className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
                    {p.unavailable_reason || L('App non disponibile in questo profilo.', 'App unavailable in this profile.')}
                  </div>
                )}
                {p.kind === 'cli' && (
                  <div className="rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] px-3 py-2 text-xs font-mono text-zinc-600 truncate" title={`${p.command} ${(p.args || []).join(' ')}`}>
                    {p.command} {(p.args || []).join(' ')}
                  </div>
                )}
                <div className="flex flex-wrap items-center gap-2 text-[11px] text-zinc-500">
                  {p.kind === 'cli' && <span>allowlist: {(p.allowlist || []).join(', ') || '—'}</span>}
                  {p.kind === 'cli' && <span>· timeout {p.timeout_sec}s</span>}
                  {p.kind !== 'internal' && <span>· {p.requires_approval ? L('con approvazione', 'approval required') : L('senza approvazione', 'no approval needed')}</span>}
                  {p.kind === 'mcp' && <span>· server: {servers.find(s => s.id === p.mcp_server_id)?.name || p.mcp_server_id || '—'}</span>}
                </div>
                <div className="flex items-center gap-2 mt-auto">
                  <button type="button" className={BTN_DARK} disabled={busyId === p.id || p.available === false} onClick={() => void run(p)}>
                    {p.kind === 'internal' || p.kind === 'webapp' ? <ExternalLink className="h-3.5 w-3.5" /> : p.kind === 'mcp' ? <RefreshCw className={`h-3.5 w-3.5 ${busyId === p.id ? 'animate-spin' : ''}`} /> : <Play className="h-3.5 w-3.5" />}
                    {p.kind === 'internal' || p.kind === 'webapp' ? L('Apri', 'Open') : p.kind === 'mcp' ? L('Scopri strumenti', 'Discover tools') : L('Esegui', 'Run')}
                  </button>
                  {onEditWithJarvis && (
                    <button
                      type="button"
                      className={BTN_SOFT}
                      onClick={() => onEditWithJarvis(p)}
                      title={L('Modifica con Jarvis in chat', 'Edit with Jarvis in chat')}
                    >
                      <Pencil className="h-3.5 w-3.5" />
                      {L('Modifica', 'Edit')}
                    </button>
                  )}
                  {!p.builtin && (
                    <button type="button" className={`${BTN_SOFT} text-red-600`} onClick={() => void remove(p)} title={L('Elimina', 'Delete')}><Trash2 className="h-3.5 w-3.5" /></button>
                  )}
                  <span className="ml-auto text-[11px] text-zinc-400">{(p.last_run_at || '').slice(0, 16).replace('T', ' ')}</span>
                </div>
              </div>
            ); })}
          </div>
        )}

        {training && (
          <div className={`${CARD} p-4 md:p-5 space-y-4`}>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <h3 className="font-semibold text-zinc-900 flex items-center gap-2"><Brain className="h-4 w-4 text-zinc-500" /> {L('Training personale', 'Personal LoRA Training')}</h3>
                <div className="text-xs text-zinc-500 mt-1">{L("Raccolta mensile dei tuoi dati per un piccolo adapter LoRA. La conoscenza resta nelle memorie: l'adapter imita stile e preferenze.", 'Monthly collection of your local interactions for a lightweight personal LoRA adapter. Facts stay in Memory v2; the adapter mirrors your style and preferences.')}</div>
              </div>
              <span className={`rounded-full px-2.5 py-0.5 text-[11px] font-medium ${training.active_adapter ? 'bg-emerald-50 text-emerald-700' : 'bg-[#F3F1EA] text-zinc-600'}`}>
                {training.active_adapter ? `${L('Adapter attivo', 'Active adapter')}${training.active_scale && training.active_scale !== 1 ? ` ×${training.active_scale}` : ''}` : L('Modello base', 'Base model')}
              </span>
            </div>

            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              <div className="rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] p-3">
                <div className="text-[11px] text-zinc-500">{L('Esempi totali', 'Total samples')}</div>
                <div className="text-lg font-semibold text-zinc-900">{(training.stats?.messages ?? 0) + (training.stats?.memories ?? 0) + (training.stats?.curated ?? 0)}</div>
                <div className="text-[10px] text-zinc-400">{L('curati', 'curated')} {training.stats?.curated ?? 0} · {L('messaggi', 'messages')} {training.stats?.messages ?? 0} · {L('memorie', 'memories')} {training.stats?.memories ?? 0}</div>
              </div>
              <div className="rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] p-3">
                <div className="text-[11px] text-zinc-500">{L("Nuovi dall'ultimo export", 'New since last export')}</div>
                <div className="text-lg font-semibold text-zinc-900">{training.new_data?.total ?? 0}</div>
                <div className="text-[10px] text-zinc-400">{training.due ? L('pronto per un nuovo dataset', 'ready for new dataset') : L('in raccolta', 'collecting')}</div>
              </div>
              <div className="rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] p-3">
                <div className="text-[11px] text-zinc-500">{L('Ultimo dataset', 'Latest dataset')}</div>
                <div className="text-sm font-semibold text-zinc-900 truncate" title={training.latest_dataset?.dataset_path || ''}>
                  {training.latest_dataset?.created_at ? training.latest_dataset.created_at.slice(0, 16).replace('T', ' ') : '—'}
                </div>
                <div className="text-[10px] text-zinc-400">{training.latest_dataset?.examples_count ?? 0} {L('esempi', 'samples')}</div>
              </div>
              <div className="rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] p-3">
                <div className="text-[11px] text-zinc-500">{L('Cadenza', 'Cadence')}</div>
                <div className="text-lg font-semibold text-zinc-900">{training.settings?.cadence_days ?? 30} {L('giorni', 'days')}</div>
                <div className="text-[10px] text-zinc-400">{L('soglia', 'threshold')} {training.settings?.min_new_items ?? 20} {L('nuovi', 'new')} · auto-train {training.settings?.auto_train ? 'on' : 'off'}</div>
              </div>
            </div>

            {(training.due_reason || training.latest_dataset?.message) && (
              <div className="text-xs text-zinc-600 space-y-1">
                {training.due_reason && <div>{L('Stato raccolta:', 'Collection status:')} {training.due_reason}</div>}
                {training.latest_dataset?.message && <div>{L('Ultimo export:', 'Last export:')} {training.latest_dataset.message}</div>}
                {training.latest_dataset?.dataset_path && <div className="font-mono text-[11px] text-zinc-400 truncate">{training.latest_dataset.dataset_path}</div>}
              </div>
            )}

            {training.dependencies_missing?.length > 0 && (
              <div className="rounded-xl border border-amber-200 dark:border-amber-700/60 bg-amber-50 dark:bg-amber-950/40 p-3 text-xs text-amber-800 dark:text-amber-200">
                {L('Per addestrare in locale mancano:', 'Optional local training packages not installed:')} <span className="font-mono">{training.dependencies_missing.join(', ')}</span>.{' '}
                {L('Installa con', 'Install with')} <span className="font-mono">pip install -r tools/personal_training/requirements-train.txt</span>. {L('Puoi comunque generare ed esportare il dataset.', 'You can still build and export datasets.')}
              </div>
            )}

            <div className="flex flex-wrap items-center gap-2">
              <button type="button" className={BTN_SOFT} disabled={!!trainingBusy} onClick={() => void trainingAction('dataset/build', {})}>
                <Sparkles className="h-3.5 w-3.5" /> {trainingBusy === 'dataset/build' ? L('Genero…', 'Building…') : L('Genera dataset ora', 'Build dataset now')}
              </button>
              <button type="button" className={BTN_DARK} disabled={!!trainingBusy || !training.can_train} title={!training.can_train ? L('Installa le dipendenze di training', 'Install optional training dependencies') : ''} onClick={() => void trainingAction('train', {})}>
                <Brain className="h-3.5 w-3.5" /> {trainingBusy === 'train' ? L('Avvio…', 'Starting…') : L('Addestra adapter', 'Train LoRA adapter')}
              </button>
              {training.latest_adapter_available && !training.active_adapter && (
                <button type="button" className={BTN_SOFT} disabled={!!trainingBusy} onClick={() => { if (window.confirm('Attivare l\'ultimo adapter trovato? Verrà caricato al prossimo avvio del modello.')) void trainingAction('activate', { adapter_path: training.latest_adapter_available, scale: 1 }); }}>
                  Attiva ultimo adapter
                </button>
              )}
              {training.active_adapter && (
                <button type="button" className={`${BTN_SOFT} text-red-600`} disabled={!!trainingBusy} onClick={() => void trainingAction('deactivate')}>
                  Disattiva adapter
                </button>
              )}
              <button type="button" className={BTN_SOFT} onClick={() => { void loadTraining(); }} title="Aggiorna stato"><RefreshCw className="h-3.5 w-3.5" /></button>
            </div>
            {trainingMsg && <div className="text-xs rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] px-3 py-2 text-zinc-700 break-words">{trainingMsg}</div>}
            {training.active_adapter && (
              <div className="text-[11px] text-zinc-500 truncate">Adapter attivo: <span className="font-mono">{training.active_adapter}</span> — ricarica il modello per applicarlo.</div>
            )}
            {Array.isArray(training.runs) && training.runs.length > 0 && (
              <div>
                <div className="text-xs font-medium text-zinc-700 mb-1">Ultime attività</div>
                <div className="divide-y divide-[#ECE9E2]">
                  {training.runs.slice(0, 4).map((r: any) => (
                    <div key={r.id} className="py-1.5 flex flex-wrap items-center gap-2 text-[11px]">
                      <span className="font-medium text-zinc-800">{r.kind === 'dataset' ? 'Dataset' : 'Training'}</span>
                      <span className={`rounded-full px-2 py-0.5 text-[10px] ${r.status === 'ok' ? 'bg-emerald-50 text-emerald-700' : r.status === 'empty' ? 'bg-zinc-100 text-zinc-600' : r.status === 'running' ? 'bg-amber-50 text-amber-700' : 'bg-red-50 text-red-700'}`}>{r.status}</span>
                      <span className="text-zinc-500">{r.examples_count ?? 0} esempi{r.message ? ` · ${r.message}` : ''}</span>
                      <span className="ml-auto text-zinc-400">{(r.created_at || '').slice(0, 16).replace('T', ' ')}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        <div className={`${CARD} p-4`}>
          <h3 className="font-semibold text-zinc-900 mb-3">Esecuzioni recenti</h3>
          {runs.length === 0 ? (
            <div className="text-sm text-zinc-500">Nessuna esecuzione registrata.</div>
          ) : (
            <div className="divide-y divide-[#ECE9E2]">
              {runs.map((r: any) => (
                <div key={r.id} className="py-2 flex flex-wrap items-center gap-2 text-xs">
                  <span className="font-medium text-zinc-800">{r.program_name || r.program_id}</span>
                  <span className={`rounded-full px-2 py-0.5 text-[10px] ${r.status === 'ok' ? 'bg-emerald-50 text-emerald-700' : r.status === 'denied' ? 'bg-zinc-100 text-zinc-600' : 'bg-red-50 text-red-700'}`}>{r.status}</span>
                  <span className="text-zinc-500">{r.duration_ms ?? 0} ms</span>
                  <span className="ml-auto text-zinc-400">{(r.started_at || '').slice(0, 16).replace('T', ' ')}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {webApp && (() => {
        const rawUrl = String(webApp.target_url || '');
        const resolvedBase = /^https?:\/\//i.test(rawUrl) ? rawUrl : getApi(rawUrl);
        const tok = getApiToken();
        const resolvedUrl = tok
          ? (() => {
              const [base, hash = ''] = resolvedBase.split('#');
              const hp = new URLSearchParams(hash);
              hp.set('token', tok);
              return `${base}#${hp.toString()}`;
            })()
          : resolvedBase;
        return (
        <div className="fixed inset-0 z-50 flex flex-col bg-[#090D16]">
          <button
            type="button"
            className="fixed top-3 left-3 z-[60] inline-flex items-center gap-1.5 rounded-full px-3 h-9 text-xs font-semibold bg-zinc-950/75 text-white/90 border border-white/15 backdrop-blur-md shadow-lg hover:bg-zinc-900 hover:text-white transition-all cursor-pointer"
            onClick={() => setWebApp(null)}
            title={L('Torna indietro', 'Go back')}
            aria-label={L('Torna indietro', 'Go back')}
          >
            <ArrowLeft className="h-4 w-4" />
            <span className="hidden sm:inline">{L('Indietro', 'Back')}</span>
          </button>
          {/* sandbox senza isolamento d'origine: serve a window.OmniApp e allo stato via API.
              Non è un confine di sicurezza: vedi docs/APP_FACTORY_SECURITY.md. */}
          <iframe
            ref={webAppIframeRef}
            title={webApp.name}
            src={resolvedUrl}
            sandbox="allow-scripts allow-same-origin allow-forms allow-popups allow-downloads"
            className="flex-1 w-full h-full border-0 bg-[#090D16]"
          />
        </div>
        );
      })()}

      {pendingWebApp && (
        <AppFactoryConsentDialog
          appName={pendingWebApp.name || pendingWebApp.id || L('App generata', 'Generated app')}
          onCancel={() => setPendingWebApp(null)}
          onConfirm={remember => {
            if (remember) setAllowAppFactory(true);
            setWebApp(pendingWebApp);
            setPendingWebApp(null);
          }}
        />
      )}
    </div>
  );
}
