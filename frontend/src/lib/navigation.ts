/**
 * Mappa unica tipizzata della navigazione OmniLocal AI (OL-14 + OL-15).
 * Unica fonte di verita' per ordine desktop/mobile, titoli i18n, genitore,
 * icona, azioni e apertura contestuale del selettore modelli.
 */
import type { AppTab } from '../types';

export type NavTitleKey =
  | 'navChat'
  | 'navStudio'
  | 'navProjects'
  | 'navAgents'
  | 'navApps'
  | 'navModels'
  | 'navHub'
  | 'navHubShort'
  | 'navMedia'
  | 'navWorkspace'
  | 'navPantry'
  | 'navHealth'
  | 'navDashboard'
  | 'navPrograms'
  | 'navSettings';

export type NavIconKey =
  | 'chat'
  | 'apps'
  | 'hub'
  | 'media'
  | 'projects'
  | 'agents'
  | 'pantry'
  | 'dashboard'
  | 'programs'
  | 'settings';

export type NavActionId =
  | 'model_picker'
  | 'image_model_picker'
  | 'context_pill'
  | 'pc_widget'
  | 'theme_toggle'
  | 'settings_link'
  | 'search';

export interface NavRouteMeta {
  id: AppTab;
  kind: 'internal';
  titleKey: NavTitleKey;
  shortTitleKey?: NavTitleKey;
  parent: AppTab | null;
  iconKey: NavIconKey;
  supportsModelPicker: boolean;
  bottomNavId: AppTab | null;
  sidebarGroup: AppTab;
  actions: readonly NavActionId[];
}

export const APP_TABS: readonly AppTab[] = [
  'chat',
  'media',
  'projects',
  'agents',
  'apps',
  'hub',
  'dashboard',
  'pantry',
  'health',
  'programs',
  'settings',
] as const;

export const PRIMARY_NAV_ORDER: readonly AppTab[] = [
  'chat',
  'media',
  'projects',
  'agents',
  'apps',
] as const;

const APP_TAB_SET = new Set<string>(APP_TABS);

export function isAppTab(value: unknown): value is AppTab {
  return typeof value === 'string' && APP_TAB_SET.has(value);
}

export const NAV_ROUTES: Record<AppTab, NavRouteMeta> = {
  chat: {
    id: 'chat',
    kind: 'internal',
    titleKey: 'navChat',
    parent: null,
    iconKey: 'chat',
    supportsModelPicker: true,
    bottomNavId: 'chat',
    sidebarGroup: 'chat',
    actions: ['model_picker', 'context_pill', 'pc_widget', 'theme_toggle', 'settings_link', 'search'],
  },
  media: {
    id: 'media',
    kind: 'internal',
    titleKey: 'navStudio',
    parent: null,
    iconKey: 'media',
    supportsModelPicker: true,
    bottomNavId: 'media',
    sidebarGroup: 'media',
    actions: ['image_model_picker', 'context_pill', 'theme_toggle', 'settings_link'],
  },
  projects: {
    id: 'projects',
    kind: 'internal',
    titleKey: 'navProjects',
    parent: null,
    iconKey: 'projects',
    supportsModelPicker: false,
    bottomNavId: 'projects',
    sidebarGroup: 'projects',
    actions: ['pc_widget', 'theme_toggle', 'settings_link', 'search'],
  },
  agents: {
    id: 'agents',
    kind: 'internal',
    titleKey: 'navAgents',
    parent: null,
    iconKey: 'agents',
    supportsModelPicker: false,
    bottomNavId: 'agents',
    sidebarGroup: 'agents',
    actions: ['pc_widget', 'theme_toggle', 'settings_link'],
  },
  apps: {
    id: 'apps',
    kind: 'internal',
    titleKey: 'navApps',
    parent: null,
    iconKey: 'apps',
    supportsModelPicker: false,
    bottomNavId: 'apps',
    sidebarGroup: 'apps',
    actions: ['context_pill', 'theme_toggle', 'settings_link'],
  },
  hub: {
    id: 'hub',
    kind: 'internal',
    titleKey: 'navModels',
    shortTitleKey: 'navModels',
    parent: 'apps',
    iconKey: 'hub',
    supportsModelPicker: false,
    bottomNavId: 'apps',
    sidebarGroup: 'hub',
    actions: ['context_pill', 'theme_toggle', 'settings_link'],
  },
  dashboard: {
    id: 'dashboard',
    kind: 'internal',
    titleKey: 'navDashboard',
    parent: 'apps',
    iconKey: 'dashboard',
    supportsModelPicker: false,
    bottomNavId: 'apps',
    sidebarGroup: 'apps',
    actions: ['context_pill', 'theme_toggle', 'settings_link'],
  },
  pantry: {
    id: 'pantry',
    kind: 'internal',
    titleKey: 'navPantry',
    parent: 'apps',
    iconKey: 'pantry',
    supportsModelPicker: false,
    bottomNavId: 'apps',
    sidebarGroup: 'apps',
    actions: ['theme_toggle', 'settings_link'],
  },
  health: {
    id: 'health',
    kind: 'internal',
    titleKey: 'navHealth',
    parent: 'apps',
    iconKey: 'pantry',
    supportsModelPicker: false,
    bottomNavId: 'apps',
    sidebarGroup: 'apps',
    actions: ['theme_toggle', 'settings_link'],
  },
  programs: {
    id: 'programs',
    kind: 'internal',
    titleKey: 'navPrograms',
    parent: 'apps',
    iconKey: 'programs',
    supportsModelPicker: false,
    bottomNavId: 'apps',
    sidebarGroup: 'apps',
    actions: ['theme_toggle', 'settings_link'],
  },
  settings: {
    id: 'settings',
    kind: 'internal',
    titleKey: 'navSettings',
    parent: 'apps',
    iconKey: 'settings',
    supportsModelPicker: false,
    bottomNavId: null,
    sidebarGroup: 'settings',
    actions: ['theme_toggle', 'search'],
  },
};

export interface BottomNavEntry {
  id: AppTab;
  labelKey: 'navChat' | 'navStudio' | 'navProjects' | 'navAgents' | 'navApps';
  iconKey: NavIconKey;
}

// Stesso identico ordine su telefono e desktop (OL-15): Chat, Studio, Progetti, Agenti, App.
export const BOTTOM_NAV_ENTRIES: readonly BottomNavEntry[] = [
  { id: 'chat', labelKey: 'navChat', iconKey: 'chat' },
  { id: 'media', labelKey: 'navStudio', iconKey: 'media' },
  { id: 'projects', labelKey: 'navProjects', iconKey: 'projects' },
  { id: 'agents', labelKey: 'navAgents', iconKey: 'agents' },
  { id: 'apps', labelKey: 'navApps', iconKey: 'apps' },
] as const;

export function getNavRoute(tab: unknown): NavRouteMeta {
  return isAppTab(tab) ? NAV_ROUTES[tab] : NAV_ROUTES.chat;
}

export function canOpenModelPicker(tab: unknown): boolean {
  return isAppTab(tab) ? NAV_ROUTES[tab].supportsModelPicker : false;
}

export function hasNavAction(tab: unknown, action: NavActionId): boolean {
  return isAppTab(tab) ? NAV_ROUTES[tab].actions.includes(action) : false;
}

export function getNavBackTarget(tab: unknown): AppTab | null {
  return isAppTab(tab) ? NAV_ROUTES[tab].parent : 'chat';
}

export function isBottomNavActive(entryId: AppTab, activeTab: AppTab): boolean {
  return NAV_ROUTES[activeTab]?.bottomNavId === entryId;
}

export function validateTabNavigation(
  target: unknown,
  fallback: AppTab = 'chat',
): { ok: true; tab: AppTab } | { ok: false; tab: AppTab; message: string } {
  if (isAppTab(target)) {
    return { ok: true, tab: target };
  }
  const label = typeof target === 'string' && target.trim() ? target.trim() : '(vuoto)';
  return {
    ok: false,
    tab: fallback,
    message: `Destinazione sconosciuta: "${label}". Ritorno a ${fallback}.`,
  };
}

export type ProgramNavigationResult =
  | { type: 'internal'; tab: AppTab }
  | { type: 'webapp'; url: string; title: string }
  | { type: 'action'; kind: 'cli' | 'mcp' }
  | { type: 'invalid'; fallbackTab: AppTab; message: string };

export function resolveProgramNavigation(program: {
  id?: unknown;
  name?: unknown;
  kind?: unknown;
  target_tab?: unknown;
  target_url?: unknown;
} | null | undefined): ProgramNavigationResult {
  if (!program || typeof program !== 'object') {
    return {
      type: 'invalid',
      fallbackTab: 'programs',
      message: 'Programma non valido o mancante.',
    };
  }
  const kind = String(program.kind || '').trim().toLowerCase();
  const title = String(program.name || program.id || 'Programma').trim();
  if (kind === 'internal') {
    if (isAppTab(program.target_tab)) {
      return { type: 'internal', tab: program.target_tab };
    }
    const rawTarget = String(program.target_tab || '').trim() || '(mancante)';
    return {
      type: 'invalid',
      fallbackTab: 'programs',
      message: `La vista interna "${title}" punta a una destinazione non valida ("${rawTarget}").`,
    };
  }
  if (kind === 'webapp') {
    const rawUrl = typeof program.target_url === 'string' ? program.target_url.trim() : '';
    if (!rawUrl || !(/^https?:\/\//i.test(rawUrl) || rawUrl.startsWith('/'))) {
      return {
        type: 'invalid',
        fallbackTab: 'programs',
        message: `La webapp "${title}" non ha un indirizzo valido.`,
      };
    }
    return { type: 'webapp', url: rawUrl, title };
  }
  if (kind === 'cli' || kind === 'mcp') {
    return { type: 'action', kind };
  }
  return {
    type: 'invalid',
    fallbackTab: 'programs',
    message: `Tipo di programma non supportato per "${title}": "${kind || 'sconosciuto'}".`,
  };
}
