import { AppWindow, Bot, Boxes, FolderGit2, LayoutGrid, Lock, MessageSquare, Settings, Wand2 } from 'lucide-react';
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
  return (
    <nav
      className="md:hidden fixed bottom-0 inset-x-0 z-40 bg-white/95 backdrop-blur-md border-t border-[#ECE9E2]"
      style={{ paddingBottom: 'env(safe-area-inset-bottom, 0px)' }}
      aria-label="Navigazione principale"
    >
      <div className="flex items-stretch justify-around min-h-[56px]">
        {BOTTOM_NAV_ENTRIES.map(({ id, labelKey, iconKey }) => {
          const Icon = ICON_BY_KEY[iconKey];
          const active = isBottomNavActive(id, activeTab);
          const isProLocked = !proAvailable && id !== 'chat';
          const hasBadge =
            !isProLocked &&
            ((id === 'agents' && agentUnreadCount > 0) ||
              (id === 'chat' && chatUnreadCount > 0));
          return (
            <button
              key={id}
              type="button"
              onClick={() => setActiveTab(id)}
              className={`flex flex-col items-center justify-center gap-0.5 flex-1 min-w-0 min-h-[44px] py-1 cursor-pointer transition-colors ${
                active ? 'text-[var(--ol-accent)] font-semibold' : 'text-zinc-500'
              } ${isProLocked ? 'opacity-70' : ''}`}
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
                {isProLocked && (
                  <span
                    className="absolute -top-0.5 right-0.5 inline-flex items-center justify-center rounded-full bg-amber-100 border border-amber-300 text-amber-800 p-[2px]"
                    aria-label="OmniLocal Pro"
                  >
                    <Lock className="h-2 w-2" />
                  </span>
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
