import { AppWindow, Bot, Boxes, FolderGit2, LayoutGrid, MessageSquare, Settings, Wand2 } from 'lucide-react';
import type { AppTab } from '../types';
import { useI18n } from '../lib/i18n';
import { BOTTOM_NAV_ENTRIES, isBottomNavActive, type NavIconKey } from '../lib/navigation';

const ICON_BY_KEY: Record<NavIconKey, typeof MessageSquare> = {
  chat: MessageSquare,
  apps: LayoutGrid,
  hub: Boxes,
  media: Wand2,
  projects: FolderGit2,
  agents: Bot,
  pantry: Boxes,
  dashboard: Boxes,
  programs: AppWindow,
  settings: Settings,
};

/**
 * Navigazione mobile a fondo schermo (OL-14 + OL-15):
 * Chat, Studio, Progetti, Agenti, App — stesso ordine del desktop.
 */
export function BottomNav({
  activeTab,
  setActiveTab,
  agentUnreadCount = 0,
  chatUnreadCount = 0,
  proAvailable = true,
}: {
  activeTab: AppTab;
  setActiveTab: (tab: AppTab) => void;
  agentUnreadCount?: number;
  chatUnreadCount?: number;
  proAvailable?: boolean;
}) {
  const { t } = useI18n();
  const entries = proAvailable
    ? BOTTOM_NAV_ENTRIES
    : [
        { id: 'chat' as AppTab, labelKey: 'navChat' as const, iconKey: 'chat' as NavIconKey },
        { id: 'hub' as AppTab, labelKey: 'navModels' as const, iconKey: 'hub' as NavIconKey },
        { id: 'settings' as AppTab, labelKey: 'navSettings' as const, iconKey: 'settings' as NavIconKey },
      ];
  return (
    <nav
      className="md:hidden fixed bottom-0 inset-x-0 z-40 bg-white/95 backdrop-blur-md border-t border-[#ECE9E2]"
      style={{ paddingBottom: 'env(safe-area-inset-bottom, 0px)' }}
      aria-label="Navigazione principale"
    >
      <div className="flex items-stretch justify-around min-h-[56px]">
        {entries.map(({ id, labelKey, iconKey }) => {
          const Icon = ICON_BY_KEY[iconKey];
          const active = isBottomNavActive(id, activeTab);
          const hasBadge =
            (id === 'agents' && agentUnreadCount > 0) ||
            (id === 'chat' && chatUnreadCount > 0);
          return (
            <button
              key={id}
              type="button"
              onClick={() => setActiveTab(id)}
              className={`flex flex-col items-center justify-center gap-0.5 flex-1 min-w-0 min-h-[44px] py-1 cursor-pointer transition-colors ${
                active ? 'text-[var(--ol-accent)] font-semibold' : 'text-zinc-500'
              }`}
              aria-current={active ? 'page' : undefined}
            >
              <span
                className={`relative px-3 py-0.5 rounded-full transition-colors ${
                  active ? 'ol-nav-active' : ''
                }`}
              >
                <Icon className="h-[18px] w-[18px]" />
                {hasBadge && (
                  <span
                    className="absolute top-0 right-1.5 h-2 w-2 rounded-full bg-emerald-500 ring-2 ring-white"
                    aria-label="Messaggi non letti"
                  />
                )}
              </span>
              <span className="text-[11px] font-medium truncate max-w-full px-1">{t(labelKey)}</span>
            </button>
          );
        })}
      </div>
    </nav>
  );
}
