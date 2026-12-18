import { useCallback, useEffect, useState } from 'react';
import {
  BookOpen,
  Check,
  Download,
  FileCode2,
  FolderOpen,
  Loader2,
  Plus,
  Puzzle,
  RefreshCw,
  Shield,
  Sparkles,
  Trash2,
  Webhook,
} from 'lucide-react';
import { HelpPopover } from './HelpPopover';
import { useI18n } from '../lib/i18n';

interface Props {
  getApi: (path: string) => string;
}

type ExtTab = 'plugins' | 'skills' | 'rules' | 'hooks';

export function ExtensionsPanel({ getApi }: Props) {
  const { L } = useI18n();
  const [tab, setTab] = useState<ExtTab>('plugins');
  const [loading, setLoading] = useState(true);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [notice, setNotice] = useState<{ kind: 'ok' | 'err'; text: string } | null>(null);
  const [data, setData] = useState<{
    plugins: any[];
    starters: any[];
    skills: any[];
    rules: any[];
    hooks: any[];
    recent_hook_events: any[];
    root_dir?: string;
  }>({ plugins: [], starters: [], skills: [], rules: [], hooks: [], recent_hook_events: [] });

  // Form Nuova Skill
  const [showNewSkill, setShowNewSkill] = useState(false);
  const [showImportSkill, setShowImportSkill] = useState(false);
  const [importSkillSource, setImportSkillSource] = useState('');
  const [skillName, setSkillName] = useState('');
  const [skillDesc, setSkillDesc] = useState('');
  const [skillBody, setSkillBody] = useState('');

  // Form Nuova Regola
  const [showNewRule, setShowNewRule] = useState(false);
  const [ruleFile, setRuleFile] = useState('');
  const [ruleTrigger, setRuleTrigger] = useState<'always_on' | 'model_decision'>('always_on');
  const [ruleDesc, setRuleDesc] = useState('');
  const [ruleBody, setRuleBody] = useState('');

  // Form Nuovo Hook
  const [showNewHook, setShowNewHook] = useState(false);
  const [hookId, setHookId] = useState('');
  const [hookEvent, setHookEvent] = useState<'pre_tool' | 'post_tool' | 'on_message'>('pre_tool');
  const [hookToolPat, setHookToolPat] = useState('run_command');
  const [hookArgPat, setHookArgPat] = useState('');
  const [hookAction, setHookAction] = useState<'block' | 'warn' | 'log'>('warn');
  const [hookMsg, setHookMsg] = useState('');

  const loadOverview = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetch(getApi('/api/extensions/overview'));
      if (res.ok) {
        const json = await res.json();
        setData({
          plugins: json.plugins || [],
          starters: json.starters || [],
          skills: json.skills || [],
          rules: json.rules || [],
          hooks: json.hooks || [],
          recent_hook_events: json.recent_hook_events || [],
          root_dir: json.root_dir,
        });
      }
    } catch {
      setNotice({ kind: 'err', text: 'Impossibile caricare Plugin e Skills dal server.' });
    } finally {
      setLoading(false);
    }
  }, [getApi]);

  useEffect(() => {
    void loadOverview();
  }, [loadOverview]);

  const flash = (kind: 'ok' | 'err', text: string) => {
    setNotice({ kind, text });
    window.setTimeout(() => setNotice(null), 5000);
  };

  const handleInstallStarter = async (dir: string) => {
    setBusyId(`install:${dir}`);
    try {
      const res = await fetch(getApi('/api/extensions/plugins/install-starter'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ dir }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      flash('ok', `Plugin "${dir}" installato e attivato.`);
      await loadOverview();
    } catch (e: any) {
      flash('err', `Errore installazione: ${e?.message || e}`);
    } finally {
      setBusyId(null);
    }
  };

  const handleTogglePlugin = async (dir: string, enabled: boolean) => {
    setBusyId(`toggle:${dir}`);
    try {
      const res = await fetch(getApi(`/api/extensions/plugins/${encodeURIComponent(dir)}/toggle`), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ enabled }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      await loadOverview();
    } catch (e: any) {
      flash('err', `Errore aggiornamento plugin: ${e?.message || e}`);
    } finally {
      setBusyId(null);
    }
  };

  const handleDeletePlugin = async (dir: string) => {
    setBusyId(`del:${dir}`);
    try {
      const res = await fetch(getApi(`/api/extensions/plugins/${encodeURIComponent(dir)}`), { method: 'DELETE' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      flash('ok', `Plugin "${dir}" rimosso.`);
      await loadOverview();
    } catch (e: any) {
      flash('err', `Errore rimozione: ${e?.message || e}`);
    } finally {
      setBusyId(null);
    }
  };

  const handleSaveSkill = async () => {
    if (!skillName.trim() || !skillBody.trim()) return;
    setBusyId('save-skill');
    try {
      const res = await fetch(getApi('/api/extensions/skills'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: skillName.trim(),
          description: skillDesc.trim() || `Skill ${skillName.trim()}`,
          body: skillBody.trim(),
        }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setSkillName('');
      setSkillDesc('');
      setSkillBody('');
      setShowNewSkill(false);
      flash('ok', 'Skill SKILL.md salvata.');
      await loadOverview();
    } catch (e: any) {
      flash('err', `Errore salvataggio skill: ${e?.message || e}`);
    } finally {
      setBusyId(null);
    }
  };

  const handleImportSkills = async () => {
    if (!importSkillSource.trim()) return;
    setBusyId('import-skill');
    try {
      const res = await fetch(getApi('/api/extensions/skills/import'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ source: importSkillSource.trim() }),
      });
      const json = await res.json().catch(() => null);
      if (!res.ok) throw new Error(json?.detail || `HTTP ${res.status}`);
      const names = (json?.imported || []).map((s: any) => s.name).join(', ');
      setImportSkillSource('');
      setShowImportSkill(false);
      flash('ok', `Importate ${json?.count ?? 1} skill: ${names || 'ok'}.`);
      await loadOverview();
    } catch (e: any) {
      flash('err', `Importazione fallita: ${e?.message || e}`);
    } finally {
      setBusyId(null);
    }
  };

  const handleDeleteSkill = async (name: string) => {
    setBusyId(`delskill:${name}`);
    try {
      const res = await fetch(getApi(`/api/extensions/skills/${encodeURIComponent(name)}`), { method: 'DELETE' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      flash('ok', `Skill "${name}" eliminata.`);
      await loadOverview();
    } catch (e: any) {
      flash('err', `Errore eliminazione: ${e?.message || e}`);
    } finally {
      setBusyId(null);
    }
  };

  const handleSaveRule = async () => {
    if (!ruleFile.trim() || !ruleBody.trim()) return;
    setBusyId('save-rule');
    try {
      const res = await fetch(getApi('/api/extensions/rules'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          filename: ruleFile.trim(),
          trigger: ruleTrigger,
          description: ruleDesc.trim(),
          body: ruleBody.trim(),
        }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setRuleFile('');
      setRuleDesc('');
      setRuleBody('');
      setShowNewRule(false);
      flash('ok', 'Regola salvata.');
      await loadOverview();
    } catch (e: any) {
      flash('err', `Errore salvataggio regola: ${e?.message || e}`);
    } finally {
      setBusyId(null);
    }
  };

  const handleDeleteRule = async (filename: string) => {
    setBusyId(`delrule:${filename}`);
    try {
      const res = await fetch(getApi(`/api/extensions/rules/${encodeURIComponent(filename)}`), { method: 'DELETE' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      flash('ok', `Regola "${filename}" eliminata.`);
      await loadOverview();
    } catch (e: any) {
      flash('err', `Errore eliminazione: ${e?.message || e}`);
    } finally {
      setBusyId(null);
    }
  };

  const handleSaveHook = async () => {
    if (!hookMsg.trim() && !hookId.trim()) return;
    setBusyId('save-hook');
    try {
      const res = await fetch(getApi('/api/extensions/hooks'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          id: hookId.trim(),
          event: hookEvent,
          tool_pattern: hookToolPat.trim() || '.*',
          arg_pattern: hookArgPat.trim(),
          action: hookAction,
          message: hookMsg.trim(),
          enabled: true,
        }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setHookId('');
      setHookArgPat('');
      setHookMsg('');
      setShowNewHook(false);
      flash('ok', 'Hook registrato.');
      await loadOverview();
    } catch (e: any) {
      flash('err', `Errore salvataggio hook: ${e?.message || e}`);
    } finally {
      setBusyId(null);
    }
  };

  const handleDeleteHook = async (id: string) => {
    setBusyId(`delhook:${id}`);
    try {
      const res = await fetch(getApi(`/api/extensions/hooks/${encodeURIComponent(id)}`), { method: 'DELETE' });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      flash('ok', `Hook "${id}" eliminato.`);
      await loadOverview();
    } catch (e: any) {
      flash('err', `Errore eliminazione: ${e?.message || e}`);
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div id="sec-extensions" className="space-y-4 scroll-mt-6">
      {/* Header + Sub-tabs */}
      <div className="rounded-3xl border border-[#ECE9E2] bg-white p-5 space-y-4 shadow-[0_1px_2px_rgba(16,16,16,0.04)]">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h4 className="text-sm font-semibold text-zinc-900 flex items-center gap-2 flex-wrap">
              <Puzzle className="h-4 w-4 text-[var(--ol-accent)]" />
              {L('Ecosistema Plugin, Skills (SKILL.md), Regole e Hooks', 'Plugins, Skills (SKILL.md), Rules & Hooks Ecosystem')}
              <HelpPopover
                title={L('Plugin, Skills, Regole e Hooks', 'Plugins, Skills, Rules & Hooks')}
                summary={L('Estendi OmniLocal con pacchetti modulari attivabili in 1 click, senza appesantire il contesto dei modelli locali.', 'Extend OmniLocal with 1-click modular bundles without bloating local model context windows.')}
                steps={L('it', 'en') === 'en' ? [
                  'Plugins: toggleable bundles grouping skills, rules, hooks, and optional MCP servers.',
                  'Skills (SKILL.md): only name + short description (~40 tokens) enter the prompt; full instructions load on demand via read_skill.',
                  'Rules (AGENTS.md): hierarchical workspace and safety guidelines applied automatically.',
                  'Hooks: pre/post-tool guardrails (e.g., blocking destructive shell commands).',
                ] : [
                  'Plugin: un pacchetto unico che raggruppa skill, regole, hooks e server MCP. Attivalo o disattivalo quando vuoi.',
                  'Skills (SKILL.md): nel prompt entra solo nome + descrizione (~40 token); il modello legge la guida completa solo quando serve.',
                  'Regole (AGENTS.md): linee guida di stile e sicurezza applicate automaticamente al workspace.',
                  'Hooks: controlli automatici prima o dopo l’esecuzione di un tool (es. blocca comandi shell distruttivi).',
                ]}
              />
            </h4>
            <p className="text-xs text-zinc-500 mt-0.5">
              {L('Caricamento progressivo delle skill (zero spreco di contesto), regole gerarchiche AGENTS.md e guardrails pre/post tool.', 'Progressive skill loading (zero context bloat), hierarchical AGENTS.md rules, and pre/post-tool guardrails.')}
            </p>
          </div>
          <button
            type="button"
            onClick={() => void loadOverview()}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-[#F3F1EA] hover:bg-[#ECE9E2] text-xs font-medium text-zinc-700 cursor-pointer"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
            {L('Aggiorna', 'Refresh')}
          </button>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {(
            [
              { id: 'plugins', label: `${L('Plugin', 'Plugins')} (${data.plugins.length})`, Icon: Puzzle },
              { id: 'skills', label: `Skills (${data.skills.length})`, Icon: Sparkles },
              { id: 'rules', label: `${L('Regole', 'Rules')} (${data.rules.length})`, Icon: BookOpen },
              { id: 'hooks', label: `Hooks (${data.hooks.length})`, Icon: Webhook },
            ] as const
          ).map(({ id, label, Icon }) => (
            <button
              key={id}
              type="button"
              onClick={() => setTab(id)}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium transition-colors cursor-pointer border ${
                tab === id
                  ? 'ol-nav-active border-[var(--ol-accent)]'
                  : 'bg-[#FBFAF7] border-[#ECE9E2] text-zinc-700 hover:bg-[#F3F1EA]'
              }`}
            >
              <Icon className="h-3.5 w-3.5" />
              {label}
            </button>
          ))}
        </div>

        {notice && (
          <div
            className={`rounded-2xl px-3.5 py-2.5 text-xs border ${
              notice.kind === 'ok'
                ? 'bg-emerald-50 border-emerald-500/30 text-emerald-800'
                : 'bg-red-50 border-red-500/30 text-red-800'
            }`}
          >
            {notice.text}
          </div>
        )}

        {/* TAB 1: PLUGIN */}
        {tab === 'plugins' && (
          <div className="space-y-4">
            {data.plugins.length > 0 && (
              <div className="space-y-2">
                <div className="text-[11px] font-semibold uppercase tracking-wide text-zinc-500">
                  {L('Plugin installati', 'Installed Plugins')}
                </div>
                <div className="grid grid-cols-1 gap-2.5">
                  {data.plugins.map(p => {
                    const enP: Record<string, { name: string; cat: string; desc: string }> = {
                      'safe-shell-guard': { name: 'Safe Shell Guard', cat: 'Security', desc: 'Blocks destructive shell commands via pre-tool hook and adds a safety checklist.' },
                      'personal-productivity': { name: 'Productivity & Briefing', cat: 'Productivity', desc: 'Adds morning briefing, meeting notes, and structured action-plan skills.' },
                      'dev-code-reviewer': { name: 'Dev Code Reviewer', cat: 'Development', desc: 'Code review skill, workspace clean-code rules, and file edit audit hooks.' },
                      'smart-home-kit': { name: 'Smart Home & Routine Kit', cat: 'Smart Home', desc: 'Home automation planner skill with Home Assistant MCP preset.' },
                    };
                    const locP = L('it', 'en') === 'en' ? enP[p.dir] : undefined;
                    return (
                    <div
                      key={p.dir}
                      className="rounded-2xl border border-[#ECE9E2] bg-[#FBFAF7] p-3.5 flex flex-wrap items-center justify-between gap-3"
                    >
                      <div className="min-w-0 flex-1">
                        <div className="flex items-center gap-2 flex-wrap">
                          <span className="text-sm font-semibold text-zinc-900">{locP?.name || p.name}</span>
                          <span className="text-[10px] font-mono px-2 py-0.5 rounded-full bg-white border border-[#ECE9E2] text-zinc-600">
                            v{p.version}
                          </span>
                          <span className="text-[10px] px-2 py-0.5 rounded-full bg-white border border-[#ECE9E2] text-zinc-600">
                            {locP?.cat || p.category}
                          </span>
                        </div>
                        <p className="text-xs text-zinc-600 mt-1">{locP?.desc || p.description || p.dir}</p>
                        <div className="flex flex-wrap gap-1.5 mt-2 text-[10px] text-zinc-600">
                          {p.skills?.length > 0 && <span className="px-2 py-0.5 rounded-full bg-white border border-[#ECE9E2]">{p.skills.length} {L('skill', 'skills')}</span>}
                          {p.rules?.length > 0 && <span className="px-2 py-0.5 rounded-full bg-white border border-[#ECE9E2]">{p.rules.length} {L('regole', 'rules')}</span>}
                          {p.hooks_count > 0 && <span className="px-2 py-0.5 rounded-full bg-white border border-[#ECE9E2]">{p.hooks_count} hooks</span>}
                          {p.mcp_servers?.length > 0 && <span className="px-2 py-0.5 rounded-full bg-white border border-[#ECE9E2]">{p.mcp_servers.length} MCP</span>}
                        </div>
                      </div>
                      <div className="flex items-center gap-2 shrink-0">
                        <button
                          type="button"
                          disabled={busyId === `toggle:${p.dir}`}
                          onClick={() => void handleTogglePlugin(p.dir, !p.enabled)}
                          className={`px-3 py-1.5 rounded-full text-xs font-semibold transition-colors cursor-pointer ${
                            p.enabled
                              ? 'ol-btn-primary'
                              : 'bg-white border border-[#ECE9E2] text-zinc-600 hover:bg-[#F3F1EA]'
                          }`}
                        >
                          {p.enabled ? L('Attivo', 'Enabled') : L('Disattivato', 'Disabled')}
                        </button>
                        <button
                          type="button"
                          disabled={busyId === `del:${p.dir}`}
                          onClick={() => void handleDeletePlugin(p.dir)}
                          className="p-2 rounded-full text-zinc-500 hover:text-red-600 hover:bg-red-50 cursor-pointer"
                          title={L('Rimuovi plugin', 'Remove plugin')}
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>
                    </div>
                  ); })}
                </div>
              </div>
            )}

            <div className="space-y-2">
              <div className="text-[11px] font-semibold uppercase tracking-wide text-zinc-500">
                {L('Catalogo Plugin Starter (installazione locale 1-click)', 'Starter Plugin Catalog (1-click local install)')}
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                {data.starters.map(s => {
                  const enMeta: Record<string, { name: string; cat: string; desc: string }> = {
                    'safe-shell-guard': { name: 'Safe Shell Guard', cat: 'Security', desc: 'Automatically blocks destructive shell commands (rm -rf /, format, system wipes) via pre-tool hook and adds a safety checklist.' },
                    'personal-productivity': { name: 'Productivity & Briefing', cat: 'Productivity', desc: 'Adds morning briefing, meeting notes, and structured action-plan skills.' },
                    'dev-code-reviewer': { name: 'Dev Code Reviewer', cat: 'Development', desc: 'Rigorous code review skill, workspace clean-code rules, and file edit audit hooks.' },
                    'smart-home-kit': { name: 'Smart Home & Routine Kit', cat: 'Smart Home', desc: 'Home automation planning skill with ready-to-connect Home Assistant MCP preset.' },
                  };
                  const loc = L('it', 'en') === 'en' ? enMeta[s.dir] : undefined;
                  return (
                  <div
                    key={s.dir}
                    className="rounded-2xl border border-[#ECE9E2] bg-white p-3.5 flex flex-col justify-between gap-2.5"
                  >
                    <div>
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-semibold text-zinc-900">{loc?.name || s.name}</span>
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-[#F3F1EA] text-zinc-600">
                          {loc?.cat || s.category}
                        </span>
                      </div>
                      <p className="text-[11px] text-zinc-600 mt-1 leading-relaxed">{loc?.desc || s.description}</p>
                    </div>
                    <div className="flex items-center justify-between gap-2 pt-1 border-t border-[#F3F1EA]">
                      <span className="text-[10px] text-zinc-500">
                        {s.skills_count} {L('skill', 'skills')} · {s.rules_count} {L('regole', 'rules')} · {s.hooks_count} hooks{s.has_mcp ? ' · MCP' : ''}
                      </span>
                      <button
                        type="button"
                        disabled={busyId === `install:${s.dir}`}
                        onClick={() => void handleInstallStarter(s.dir)}
                        className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-full text-[11px] font-semibold cursor-pointer ${
                          s.installed
                            ? 'bg-emerald-50 text-emerald-700 border border-emerald-500/30'
                            : 'ol-btn-primary'
                        }`}
                      >
                        {busyId === `install:${s.dir}` ? (
                          <Loader2 className="h-3 w-3 animate-spin" />
                        ) : s.installed ? (
                          <Check className="h-3 w-3" />
                        ) : (
                          <Download className="h-3 w-3" />
                        )}
                        {s.installed ? L('Reinstalla', 'Reinstall') : L('Installa', 'Install')}
                      </button>
                    </div>
                  </div>
                ); })}
              </div>
            </div>

            {data.root_dir && (
              <div className="text-[11px] text-zinc-500 flex items-center gap-1.5 pt-1">
                <FolderOpen className="h-3.5 w-3.5 shrink-0" />
                <span className="font-mono truncate">{data.root_dir}</span>
              </div>
            )}
          </div>
        )}

        {/* TAB 2: SKILLS */}
        {tab === 'skills' && (
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs text-zinc-600">
                {L('Nel prompt entra solo nome + descrizione; il modello usa', 'Only name + short description enter the prompt; the model calls')} <code className="font-mono">read_skill</code> {L('on-demand.', 'on demand.')}
              </p>
              <div className="flex items-center gap-1.5 shrink-0">
                <button
                  type="button"
                  onClick={() => { setShowImportSkill(v => !v); setShowNewSkill(false); }}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full bg-white border border-[#ECE9E2] hover:bg-[#F3F1EA] text-zinc-800 text-xs font-semibold cursor-pointer"
                >
                  <Download className="h-3.5 w-3.5" />
                  {L('Importa (Cartella / GitHub)', 'Import (Folder / GitHub)')}
                </button>
                <button
                  type="button"
                  onClick={() => { setShowNewSkill(v => !v); setShowImportSkill(false); }}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full ol-btn-primary text-xs font-semibold cursor-pointer"
                >
                  <Plus className="h-3.5 w-3.5" />
                  {L('Nuova Skill', 'New Skill')}
                </button>
              </div>
            </div>

            {showImportSkill && (
              <div className="rounded-2xl border border-[#ECE9E2] bg-[#FBFAF7] p-3.5 space-y-2.5">
                <div className="text-xs font-semibold text-zinc-900">
                  Importa una o più skill standard (<code className="font-mono">SKILL.md</code>)
                </div>
                <p className="text-[11px] text-zinc-600 leading-relaxed">
                  Incolla il percorso di una cartella locale (es. <code className="font-mono">C:\...\mio-repo</code> o <code className="font-mono">...\skills\nome-skill</code>) oppure l&apos;URL di un repository o file GitHub (es. <code className="font-mono">https://github.com/morluto/rea</code>). Se la skill richiede anche tool esterni (come REA), collega il relativo server MCP in <strong>Connessioni → Server MCP</strong>.
                </p>
                <div className="flex flex-col sm:flex-row gap-2">
                  <input
                    value={importSkillSource}
                    onChange={e => setImportSkillSource(e.target.value)}
                    placeholder="Percorso locale o URL GitHub (es. https://github.com/owner/repo)"
                    className="flex-1 rounded-xl border border-[#ECE9E2] bg-white px-3 py-2 text-xs font-mono text-zinc-900 outline-none"
                  />
                  <div className="flex gap-1.5 shrink-0">
                    <button
                      type="button"
                      onClick={() => setShowImportSkill(false)}
                      className="px-3 py-1.5 rounded-xl bg-white border border-[#ECE9E2] text-xs text-zinc-700 cursor-pointer"
                    >
                      Annulla
                    </button>
                    <button
                      type="button"
                      disabled={busyId === 'import-skill' || !importSkillSource.trim()}
                      onClick={() => void handleImportSkills()}
                      className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl ol-btn-primary text-xs font-semibold cursor-pointer disabled:opacity-50"
                    >
                      {busyId === 'import-skill' ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Download className="h-3.5 w-3.5" />}
                      Importa Skill
                    </button>
                  </div>
                </div>
              </div>
            )}

            {showNewSkill && (
              <div className="rounded-2xl border border-[#ECE9E2] bg-[#FBFAF7] p-3.5 space-y-2.5">
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  <input
                    value={skillName}
                    onChange={e => setSkillName(e.target.value)}
                    placeholder="Nome slug (es. analisi-referti)"
                    className="rounded-xl border border-[#ECE9E2] bg-white px-3 py-2 text-xs text-zinc-900 outline-none"
                  />
                  <input
                    value={skillDesc}
                    onChange={e => setSkillDesc(e.target.value)}
                    placeholder="Descrizione breve (quando attivarla)"
                    className="rounded-xl border border-[#ECE9E2] bg-white px-3 py-2 text-xs text-zinc-900 outline-none"
                  />
                </div>
                <textarea
                  value={skillBody}
                  onChange={e => setSkillBody(e.target.value)}
                  rows={5}
                  placeholder="# Procedura Markdown (SKILL.md)&#10;1. Primo passo...&#10;2. Secondo passo..."
                  className="w-full rounded-xl border border-[#ECE9E2] bg-white px-3 py-2 text-xs font-mono text-zinc-900 outline-none"
                />
                <div className="flex justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => setShowNewSkill(false)}
                    className="px-3 py-1.5 rounded-xl bg-white border border-[#ECE9E2] text-xs text-zinc-700 cursor-pointer"
                  >
                    Annulla
                  </button>
                  <button
                    type="button"
                    disabled={busyId === 'save-skill'}
                    onClick={() => void handleSaveSkill()}
                    className="px-3.5 py-1.5 rounded-xl ol-btn-primary text-xs font-semibold cursor-pointer"
                  >
                    Salva SKILL.md
                  </button>
                </div>
              </div>
            )}

            {data.skills.length === 0 ? (
              <div className="rounded-2xl border border-dashed border-[#ECE9E2] p-6 text-center text-xs text-zinc-500">
                Nessuna skill installata. Installa un Plugin Starter o crea la tua prima <code className="font-mono">SKILL.md</code>.
              </div>
            ) : (
              <div className="space-y-2">
                {data.skills.map(sk => (
                  <div key={`${sk.source}:${sk.name}`} className="rounded-2xl border border-[#ECE9E2] bg-[#FBFAF7] p-3 flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-xs font-semibold font-mono text-zinc-900">{sk.name}</span>
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-white border border-[#ECE9E2] text-zinc-600">{sk.source}</span>
                        <span className="text-[10px] text-zinc-500">{sk.size_chars} caratteri (lazy)</span>
                      </div>
                      <p className="text-xs text-zinc-600 mt-1">{sk.description}</p>
                    </div>
                    {sk.editable && (
                      <button
                        type="button"
                        onClick={() => void handleDeleteSkill(sk.name)}
                        className="p-1.5 rounded-full text-zinc-400 hover:text-red-600 cursor-pointer"
                        title="Elimina skill"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* TAB 3: REGOLE */}
        {tab === 'rules' && (
          <div className="space-y-3">
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs text-zinc-600">
                Regole caricate automaticamente da <code className="font-mono">AGENTS.md</code>, <code className="font-mono">OMNILOCAL.md</code> e plugin attivi.
              </p>
              <button
                type="button"
                onClick={() => setShowNewRule(v => !v)}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full ol-btn-primary text-xs font-semibold cursor-pointer shrink-0"
              >
                <Plus className="h-3.5 w-3.5" />
                Nuova Regola
              </button>
            </div>

            {showNewRule && (
              <div className="rounded-2xl border border-[#ECE9E2] bg-[#FBFAF7] p-3.5 space-y-2.5">
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                  <input
                    value={ruleFile}
                    onChange={e => setRuleFile(e.target.value)}
                    placeholder="Nome file (es. stile-risposte.md)"
                    className="rounded-xl border border-[#ECE9E2] bg-white px-3 py-2 text-xs text-zinc-900 outline-none"
                  />
                  <select
                    value={ruleTrigger}
                    onChange={e => setRuleTrigger(e.target.value as any)}
                    className="rounded-xl border border-[#ECE9E2] bg-white px-3 py-2 text-xs text-zinc-900 outline-none"
                  >
                    <option value="always_on">Sempre attiva (always_on)</option>
                    <option value="model_decision">Contestuale (model_decision)</option>
                  </select>
                  <input
                    value={ruleDesc}
                    onChange={e => setRuleDesc(e.target.value)}
                    placeholder="Breve descrizione"
                    className="rounded-xl border border-[#ECE9E2] bg-white px-3 py-2 text-xs text-zinc-900 outline-none"
                  />
                </div>
                <textarea
                  value={ruleBody}
                  onChange={e => setRuleBody(e.target.value)}
                  rows={4}
                  placeholder="Scrivi qui le linee guida da rispettare sempre..."
                  className="w-full rounded-xl border border-[#ECE9E2] bg-white px-3 py-2 text-xs font-mono text-zinc-900 outline-none"
                />
                <div className="flex justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => setShowNewRule(false)}
                    className="px-3 py-1.5 rounded-xl bg-white border border-[#ECE9E2] text-xs text-zinc-700 cursor-pointer"
                  >
                    Annulla
                  </button>
                  <button
                    type="button"
                    disabled={busyId === 'save-rule'}
                    onClick={() => void handleSaveRule()}
                    className="px-3.5 py-1.5 rounded-xl ol-btn-primary text-xs font-semibold cursor-pointer"
                  >
                    Salva Regola
                  </button>
                </div>
              </div>
            )}

            {data.rules.length === 0 ? (
              <div className="rounded-2xl border border-dashed border-[#ECE9E2] p-6 text-center text-xs text-zinc-500">
                Nessuna regola globale o da plugin attiva.
              </div>
            ) : (
              <div className="space-y-2">
                {data.rules.map(r => (
                  <div key={r.id} className="rounded-2xl border border-[#ECE9E2] bg-[#FBFAF7] p-3 flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <FileCode2 className="h-3.5 w-3.5 text-zinc-500" />
                        <span className="text-xs font-semibold font-mono text-zinc-900">{r.name}</span>
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-white border border-[#ECE9E2] text-zinc-600">{r.source}</span>
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 border border-emerald-500/20">{r.trigger}</span>
                      </div>
                      <p className="text-xs text-zinc-600 mt-1 line-clamp-2">{r.body || r.description}</p>
                    </div>
                    {r.editable && (
                      <button
                        type="button"
                        onClick={() => void handleDeleteRule(r.name)}
                        className="p-1.5 rounded-full text-zinc-400 hover:text-red-600 cursor-pointer"
                        title="Elimina regola"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}

        {/* TAB 4: HOOKS */}
        {tab === 'hooks' && (
          <div className="space-y-3">
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs text-zinc-600">
                Intercettano eventi <code className="font-mono">pre_tool</code>, <code className="font-mono">post_tool</code> e <code className="font-mono">on_message</code> per sicurezza e audit.
              </p>
              <button
                type="button"
                onClick={() => setShowNewHook(v => !v)}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full ol-btn-primary text-xs font-semibold cursor-pointer shrink-0"
              >
                <Plus className="h-3.5 w-3.5" />
                Nuovo Hook
              </button>
            </div>

            {showNewHook && (
              <div className="rounded-2xl border border-[#ECE9E2] bg-[#FBFAF7] p-3.5 space-y-2.5">
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                  <input
                    value={hookId}
                    onChange={e => setHookId(e.target.value)}
                    placeholder="ID hook (es. block-prod-db)"
                    className="rounded-xl border border-[#ECE9E2] bg-white px-3 py-2 text-xs text-zinc-900 outline-none"
                  />
                  <select
                    value={hookEvent}
                    onChange={e => setHookEvent(e.target.value as any)}
                    className="rounded-xl border border-[#ECE9E2] bg-white px-3 py-2 text-xs text-zinc-900 outline-none"
                  >
                    <option value="pre_tool">pre_tool (prima del tool)</option>
                    <option value="post_tool">post_tool (dopo il tool)</option>
                    <option value="on_message">on_message (ogni messaggio)</option>
                  </select>
                  <select
                    value={hookAction}
                    onChange={e => setHookAction(e.target.value as any)}
                    className="rounded-xl border border-[#ECE9E2] bg-white px-3 py-2 text-xs text-zinc-900 outline-none"
                  >
                    <option value="block">Blocca (block)</option>
                    <option value="warn">Avvisa (warn)</option>
                    <option value="log">Registra log (log)</option>
                  </select>
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  <input
                    value={hookToolPat}
                    onChange={e => setHookToolPat(e.target.value)}
                    placeholder="Regex tool (es. ^(run_command|delete_path)$)"
                    className="rounded-xl border border-[#ECE9E2] bg-white px-3 py-2 text-xs font-mono text-zinc-900 outline-none"
                  />
                  <input
                    value={hookArgPat}
                    onChange={e => setHookArgPat(e.target.value)}
                    placeholder="Regex argomenti opzionale (es. drop table)"
                    className="rounded-xl border border-[#ECE9E2] bg-white px-3 py-2 text-xs font-mono text-zinc-900 outline-none"
                  />
                </div>
                <input
                  value={hookMsg}
                  onChange={e => setHookMsg(e.target.value)}
                  placeholder="Messaggio mostrato quando l'hook scatta"
                  className="w-full rounded-xl border border-[#ECE9E2] bg-white px-3 py-2 text-xs text-zinc-900 outline-none"
                />
                <div className="flex justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => setShowNewHook(false)}
                    className="px-3 py-1.5 rounded-xl bg-white border border-[#ECE9E2] text-xs text-zinc-700 cursor-pointer"
                  >
                    Annulla
                  </button>
                  <button
                    type="button"
                    disabled={busyId === 'save-hook'}
                    onClick={() => void handleSaveHook()}
                    className="px-3.5 py-1.5 rounded-xl ol-btn-primary text-xs font-semibold cursor-pointer"
                  >
                    Salva Hook
                  </button>
                </div>
              </div>
            )}

            {data.hooks.length === 0 ? (
              <div className="rounded-2xl border border-dashed border-[#ECE9E2] p-6 text-center text-xs text-zinc-500">
                Nessun hook configurato. Prova il plugin starter <strong>Safe Shell Guard</strong> o aggiungine uno sopra.
              </div>
            ) : (
              <div className="space-y-2">
                {data.hooks.map(h => (
                  <div key={`${h.source}:${h.id}`} className="rounded-2xl border border-[#ECE9E2] bg-[#FBFAF7] p-3 flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <Shield className="h-3.5 w-3.5 text-amber-600" />
                        <span className="text-xs font-semibold font-mono text-zinc-900">{h.id}</span>
                        <span className="text-[10px] px-2 py-0.5 rounded-full bg-white border border-[#ECE9E2] text-zinc-700 font-mono">{h.event}</span>
                        <span className={`text-[10px] px-2 py-0.5 rounded-full font-semibold ${
                          h.action === 'block' ? 'bg-red-50 text-red-700 border border-red-500/20' : 'bg-amber-50 text-amber-800 border border-amber-500/20'
                        }`}>
                          {h.action}
                        </span>
                        <span className="text-[10px] text-zinc-500">{h.source}</span>
                      </div>
                      <div className="text-[11px] font-mono text-zinc-500 mt-1">
                        tool: {h.tool_pattern}{h.arg_pattern ? ` · args: ${h.arg_pattern}` : ''}
                      </div>
                      {h.message && <p className="text-xs text-zinc-600 mt-0.5">{h.message}</p>}
                    </div>
                    {h.editable && (
                      <button
                        type="button"
                        onClick={() => void handleDeleteHook(h.id)}
                        className="p-1.5 rounded-full text-zinc-400 hover:text-red-600 cursor-pointer"
                        title="Elimina hook"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}

            {data.recent_hook_events.length > 0 && (
              <div className="pt-2 space-y-1.5">
                <div className="text-[11px] font-semibold uppercase tracking-wide text-zinc-500">
                  Ultimi eventi hook ({data.recent_hook_events.length})
                </div>
                <div className="rounded-2xl border border-[#ECE9E2] bg-white divide-y divide-[#F3F1EA] max-h-40 overflow-y-auto">
                  {data.recent_hook_events.slice().reverse().map((ev, i) => (
                    <div key={`${ev.ts}-${i}`} className="px-3 py-1.5 text-[11px] flex items-center justify-between gap-2">
                      <span className="font-mono text-zinc-800 truncate">[{ev.hook_id}] {ev.tool || ev.event}: {ev.message}</span>
                      <span className="text-[10px] text-zinc-400 shrink-0">{ev.action}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
