import React from 'react';
import {
  AppWindow,
  Bot,
  Boxes,
  ChevronDown,
  Database,
  DatabaseBackup,
  Download,
  Edit2,
  FolderGit2,
  HeartPulse,
  Image as ImageIcon,
  LayoutDashboard,
  LayoutGrid,
  Lightbulb,
  LineChart,
  Bell,
  MessageSquare,
  Package,
  QrCode,
  Receipt,
  Search,
  Server,
  Settings,
  Trash2,
  X,
} from 'lucide-react';
import type { AppTab, Conversation, GlobalSettings, ModelItem, ServerStatus } from '../types';
import type { ClientHardwareInfo } from '../lib/webllm';
import { useI18n } from '../lib/i18n';
import { NAV_ROUTES, resolveProgramNavigation } from '../lib/navigation';
import { OmniLogo } from './OmniLogo';

type HouseProgram = { id: string; name: string; kind?: string; target_tab?: string; target_url?: string };
const DEFAULT_HOUSE_PROGRAMS: HouseProgram[] = [
  { id: 'builtin-pantry', name: 'Dispensa', kind: 'internal', target_tab: 'pantry' },
];

interface SidebarProps {
  sidebarOpen: boolean;
  setSidebarOpen: (open: boolean) => void;
  activeTab: AppTab;
  setActiveTab: (tab: AppTab) => void;
  status: ServerStatus | null;
  settings: GlobalSettings;
  serverOnline: boolean;
  deviceTarget: 'server' | 'device' | 'hybrid';
  setDeviceTarget: (t: 'server' | 'device' | 'hybrid') => void;
  deviceModels: ModelItem[];
  models: ModelItem[];
  setSelectedModel: (id: string) => void;
  pickBestServerModelId: (list: ModelItem[]) => string;
  clientDevice: ClientHardwareInfo;
  phoneRam: { modelName: string; modelGb: string; totalUsedGb: string; totalRamGb: number; pct: number };
  serverGpuName: string;
  serverGpuVram: string;
  getApi: (path: string) => string;
  conversations: Conversation[];
  activeConvId: string | null;
  editingTitleId: string | null;
  setEditingTitleId: (id: string | null) => void;
  editTitleValue: string;
  setEditTitleValue: (v: string) => void;
  onNewChat: () => void;
  onLoadConversation: (id: string) => void;
  onSaveTitle: (id: string) => void;
  onDeleteConversation: (id: string, e: React.MouseEvent) => void;
  onOpenPersonaInChat?: (personaId: string) => void;
  onOpenSettingsModal?: () => void;
  onManagePersona?: (personaId: string) => void;
  onOpenExpenseTracker?: () => void;
  onOpenWebApp?: (prog: any) => void;
  onNavigationWarning?: (message: string) => void;
  onOpenSearch?: () => void;
  agentUnreadCount?: number;
  unreadConvIds?: Set<string>;
}

const AGENT_ICON_COLOR: Record<string, string> = {
  emerald: 'text-emerald-600',
  amber: 'text-amber-600',
  sky: 'text-sky-600',
  indigo: 'text-indigo-600',
  rose: 'text-rose-600',
  teal: 'text-teal-600',
  cyan: 'text-cyan-600',
  violet: 'text-violet-600',
  purple: 'text-purple-600',
  orange: 'text-orange-600',
  blue: 'text-blue-600',
  green: 'text-emerald-600',
};

function agentIconColorClass(color?: string): string {
  const key = String(color || '').trim().toLowerCase();
  return AGENT_ICON_COLOR[key] || 'text-zinc-400';
}

export function Sidebar({
  sidebarOpen,
  setSidebarOpen,
  activeTab,
  setActiveTab,
  status,
  settings,
  serverOnline,
  deviceTarget,
  clientDevice,
  serverGpuName,
  getApi,
  conversations,
  activeConvId,
  editingTitleId,
  setEditingTitleId,
  editTitleValue,
  setEditTitleValue,
  onNewChat,
  onLoadConversation,
  onSaveTitle,
  onDeleteConversation,
  onOpenPersonaInChat,
  onOpenSettingsModal,
  onManagePersona,
  onOpenExpenseTracker,
  onOpenWebApp,
  onNavigationWarning,
  onOpenSearch,
  agentUnreadCount = 0,
  unreadConvIds,
}: SidebarProps) {
  const { t, lang, setLang, L } = useI18n();
  // Sottomenu espandibili (stile Unsloth: "Immagini" / "Altro → Audio")
  const [agentsMenuOpen, setAgentsMenuOpen] = React.useState(false);
  const [moreMenuOpen, setMoreMenuOpen] = React.useState(false);
  const [homeMenuOpen, setHomeMenuOpen] = React.useState(false);
  const [housePrograms, setHousePrograms] = React.useState<HouseProgram[]>(DEFAULT_HOUSE_PROGRAMS);

  React.useEffect(() => {
    if (!homeMenuOpen) return;
    let cancelled = false;
    (async () => {
      try {
        const res = await fetch(getApi('/api/programs/overview'));
        if (!res.ok) throw new Error('programs');
        const json = await res.json();
        const list: HouseProgram[] = (json.programs || []).filter(
          (p: any) =>
            p.enabled !== false &&
            p.target_tab !== 'expense-tracker' &&
            p.id !== 'builtin-expense-tracker',
        );
        if (!cancelled && list.length > 0) setHousePrograms(list);
      } catch {
        /* resta la lista di default */
      }
    })();
    return () => { cancelled = true; };
  }, [homeMenuOpen, getApi]);

  const openHouseProgram = (p: HouseProgram) => {
    const resolved = resolveProgramNavigation(p);
    if (resolved.type === 'internal') {
      setActiveTab(resolved.tab);
    } else if (resolved.type === 'webapp') {
      if (onOpenWebApp) onOpenWebApp(p);
      else setActiveTab('programs');
    } else if (resolved.type === 'action') {
      setActiveTab('programs');
    } else {
      onNavigationWarning?.(resolved.message);
      setActiveTab(resolved.fallbackTab);
    }
    setSidebarOpen(false);
  };
  const goToSettingsSection = (sectionId: string) => {
    setActiveTab('settings');
    setSidebarOpen(false);
    setTimeout(
      () => document.getElementById(sectionId)?.scrollIntoView({ behavior: 'smooth', block: 'start' }),
      90,
    );
  };
  const navItemCls = (active: boolean) =>
    `w-full flex items-center gap-3 px-3.5 py-2 rounded-xl text-sm transition-colors cursor-pointer ${
      active
        ? 'ol-nav-active'
        : 'text-zinc-600 hover:text-zinc-900 hover:bg-[#F3F1EA]'
    }`;
  const subItemCls =
    'w-full flex items-center gap-2.5 pl-11 pr-3 py-1.5 rounded-full text-[13px] text-zinc-600 hover:text-zinc-900 hover:bg-[#F3F1EA] transition-colors cursor-pointer text-left';
  return (
    <>
      {/* SIDEBAR OVERLAY MOBILE */}
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-40 bg-zinc-900/40 backdrop-blur-xs md:hidden"
          onClick={() => setSidebarOpen(false)}
        />
      )}

      {/* SIDEBAR (SUPERFICIE SALVIA / OBSIDIAN STILE OMNILOCAL) */}
      <aside
        className={`fixed md:static inset-y-0 left-0 z-50 flex w-[86vw] max-w-[21rem] md:w-[260px] lg:w-[272px] md:max-w-none flex-col border-r border-[#ECE9E2] bg-[#F3F1EA] transition-transform duration-300 ease-in-out md:translate-x-0 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        {/* BRAND / GPU STATUS */}
        <div className="safe-top-padding px-4 py-3 border-b border-[#ECE9E2]">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <OmniLogo size={32} className="shrink-0" />
              <div>
                <h1 className="font-semibold text-sm tracking-tight text-zinc-900">OmniLocal</h1>
                <p className="text-[11px] text-zinc-500">
                  {status?.context_size ? `${Math.round(status.context_size / 1024)}K ctx` : `${Math.round((settings.context_window || 51200) / 1024)}K ctx`} • {t('tagLocal')}
                </p>
              </div>
            </div>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() => {
                  if (onOpenSearch) {
                    onOpenSearch();
                  } else {
                    setActiveTab('settings');
                  }
                  setSidebarOpen(false);
                }}
                className="p-1.5 rounded-full text-zinc-500 hover:text-zinc-900 hover:bg-[#F3F1EA] cursor-pointer"
                title="Ricerca rapida (Ctrl+K)"
                aria-label="Ricerca rapida"
              >
                <Search className="h-4 w-4" aria-hidden="true" />
              </button>
              <button
                type="button"
                onClick={() => setSidebarOpen(false)}
                aria-label="Chiudi barra laterale"
                className="p-1.5 rounded-full text-zinc-500 hover:text-zinc-900 hover:bg-[#F3F1EA] md:hidden"
              >
                <X className="h-5 w-5" aria-hidden="true" />
              </button>
            </div>
          </div>

        </div>

        {/* AZIONE PRIMARIA + NAV PRINCIPALE — stesso ordine del mobile (OL-15): Chat, Studio, Progetti, Agenti, App */}
        <div className="p-2.5 space-y-0.5">
          <button
            type="button"
            onClick={() => { onNewChat(); setActiveTab('chat'); setSidebarOpen(false); }}
            className="w-full flex items-center gap-2.5 px-3.5 py-2.5 mb-1 rounded-xl text-sm font-semibold ol-btn-primary transition-colors cursor-pointer"
          >
            <Edit2 className="h-4 w-4 shrink-0" />
            {t('newChat')}
          </button>
          {onOpenSearch && (
            <button
              type="button"
              onClick={() => { onOpenSearch(); setSidebarOpen(false); }}
              className="w-full flex items-center gap-2.5 px-3.5 py-2 mb-1.5 rounded-xl text-sm text-zinc-600 hover:text-zinc-900 hover:bg-[#ECE9E2] transition-colors cursor-pointer"
            >
              <Search className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span className="flex-1 text-left">{L('Cerca', 'Search')}</span>
              <kbd className="rounded border border-[#E3E0D6] bg-white px-1.5 py-0.5 text-[10px] font-mono text-zinc-500">
                Ctrl K
              </kbd>
            </button>
          )}
          <button
            type="button"
            onClick={() => { setActiveTab('chat'); setSidebarOpen(false); }}
            className={navItemCls(activeTab === 'chat')}
            aria-current={activeTab === 'chat' ? 'page' : undefined}
          >
            <MessageSquare className="h-4 w-4 shrink-0" />
            {t('navChat')}
          </button>
          <button
            type="button"
            onClick={() => { setActiveTab('media'); setSidebarOpen(false); }}
            className={navItemCls(activeTab === 'media')}
            aria-current={activeTab === 'media' ? 'page' : undefined}
          >
            <ImageIcon className="h-4 w-4 shrink-0" />
            {t('navStudio')}
          </button>
          <button
            type="button"
            onClick={() => { setActiveTab('projects'); setSidebarOpen(false); }}
            className={navItemCls(activeTab === 'projects')}
            aria-current={activeTab === 'projects' ? 'page' : undefined}
          >
            <FolderGit2 className="h-4 w-4 shrink-0" />
            {t('navProjects')}
          </button>

          {/* Agenti: voce principale + sottomenu con i profili (@tag) */}
          <div>
            <div className={navItemCls(activeTab === 'agents')}>
              <button
                type="button"
                className="flex items-center gap-3 flex-1 min-w-0 cursor-pointer text-left"
                onClick={() => { setActiveTab('agents'); setSidebarOpen(false); }}
                aria-current={activeTab === 'agents' ? 'page' : undefined}
              >
                <Bot className="h-4 w-4 shrink-0" />
                <span className="truncate">{t('navAgents')}</span>
                {agentUnreadCount > 0 && (
                  <span
                    className="ml-auto inline-flex items-center gap-1 px-1.5 py-0.5 rounded-full bg-emerald-600 text-white text-[10px] font-semibold leading-none shrink-0"
                    title={L(`${agentUnreadCount} nuovi messaggi dagli agenti`, `${agentUnreadCount} unread agent messages`)}
                  >
                    <span className="h-1.5 w-1.5 rounded-full bg-white" />
                    {agentUnreadCount > 99 ? '99+' : agentUnreadCount}
                  </span>
                )}
              </button>
              <button
                type="button"
                aria-label="Sottomenu agenti"
                onClick={() => setAgentsMenuOpen(v => !v)}
                className="p-0.5 text-zinc-400 hover:text-zinc-800 cursor-pointer shrink-0"
              >
                <ChevronDown className={`h-4 w-4 transition-transform ${agentsMenuOpen ? 'rotate-180' : ''}`} />
              </button>
            </div>
            {agentsMenuOpen && (
              <div className="mt-0.5 space-y-0.5 max-h-64 overflow-y-auto pr-0.5 pb-0.5">
                {(status?.personas || []).filter(p => p.id !== 'default').map(p => (
                  <div key={p.id} className="flex items-center pr-1">
                    <button
                      type="button"
                      title={p.label}
                      className="flex items-center gap-2.5 flex-1 min-w-0 pl-9 pr-1 py-1.5 rounded-full text-[13px] text-zinc-600 hover:text-zinc-900 hover:bg-[#F3F1EA] transition-colors cursor-pointer text-left"
                      onClick={() => {
                        if (onOpenPersonaInChat) onOpenPersonaInChat(p.id);
                        else setActiveTab('agents');
                        setSidebarOpen(false);
                      }}
                    >
                      <Bot className={`h-3.5 w-3.5 shrink-0 ${agentIconColorClass(p.color)}`} />
                      <span className="truncate">{p.label}</span>
                      <span className="ml-auto text-[10px] text-zinc-400 font-mono max-sm:hidden">@{p.id}</span>
                    </button>
                    <button
                      type="button"
                      className="p-1.5 rounded-full text-zinc-400 hover:text-zinc-900 hover:bg-[#F3F1EA] transition-colors cursor-pointer shrink-0"
                      title={`Gestisci ${p.label}: memorie, stile, umore, voce`}
                      aria-label={`Gestisci ${p.label}`}
                      onClick={() => {
                        onManagePersona?.(p.id);
                        setSidebarOpen(false);
                      }}
                    >
                      <Settings className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>

          {/* App: voce principale + sottomenu (Dashboard, Spese, Dispensa, Programmi) */}
          <div>
            <div className={navItemCls(activeTab === 'apps' || activeTab === 'dashboard' || activeTab === 'pantry' || activeTab === 'health' || activeTab === 'programs')}>
              <button
                type="button"
                className="flex items-center gap-3 flex-1 min-w-0 cursor-pointer text-left"
                onClick={() => { setActiveTab('apps'); setSidebarOpen(false); }}
                aria-current={activeTab === 'apps' ? 'page' : undefined}
              >
                <LayoutGrid className="h-4 w-4 shrink-0" />
                <span className="truncate">{t('navApps')}</span>
              </button>
              <button
                type="button"
                aria-label="Sottomenu App"
                onClick={() => setHomeMenuOpen(v => !v)}
                className="p-0.5 text-zinc-400 hover:text-zinc-800 cursor-pointer shrink-0"
              >
                <ChevronDown className={`h-4 w-4 transition-transform ${homeMenuOpen ? 'rotate-180' : ''}`} />
              </button>
            </div>
            {homeMenuOpen && (
              <div className="mt-0.5 space-y-0.5 max-h-64 overflow-y-auto pr-0.5 pb-0.5">
                <button type="button" className={subItemCls} onClick={() => { setActiveTab('dashboard'); setSidebarOpen(false); }}>
                  <LayoutDashboard className="h-3.5 w-3.5 shrink-0 text-zinc-400" /> {t('navDashboard')}
                </button>
                <button type="button" className={subItemCls} onClick={() => { setActiveTab('health'); setSidebarOpen(false); }}>
                  <HeartPulse className="h-3.5 w-3.5 shrink-0 text-zinc-400" /> {t('navHealth')}
                </button>
                <button
                  type="button"
                  className={subItemCls}
                  onClick={() => {
                    onOpenWebApp?.({ id: 'builtin-worldfin', name: 'WorldFin', target_url: '/worldfin/' });
                    setSidebarOpen(false);
                  }}
                >
                  <LineChart className="h-3.5 w-3.5 shrink-0 text-zinc-400" /> WorldFin
                </button>
                <button
                  type="button"
                  className={subItemCls}
                  onClick={() => {
                    if (onOpenExpenseTracker) onOpenExpenseTracker();
                    else setActiveTab('apps');
                    setSidebarOpen(false);
                  }}
                >
                  <Receipt className="h-3.5 w-3.5 shrink-0 text-zinc-400" /> {t('navExpenses')}
                </button>
                {housePrograms.map(p => {
                  const Icon = p.target_tab === 'pantry' ? Package : /luci|light/i.test(p.name) ? Lightbulb : /allarm|alarm/i.test(p.name) ? Bell : AppWindow;
                  return (
                    <button
                      key={p.id}
                      type="button"
                      title={p.name}
                      className={subItemCls}
                      onClick={() => openHouseProgram(p)}
                    >
                      <Icon className="h-3.5 w-3.5 shrink-0 text-zinc-400" />
                      <span className="truncate">{p.name}</span>
                    </button>
                  );
                })}
                <button type="button" className={subItemCls} onClick={() => { setActiveTab('programs'); setSidebarOpen(false); }}>
                  <AppWindow className="h-3.5 w-3.5 shrink-0 text-zinc-400" /> {t(NAV_ROUTES.programs.titleKey)}
                </button>
              </div>
            )}
          </div>
        </div>

        {/* CRONOLOGIA CHAT (raggruppata per progetto, stile Strata) */}
        <div className="flex-1 min-h-0 overflow-y-auto px-2 py-3 space-y-1.5">
          {(() => {
            const groups: { id: string; name: string; convs: Conversation[] }[] = [];
            const plain: Conversation[] = [];
            for (const conv of conversations) {
              // Nasconde le sessioni progetto vuote (solo messaggio di benvenuto)
              // e le chat normali completamente vuote.
              if (conv.project_id && (conv.user_message_count ?? 1) === 0) continue;
              if (!conv.project_id && (conv.message_count ?? 1) === 0) continue;
              if (conv.project_id) {
                let g = groups.find(x => x.id === conv.project_id);
                if (!g) {
                  g = {
                    id: conv.project_id,
                    name: conv.project_name ||
                      (conv.title.startsWith('Progetto: ') ? conv.title.slice(9) : conv.title),
                    convs: [],
                  };
                  groups.push(g);
                }
                g.convs.push(conv);
              } else {
                plain.push(conv);
              }
            }
            const personaList = status?.personas || [];
            const renderConv = (conv: Conversation) => {
              const isUnread = Boolean(unreadConvIds?.has(conv.id) && activeConvId !== conv.id);
              const matchedPersona =
                (conv.persona && conv.persona !== 'default'
                  ? personaList.find(p => p.id === conv.persona)
                  : undefined) ||
                (conv.domain && conv.domain !== 'global'
                  ? personaList.find(p => p.domain === conv.domain && p.id !== 'default')
                  : undefined);
              const convIconColor = matchedPersona
                ? agentIconColorClass(matchedPersona.color)
                : 'text-zinc-400 group-hover:text-zinc-700';
              return (
              <div
                key={conv.id}
                onClick={() => onLoadConversation(conv.id)}
                className={`group relative flex items-center justify-between rounded-xl px-3 py-2.5 text-sm cursor-pointer transition-colors ${
                  activeConvId === conv.id
                    ? 'bg-[#F3F1EA] text-zinc-900 font-semibold'
                    : isUnread
                      ? 'text-zinc-900 font-semibold hover:bg-[#F3F1EA]/70'
                      : 'text-zinc-600 hover:bg-[#F3F1EA]/70 hover:text-zinc-900'
                }`}
              >
                <div className="flex items-center gap-2 overflow-hidden pr-6">
                  {isUnread && (
                    <span
                      className="h-2 w-2 rounded-full bg-emerald-500 shrink-0"
                      title={L('Nuovo messaggio non letto', 'Unread message')}
                    />
                  )}
                  {conv.project_id
                    ? <FolderGit2 className="h-4 w-4 shrink-0 text-zinc-400" />
                    : <MessageSquare className={`h-4 w-4 shrink-0 ${convIconColor}`} />}
                  {editingTitleId === conv.id ? (
                    <input
                      type="text"
                      value={editTitleValue}
                      onChange={e => setEditTitleValue(e.target.value)}
                      onKeyDown={e => e.key === 'Enter' && onSaveTitle(conv.id)}
                      onBlur={() => onSaveTitle(conv.id)}
                      autoFocus
                      className="w-full bg-white px-1 py-0.5 text-xs text-zinc-900 rounded-sm border border-zinc-400 outline-none"
                      onClick={e => e.stopPropagation()}
                    />
                  ) : (() => {
                    const displayTitle =
                      conv.title.startsWith('Progetto: ') && conv.summary
                        ? conv.summary
                        : conv.title;
                    return (
                      <span className="truncate text-[13px]" title={conv.summary || conv.title}>
                        {displayTitle}
                      </span>
                    );
                  })()}
                </div>

                <div className="absolute right-1 flex items-center gap-0.5 opacity-0 group-hover:opacity-100 transition-opacity">
                  <button
                    onClick={e => {
                      e.stopPropagation();
                      setEditingTitleId(conv.id);
                      setEditTitleValue(conv.title);
                    }}
                    className="p-1 text-zinc-500 hover:text-zinc-900 hover:bg-[#ECE9E2] rounded-sm"
                    title={t('rename')}
                  >
                    <Edit2 className="h-3 w-3" />
                  </button>
                  <button
                    onClick={e => onDeleteConversation(conv.id, e)}
                    className="p-1 text-zinc-500 hover:text-red-600 hover:bg-[#ECE9E2] rounded-sm"
                    title={t('delete')}
                  >
                    <Trash2 className="h-3 w-3" />
                  </button>
                </div>
              </div>
              );
            };
            return (
              <>
                {groups.length > 0 && (
                  <div className="px-2 pt-1 pb-1 text-[12px] text-zinc-400">Progetti</div>
                )}
                {groups.map(g => (
                  <React.Fragment key={g.id}>
                    <div className="px-2 pt-1.5 pb-1 text-[13px] font-medium text-zinc-700 flex items-center gap-1.5">
                      <FolderGit2 className="h-3.5 w-3.5 text-zinc-400 shrink-0" />
                      <span className="truncate">{g.name}</span>
                    </div>
                    {g.convs.map(renderConv)}
                  </React.Fragment>
                ))}
                <div className="px-2 pt-3 pb-1 text-[12px] text-zinc-400">
                  {t('history')}
                </div>
                {plain.map(renderConv)}
                {conversations.length === 0 && (
                  <p className="px-3 py-4 text-center text-xs text-zinc-400 italic">
                    {t('noChats')}
                  </p>
                )}
              </>
            );
          })()}
        </div>

        {/* ACCESSI DIRETTI DESKTOP: Modelli e Impostazioni (OL-15) */}
        <div className="px-2.5 pt-2 pb-1 border-t border-[#ECE9E2] space-y-0.5">
          <button
            type="button"
            onClick={() => { setActiveTab('hub'); setSidebarOpen(false); }}
            className={navItemCls(activeTab === 'hub')}
            aria-current={activeTab === 'hub' ? 'page' : undefined}
          >
            <Boxes className="h-4 w-4 shrink-0" />
            {t('navModels')}
          </button>
          <div>
            <div className={navItemCls(activeTab === 'settings')}>
              <button
                type="button"
                className="flex items-center gap-3 flex-1 min-w-0 cursor-pointer text-left"
                onClick={() => { setActiveTab('settings'); setSidebarOpen(false); }}
                aria-current={activeTab === 'settings' ? 'page' : undefined}
              >
                <Settings className="h-4 w-4 shrink-0" />
                <span className="truncate">{t('navSettings')}</span>
              </button>
              <button
                type="button"
                aria-label="Sezioni impostazioni"
                onClick={() => setMoreMenuOpen(v => !v)}
                className="p-0.5 text-zinc-400 hover:text-zinc-800 cursor-pointer shrink-0"
              >
                <ChevronDown className={`h-4 w-4 transition-transform ${moreMenuOpen ? 'rotate-180' : ''}`} />
              </button>
            </div>
            {moreMenuOpen && (
              <div className="mt-0.5 space-y-0.5 max-h-48 overflow-y-auto pr-0.5 pb-0.5">
                <button type="button" className={subItemCls} onClick={() => goToSettingsSection('sec-memoria')}>
                  <Database className="h-3.5 w-3.5 shrink-0 text-zinc-400" /> {L('Memoria', 'Memory')}
                </button>
                <button type="button" className={subItemCls} onClick={() => goToSettingsSection('sec-connessioni')}>
                  <Server className="h-3.5 w-3.5 shrink-0 text-zinc-400" /> {L('Connessioni esterne', 'External connections')}
                </button>
                <button type="button" className={subItemCls} onClick={() => goToSettingsSection('sec-server')}>
                  <QrCode className="h-3.5 w-3.5 shrink-0 text-zinc-400" /> {L('Pairing telefono', 'Phone pairing')}
                </button>
                <button type="button" className={subItemCls} onClick={() => goToSettingsSection('sec-backup')}>
                  <DatabaseBackup className="h-3.5 w-3.5 shrink-0 text-zinc-400" /> Backup
                </button>
                <button type="button" className={subItemCls} onClick={() => goToSettingsSection('sec-apk')}>
                  <Download className="h-3.5 w-3.5 shrink-0 text-zinc-400" /> {L('Aggiorna app', 'Update app')}
                </button>
              </div>
            )}
          </div>
        </div>

        {/* FOOTER UTENTE — stile Unsloth: avatar + nome/stato, lingua, ingranaggio */}
        <div className="safe-bottom-padding px-3 py-2.5 border-t border-[#ECE9E2] flex items-center gap-2.5">
          <div className="relative shrink-0">
            <div className="flex h-8 w-8 items-center justify-center rounded-full bg-zinc-900 text-white text-xs font-semibold">
              O
            </div>
            <span
              aria-hidden="true"
              className={`absolute bottom-0 right-0 h-2.5 w-2.5 rounded-full border-2 border-white ${serverOnline ? 'bg-emerald-500' : 'bg-zinc-300'}`}
            />
          </div>
          <div className="min-w-0 flex-1">
            <div className="text-[13px] font-medium text-zinc-900 truncate">
              {deviceTarget === 'device' ? clientDevice.short : serverGpuName}
            </div>
            <div className="text-[11px] tabular-nums text-zinc-500 truncate">
              OmniLocal · {serverOnline ? t('online') : 'Offline'} · v{__APP_VERSION__}
            </div>
          </div>
          <button
            type="button"
            onClick={() => setLang(lang === 'it' ? 'en' : 'it')}
            className="px-2 py-1 rounded-full border border-[#ECE9E2] hover:bg-[#F3F1EA] font-mono font-semibold text-[11px] text-zinc-600 cursor-pointer shrink-0"
            title={lang === 'it' ? 'Passa a English' : 'Passa a Italiano'}
          >
            {lang === 'it' ? 'IT' : 'EN'}
          </button>
          <button
            type="button"
            onClick={() => onOpenSettingsModal?.()}
            className="p-1.5 rounded-full text-zinc-500 hover:text-zinc-900 hover:bg-[#F3F1EA] cursor-pointer shrink-0"
            title="Impostazioni rapide"
          >
            <Settings className="h-4 w-4" />
          </button>
        </div>
      </aside>
    </>
  );
}
