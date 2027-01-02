import { useCallback, useEffect, useRef, useState } from 'react';
import { AppWindow, BookOpen, Box, Calendar, ChevronRight, Dumbbell, HeartPulse, LineChart, Package, Pencil, Puzzle, ShieldAlert, Shirt, Sparkles, UserCog, XCircle } from 'lucide-react';
import type { AdaptiveUiManifest, AppTab, McpAppMeta } from '../types';
import { useI18n } from '../lib/i18n';
import { attachIframeBackBridge, registerBackHandler } from '../lib/backNavigation';
import { useAppFactoryConsent } from '../hooks/useAppFactoryConsent';
import { McpAppFrame } from '../components/McpAppFrame';
import { AppFactoryConsentDialog } from '../components/AppFactoryConsentDialog';
import { AppFactoryFrame } from '../components/AppFactoryFrame';

interface Props {
  getApi: (path: string) => string;
  onOpenTab: (tab: AppTab) => void;
  autoOpenExpense?: boolean;
  onAutoOpenConsumed?: () => void;
  autoOpenWebApp?: any;
  onAutoOpenWebAppConsumed?: () => void;
  onEditWithJarvis?: (program: any) => void;
  manifest?: AdaptiveUiManifest;
  proAvailable?: boolean;
  proModules?: Record<string, boolean>;
}

/**
 * Vista "App" polimorfica: ordina i moduli Core e Pro in base al profilo adattivo
 * (`AdaptiveUiManifest`) e mantiene il confine Open-Core.
 */
export function AppsView({
  getApi,
  onOpenTab,
  autoOpenExpense,
  onAutoOpenConsumed,
  autoOpenWebApp,
  onAutoOpenWebAppConsumed,
  onEditWithJarvis,
  manifest,
  proAvailable = true,
  proModules,
}: Props) {
  const { t, L, lang } = useI18n();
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

  const customWebApps = programs.filter(
    p => p && p.kind === 'webapp' && p.target_url && p.id !== 'builtin-expense-tracker' && p.target_tab !== 'expense-tracker',
  );
  const hasCustomWorkoutApp = customWebApps.some(
    p => p.id === 'allenamento-pro' || /\/apps\/allenamento-pro\/?$/i.test(String(p.target_url || '')),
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
      setNotice(exp.unavailable_reason || L('App Spese non disponibile in questo profilo.', 'Expense Tracker is unavailable in this profile.'));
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

  const craftLabel =
    lang === 'en'
      ? manifest?.terminology?.craft_noun_en || 'Craft'
      : manifest?.terminology?.craft_noun_it || 'Attività';

  const hasProMod = (mod: string) => {
    if (!proAvailable) return false;
    if (!proModules) return true;
    return Boolean(proModules[mod]);
  };

  const rawTiles: Array<{
    id: string;
    title: string;
    desc: string;
    Icon: typeof Calendar;
    isPro?: boolean;
    onClick: () => void;
  }> = [
    {
      id: 'calendar',
      title: t('navCalendar'),
      desc: L(
        `Agenda locale (.ics), promemoria ${craftLabel.toLowerCase()} e idee regalo dalle ricorrenze`,
        `Local agenda (.ics), ${craftLabel.toLowerCase()} reminders & occasion gift ideas`,
      ),
      Icon: Calendar,
      onClick: () => onOpenTab('calendar'),
    },
    {
      id: 'wardrobe',
      title: t('navWardrobe'),
      desc: L('Inventario capi da foto/tag e suggerimenti outfit meteo + agenda', 'Clothing inventory via photo/tags & weather-aware outfit suggestions'),
      Icon: Shirt,
      onClick: () => onOpenTab('wardrobe'),
    },
    {
      id: 'journal',
      title: t('navJournal'),
      desc: L('Taccuino personale per catturare idee al volo, appunti e riflessioni', 'Personal notebook for quick ideas, notes, and daily reflections'),
      Icon: BookOpen,
      onClick: () => onOpenTab('journal'),
    },
    ...(hasProMod('cad')
      ? [{
          id: 'cad',
          title: t('navCad'),
          desc: L('Modelli 3D parametrici (.STEP/.STL), schede KiCad PCB, ERC e calcolatore SPICE', 'Parametric 3D CAD (.STEP/.STL), KiCad PCB, ERC and SPICE calculator'),
          Icon: Box,
          isPro: true,
          onClick: () => onOpenTab('cad'),
        }]
      : []),
    ...(hasProMod('apps')
      ? [
          {
            id: 'worldfin',
            title: L('WorldFin (Web App)', 'WorldFin (Web App)'),
            desc: L(
              'Dashboard finanziaria e mercati self-hosted integrata in locale',
              'Built-in local self-hosted financial & markets dashboard',
            ),
            Icon: LineChart,
            isPro: true,
            onClick: () => {
              setNotice('');
              setActiveWebApp({
                id: 'builtin-worldfin',
                name: 'WorldFin',
                target_url: '/worldfin/',
              });
            },
          },
          ...(!hasCustomWorkoutApp
            ? [{
                id: 'allenamento-pro',
                title: L('Allenamento Pro', 'Workout Pro'),
                desc: L(
                  'App palestra integrata (schede, serie, carichi, timer)',
                  'Built-in gym & workout tracker app (plans, sets, loads, timer)',
                ),
                Icon: Dumbbell,
                isPro: true,
                onClick: () => {
                  setNotice('');
                  setActiveWebApp({
                    id: 'allenamento-pro',
                    name: L('Allenamento Pro', 'Workout Pro'),
                    target_url: '/apps/allenamento-pro/',
                  });
                },
              }]
            : []),
        ]
      : []),
    ...(hasProMod('integrations')
      ? [{
          id: 'health',
          title: t('navHealth'),
          desc: L('Sonno dettagliato, fasi, passi, battito, SpO2 e allenamenti', 'Detailed sleep stages, steps, heart rate, SpO2 and workouts'),
          Icon: HeartPulse,
          isPro: true,
          onClick: () => onOpenTab('health'),
        }]
      : []),
    ...(hasProMod('pantry')
      ? [{
          id: 'pantry',
          title: t('navPantry'),
          desc: L('Scorte di casa, scadenze e lista spesa condivisa', 'Home pantry, expirations and shared shopping list'),
          Icon: Package,
          isPro: true,
          onClick: () => onOpenTab('pantry'),
        }]
      : []),
  ];

  const hiddenSet = new Set((manifest?.hidden_modules || []).filter(m => m !== 'profile'));
  const priorityList = manifest?.module_priority || [];
  const tiles = rawTiles
    .filter(tile => !hiddenSet.has(tile.id))
    .sort((a, b) => {
      const ia = priorityList.indexOf(a.id);
      const ib = priorityList.indexOf(b.id);
      return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib);
    });

  return (
    <div className="flex-1 overflow-y-auto min-h-0 px-3 sm:px-6 md:px-8 py-5 pb-24 md:pb-8">
      <div className="max-w-3xl mx-auto space-y-6">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <h1 className="text-2xl font-semibold tracking-tight text-zinc-900">{t('navApps')}</h1>
            <p className="text-sm text-zinc-500 mt-1">{L('Tutti i tuoi strumenti quotidiani: calendario, casa, salute, guardaroba e app locali.', 'Your everyday local tools: calendar, home, health, wardrobe, and custom apps.')}</p>
          </div>
          <button
            type="button"
            onClick={() => onOpenTab('profile')}
            className="inline-flex items-center gap-1.5 rounded-full border border-[#ECE9E2] px-3 py-1.5 text-xs font-semibold cursor-pointer transition-opacity hover:opacity-90"
            style={{ backgroundColor: 'var(--ol-mint)', color: 'var(--ol-accent)' }}
          >
            <UserCog className="h-3.5 w-3.5" />
            <span>{L('Spazio Personale', 'My Space')} · {manifest?.display_role_summary || manifest?.archetype || 'Balanced'}</span>
          </button>
        </div>

        {notice && (
          <div className="rounded-2xl border border-amber-300 bg-amber-50 px-4 py-3 text-xs text-amber-900 flex items-center justify-between gap-3">
            <span>{notice}</span>
            <button type="button" onClick={() => setNotice('')} className="p-2 cursor-pointer" aria-label={L('Chiudi', 'Close')}>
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
                <span
                  className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-[#ECE9E2]"
                  style={{ backgroundColor: 'var(--ol-mint)', color: 'var(--ol-accent)' }}
                >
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
                  <p className="text-xs text-zinc-500">{L('App web create con Omniko, sincronizzate con i tuoi agenti.', 'Web apps built with Omniko, synced with your agents.')}</p>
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
                  <div className="font-semibold">{L('App Factory: sandbox con origine isolata', 'App Factory: isolated-origin sandbox')}</div>
                  <p className="mt-0.5 text-[11px] text-amber-800">
                    {L(
                      "Le app generate girano in un iframe isolato senza allow-same-origin, senza accesso a localStorage o al token API Omniko, e con connect-src 'none'. Comunicano solo il proprio stato via postMessage. Aprile comunque solo se ti fidi del codice.",
                      "Generated apps run in an isolated opaque-origin iframe without allow-same-origin, with no access to localStorage or the Omniko API token, and connect-src 'none'. They sync only their own state over postMessage. Still open them only if you trust the code.",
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
              {L('Nessuna MCP App rilevata. Collega o importa un server MCP (che espone tool ', 'No MCP Apps detected. Connect or import an MCP server exposing ')}
              <code className="font-mono">ui://</code>
              {L(') in ', ' tools in ')}
              <strong>{L('Impostazioni → Connessioni → Server MCP', 'Settings → Connections → MCP Servers')}</strong>
              {L(' e premi ', ' and click ')}
              <strong>{L('Sincronizza', 'Test & Discover')}</strong>.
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
              <XCircle className="h-3.5 w-3.5" /> {L('Chiudi', 'Close')}
            </button>
          </div>
          <div className="flex-1 overflow-y-auto p-3 sm:p-5">
            <McpAppFrame app={activeMcpApp} getApi={getApi} inline={false} />
          </div>
        </div>
      )}

      {activeWebApp && (
        <AppFactoryFrame
          app={activeWebApp}
          getApi={getApi}
          iframeRef={webAppIframeRef}
          onClose={() => setActiveWebApp(null)}
        />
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
