import { useCallback, useEffect, useRef, useState } from 'react';
import { AppWindow, ArrowLeft, Boxes, ChevronRight, HeartPulse, LayoutDashboard, LineChart, Package, Pencil, Puzzle, Receipt, Settings, ShieldAlert, ShoppingBag, Sparkles, XCircle } from 'lucide-react';
import type { AppTab, McpAppMeta } from '../types';
import { useI18n } from '../lib/i18n';
import { getApiToken } from '../lib/token';
import { attachIframeBackBridge, registerBackHandler } from '../lib/backNavigation';
import { useAppFactoryConsent } from '../hooks/useAppFactoryConsent';
import { McpAppFrame } from '../components/McpAppFrame';
import { AppFactoryConsentDialog } from '../components/AppFactoryConsentDialog';

interface Props {
  getApi: (path: string) => string;
  onOpenTab: (tab: AppTab) => void;
  autoOpenExpense?: boolean;
  onAutoOpenConsumed?: () => void;
  autoOpenWebApp?: any;
  onAutoOpenWebAppConsumed?: () => void;
  onEditWithJarvis?: (program: any) => void;
}

/**
 * Vista "App" (OL-15): raccoglie Dashboard, Spese (app web integrata),
 * Dispensa, Programmi e gli accessi rapidi a Modelli e Impostazioni.
 */
export function AppsView({ getApi, onOpenTab, autoOpenExpense, onAutoOpenConsumed, autoOpenWebApp, onAutoOpenWebAppConsumed, onEditWithJarvis }: Props) {
  const { t, L } = useI18n();
  const [programs, setPrograms] = useState<any[]>([]);
  const [mcpApps, setMcpApps] = useState<McpAppMeta[]>([]);
  const [activeMcpApp, setActiveMcpApp] = useState<McpAppMeta | null>(null);
  const [activeWebApp, setActiveWebApp] = useState<any>(null);
  const [pendingWebApp, setPendingWebApp] = useState<any>(null);
  const [allowAppFactory, setAllowAppFactory] = useAppFactoryConsent();
  const [notice, setNotice] = useState('');
  const webAppIframeRef = useRef<HTMLIFrameElement | null>(null);

  useEffect(() => {
    if (!activeWebApp) return;
    return attachIframeBackBridge(
      () => webAppIframeRef.current,
      () => setActiveWebApp(null),
    );
  }, [activeWebApp]);

  useEffect(() => {
    if (!activeMcpApp && !pendingWebApp) return;
    return registerBackHandler(95, () => {
      if (pendingWebApp) {
        setPendingWebApp(null);
        return true;
      }
      if (activeMcpApp) {
        setActiveMcpApp(null);
        return true;
      }
      return false;
    });
  }, [activeMcpApp, pendingWebApp]);

  const buildWebAppUrl = useCallback(
    (targetUrl: string) => {
      const resolved = /^https?:\/\//i.test(targetUrl) ? targetUrl : getApi(targetUrl);
      const tok = getApiToken();
      if (!tok) return resolved;
      const [base, hash = ''] = resolved.split('#');
      const hp = new URLSearchParams(hash);
      hp.set('token', tok);
      return `${base}#${hp.toString()}`;
    },
    [getApi],
  );

  const customWebApps = programs.filter(
    p => p && p.kind === 'webapp' && p.target_url && p.id !== 'builtin-expense-tracker' && p.target_tab !== 'expense-tracker',
  );

  const requestOpenWebApp = useCallback((app: any) => {
    setNotice('');
    if (allowAppFactory) {
      setActiveWebApp(app);
      return;
    }
    setPendingWebApp(app);
  }, [allowAppFactory]);

  const loadPrograms = useCallback(async () => {
    try {
      const [res, mcpRes] = await Promise.all([
        fetch(getApi('/api/programs/overview')),
        fetch(getApi('/api/integrations/mcp/apps')),
      ]);
      if (res.ok) {
        const json = await res.json();
        setPrograms(json.programs || []);
      }
      if (mcpRes.ok) {
        const mjson = await mcpRes.json();
        setMcpApps(mjson.apps || []);
      }
    } catch {
      /* fallback statico sui tile */
    }
  }, [getApi]);

  useEffect(() => {
    void loadPrograms();
  }, [loadPrograms]);

  const openExpenseTracker = useCallback(() => {
    const exp = programs.find(
      p => p.id === 'builtin-expense-tracker' || p.target_tab === 'expense-tracker',
    );
    if (exp && exp.available === false) {
      setNotice(exp.unavailable_reason || 'App Spese non disponibile in questo profilo.');
      return;
    }
    setNotice('');
    setActiveWebApp(
      exp || {
        id: 'builtin-expense-tracker',
        name: t('navExpenses'),
        target_url: '/apps/expense-tracker/',
      },
    );
  }, [programs, t]);

  useEffect(() => {
    if (autoOpenExpense) {
      openExpenseTracker();
      onAutoOpenConsumed?.();
    }
  }, [autoOpenExpense, openExpenseTracker, onAutoOpenConsumed]);

  useEffect(() => {
    if (autoOpenWebApp && autoOpenWebApp.target_url) {
      requestOpenWebApp(autoOpenWebApp);
      onAutoOpenWebAppConsumed?.();
    }
  }, [autoOpenWebApp, onAutoOpenWebAppConsumed, requestOpenWebApp]);

  const tiles: Array<{
    id: string;
    title: string;
    desc: string;
    Icon: typeof LayoutDashboard;
    onClick: () => void;
  }> = [
    {
      id: 'dashboard',
      title: t('navDashboard'),
      desc: L('Stato sistema, GPU, VRAM e attività recenti', 'System status, GPU, VRAM and recent activity'),
      Icon: LayoutDashboard,
      onClick: () => onOpenTab('dashboard'),
    },
    {
      id: 'worldfin',
      title: 'WorldFin',
      desc: L('Terminale quantitativo locale: portafogli, watchlist, fair value e momentum', 'Local quantitative terminal: portfolios, watchlists, fair value and momentum'),
      Icon: LineChart,
      onClick: () => {
        setNotice('');
        setActiveWebApp({
          id: 'builtin-worldfin',
          name: 'WorldFin',
          target_url: '/worldfin/',
        });
      },
    },
    {
      id: 'vinted-radar',
      title: 'Vinted Radar',
      desc: L('Dashboard Vinted Bot: feed live, affari e watchlist — il server si avvia da solo', 'Vinted Bot dashboard: live feed, deals and watchlist — server auto-starts'),
      Icon: ShoppingBag,
      onClick: () => {
        setNotice('');
        setActiveWebApp({
          id: 'builtin-vinted-radar',
          name: 'Vinted Radar',
          target_url: '/vinted/',
        });
      },
    },
    {
      id: 'expense-tracker',
      title: t('navExpenses'),
      desc: L('Movimenti, budget, conti e investimenti sincronizzati', 'Synced transactions, budgets, accounts and investments'),
      Icon: Receipt,
      onClick: openExpenseTracker,
    },
    {
      id: 'health',
      title: t('navHealth'),
      desc: L('Sonno dettagliato, fasi, passi, battito, SpO2 e allenamenti', 'Detailed sleep stages, steps, heart rate, SpO2 and workouts'),
      Icon: HeartPulse,
      onClick: () => onOpenTab('health'),
    },
    {
      id: 'pantry',
      title: t('navPantry'),
      desc: L('Scorte di casa, scadenze e lista spesa condivisa', 'Home pantry, expirations and shared shopping list'),
      Icon: Package,
      onClick: () => onOpenTab('pantry'),
    },
    {
      id: 'programs',
      title: t('navPrograms'),
      desc: `${programs.length > 0 ? `${programs.length} ${L('registrati', 'registered')} · ` : ''}${L('App web, CLI allowlist e connettori MCP', 'Web apps, allowlisted CLI and MCP connectors')}`,
      Icon: AppWindow,
      onClick: () => onOpenTab('programs'),
    },
  ];

  return (
    <div className="flex-1 overflow-y-auto min-h-0 px-3 sm:px-6 md:px-8 py-5 pb-24 md:pb-8">
      <div className="max-w-3xl mx-auto space-y-6">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-zinc-900">{t('navApps')}</h1>
          <p className="text-sm text-zinc-500 mt-1">{L('Strumenti personali, dati locali e utilità di sistema.', 'Personal tools, local data, and system utilities.')}</p>
        </div>

        {notice && (
          <div className="rounded-2xl border border-amber-300 bg-amber-50 px-4 py-3 text-xs text-amber-900 flex items-center justify-between gap-3">
            <span>{notice}</span>
            <button type="button" onClick={() => setNotice('')} className="p-2 cursor-pointer" aria-label="Chiudi">
              <XCircle className="h-4 w-4" />
            </button>
          </div>
        )}

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {tiles.map(({ id, title, desc, Icon, onClick }) => (
            <button
              key={id}
              type="button"
              onClick={onClick}
              className="text-left rounded-2xl border border-[#ECE9E2] bg-white hover:bg-[#F3F1EA] transition-colors p-4 min-h-[84px] flex flex-col justify-between gap-2 cursor-pointer"
            >
              <div className="flex items-center justify-between gap-2">
                <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-[#F3F1EA] text-emerald-700">
                  <Icon className="h-5 w-5" />
                </span>
                <ChevronRight className="h-4 w-4 text-zinc-400 shrink-0" />
              </div>
              <div className="min-w-0">
                <div className="font-semibold text-sm text-zinc-900 truncate">{title}</div>
                <div className="text-xs text-zinc-500 line-clamp-2 mt-0.5">{desc}</div>
              </div>
            </button>
          ))}
        </div>

        {/* LE TUE APP INTERNE (App Factory) */}
        {customWebApps.length > 0 && (
          <div className="rounded-2xl border border-[#ECE9E2] bg-white p-4 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-emerald-600" />
                <div>
                  <h2 className="text-sm font-semibold text-zinc-900">{L('Le tue App interne', 'Your Internal Apps')}</h2>
                  <p className="text-xs text-zinc-500">{L('App web create con OmniLocal, sincronizzate con i tuoi agenti.', 'Web apps built with OmniLocal, synced with your agents.')}</p>
                </div>
              </div>
              <span className="text-[11px] font-mono px-2.5 py-0.5 rounded-full bg-[#F3F1EA] text-zinc-700">
                {customWebApps.length}
              </span>
            </div>
            <div className="rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-3 text-xs text-amber-900 space-y-2">
              <div className="flex items-start gap-2">
                <ShieldAlert className="h-4 w-4 shrink-0 mt-0.5 text-amber-700" />
                <div>
                  <div className="font-semibold">{L('App Factory: codice same-origin', 'App Factory: same-origin code')}</div>
                  <p className="mt-0.5 text-[11px] text-amber-800">
                    {L(
                      "Le app generate eseguono HTML/JS nel tuo browser con l'origine di OmniLocal e possono leggere il token API locale. Non sono un sandbox: aprile solo se ti fidi del codice. Dettagli in docs/APP_FACTORY_SECURITY.md.",
                      "Generated apps run HTML/JS in your browser with OmniLocal's origin and can read the local API token. They are not a sandbox: open them only if you trust the code. Details in docs/APP_FACTORY_SECURITY.md.",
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
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {customWebApps.map(app => (
                <div
                  key={app.id}
                  role="button"
                  tabIndex={0}
                  onClick={() => requestOpenWebApp(app)}
                  onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); requestOpenWebApp(app); } }}
                  className="text-left rounded-xl border border-[#ECE9E2] bg-[#FBFAF7] hover:bg-[#F3F1EA] p-3.5 transition-colors cursor-pointer flex items-center justify-between gap-2"
                >
                  <div className="flex items-center gap-3 min-w-0 flex-1">
                    <span className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-emerald-50 text-emerald-700">
                      <AppWindow className="h-4 w-4" />
                    </span>
                    <div className="min-w-0">
                      <div className="text-sm font-semibold text-zinc-900 truncate">{app.name}</div>
                      {app.description && (
                        <div className="text-xs text-zinc-500 line-clamp-2 mt-0.5">{app.description}</div>
                      )}
                    </div>
                  </div>
                  {onEditWithJarvis && (
                    <button
                      type="button"
                      onClick={e => { e.stopPropagation(); onEditWithJarvis(app); }}
                      title={L('Modifica con Jarvis in chat', 'Edit with Jarvis in chat')}
                      className="inline-flex items-center gap-1 rounded-full px-2.5 h-8 text-[11px] font-medium bg-white border border-[#ECE9E2] text-zinc-700 hover:bg-zinc-100 shrink-0 cursor-pointer"
                    >
                      <Pencil className="h-3 w-3" />
                      {L('Modifica', 'Edit')}
                    </button>
                  )}
                  <ChevronRight className="h-4 w-4 text-zinc-400 shrink-0" />
                </div>
              ))}
            </div>
          </div>
        )}

        {/* SEZIONE MCP APPS (SEP-1865 ui://) */}
        <div className="rounded-2xl border border-[#ECE9E2] bg-white p-4 space-y-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Puzzle className="h-4 w-4 text-[var(--ol-accent)]" />
              <div>
                <h2 className="text-sm font-semibold text-zinc-900">{L('MCP Apps interattive (SEP-1865)', 'Interactive MCP Apps (SEP-1865)')}</h2>
                <p className="text-xs text-zinc-500">{L('App sandboxate esposte da server MCP con risorse', 'Sandboxed apps served by MCP servers via')} <code className="font-mono">ui://</code>.</p>
              </div>
            </div>
            <span className="text-[11px] font-mono px-2.5 py-0.5 rounded-full bg-[#F3F1EA] text-zinc-700">
              {mcpApps.length} {L('disponibili', 'available')}
            </span>
          </div>
          {mcpApps.length === 0 ? (
            <div className="text-xs text-zinc-500 bg-[#FBFAF7] border border-dashed border-[#ECE9E2] rounded-xl px-3.5 py-3">
              Nessuna MCP App rilevata. Collega o importa un server MCP (che espone tool <code className="font-mono">ui://</code>) in <strong>Impostazioni → Connessioni → Server MCP</strong> e premi <strong>Sincronizza</strong>.
            </div>
          ) : (
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {mcpApps.map(app => (
                <button
                  key={`${app.server_id}:${app.tool_name}`}
                  type="button"
                  onClick={() => setActiveMcpApp(app)}
                  className="text-left rounded-xl border border-[#ECE9E2] bg-[#FBFAF7] hover:bg-[#F3F1EA] p-3 transition-colors cursor-pointer flex items-center justify-between gap-2"
                >
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-zinc-900 truncate">{app.title || app.tool_name}</div>
                    <div className="text-[11px] text-zinc-500 truncate">{app.server_name} · {app.resource_uri}</div>
                  </div>
                  <ChevronRight className="h-4 w-4 text-zinc-400 shrink-0" />
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-2xl border border-[#ECE9E2] bg-white divide-y divide-[#ECE9E2] overflow-hidden">
          <button
            type="button"
            onClick={() => onOpenTab('hub')}
            className="w-full min-h-[60px] px-4 py-3 flex items-center gap-3 text-left hover:bg-[#F3F1EA] transition-colors cursor-pointer"
          >
            <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-[#F3F1EA] text-zinc-700 shrink-0">
              <Boxes className="h-5 w-5" />
            </span>
            <span className="min-w-0 flex-1">
              <span className="block text-sm font-semibold text-zinc-900 truncate">{t('navModels')}</span>
              <span className="block text-xs text-zinc-500 truncate">Catalogo Hugging Face, quantizzazioni e download GGUF</span>
            </span>
            <ChevronRight className="h-4 w-4 text-zinc-400 shrink-0" />
          </button>

          <button
            type="button"
            onClick={() => onOpenTab('settings')}
            className="w-full min-h-[60px] px-4 py-3 flex items-center gap-3 text-left hover:bg-[#F3F1EA] transition-colors cursor-pointer"
          >
            <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-[#F3F1EA] text-zinc-700 shrink-0">
              <Settings className="h-5 w-5" />
            </span>
            <span className="min-w-0 flex-1">
              <span className="block text-sm font-semibold text-zinc-900 truncate">{t('navSettings')}</span>
              <span className="block text-xs text-zinc-500 truncate">Connessioni, memoria, voce, backup e aspetto</span>
            </span>
            <ChevronRight className="h-4 w-4 text-zinc-400 shrink-0" />
          </button>
        </div>
      </div>

      {activeMcpApp && (
        <div className="fixed inset-0 z-50 flex flex-col bg-[#FBFAF7]" role="dialog" aria-modal="true" aria-label={activeMcpApp.title || activeMcpApp.tool_name}>
          <div className="flex items-center gap-3 border-b border-[#E7E3DA] bg-white px-4 py-2.5">
            <Puzzle className="h-4 w-4 text-[var(--ol-accent)] shrink-0" />
            <span className="font-semibold text-zinc-900 text-sm truncate">{activeMcpApp.title || activeMcpApp.tool_name}</span>
            <span className="hidden sm:inline text-[11px] font-mono text-zinc-500">{activeMcpApp.server_name} · {activeMcpApp.resource_uri}</span>
            <button
              type="button"
              className="ml-auto inline-flex items-center gap-1.5 rounded-full px-3.5 min-h-[40px] sm:min-h-[34px] text-xs font-medium bg-zinc-900 text-white hover:bg-zinc-700 cursor-pointer"
              onClick={() => setActiveMcpApp(null)}
            >
              <XCircle className="h-3.5 w-3.5" /> Chiudi
            </button>
          </div>
          <div className="flex-1 overflow-y-auto p-3 sm:p-5">
            <McpAppFrame app={activeMcpApp} getApi={getApi} inline={false} />
          </div>
        </div>
      )}

      {activeWebApp && (
        <div className="fixed inset-0 z-50 flex flex-col bg-[#090D16]" role="dialog" aria-modal="true" aria-label={activeWebApp.name}>
          <button
            type="button"
            className="fixed top-3 left-3 z-[60] inline-flex items-center gap-1.5 rounded-full px-3 h-9 text-xs font-semibold bg-zinc-950/75 text-white/90 border border-white/15 backdrop-blur-md shadow-lg hover:bg-zinc-900 hover:text-white transition-all cursor-pointer"
            onClick={() => setActiveWebApp(null)}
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
            src={buildWebAppUrl(activeWebApp.target_url)}
            title={activeWebApp.name}
            sandbox="allow-scripts allow-same-origin allow-forms allow-popups allow-downloads"
            className="flex-1 w-full h-full border-0 bg-[#090D16]"
          />
        </div>
      )}

      {pendingWebApp && (
        <AppFactoryConsentDialog
          appName={pendingWebApp.name || pendingWebApp.id || L('App generata', 'Generated app')}
          onCancel={() => setPendingWebApp(null)}
          onConfirm={remember => {
            if (remember) setAllowAppFactory(true);
            setActiveWebApp(pendingWebApp);
            setPendingWebApp(null);
          }}
        />
      )}
    </div>
  );
}
