import { Bot, Boxes, FolderGit2, MessageSquare, Settings, Wand2 } from 'lucide-react';
import type { AppTab } from '../types';

const TABS: { id: AppTab; label: string; Icon: typeof MessageSquare }[] = [
  { id: 'chat', label: 'Chat', Icon: MessageSquare },
  { id: 'hub', label: 'Hub', Icon: Boxes },
  { id: 'media', label: 'Media', Icon: Wand2 },
  { id: 'projects', label: 'Workspace', Icon: FolderGit2 },
  { id: 'agents', label: 'Agenti', Icon: Bot },
  { id: 'settings', label: 'Altro', Icon: Settings },
];

/**
 * Fase 4: navigazione mobile a fondo schermo (solo < md). Su desktop resta
 * sidebar + header. Rispetta la safe area iOS/Android.
 */
export function BottomNav({
  activeTab,
  setActiveTab,
}: {
  activeTab: AppTab;
  setActiveTab: (tab: AppTab) => void;
}) {
  return (
    <nav
      className="md:hidden fixed bottom-0 inset-x-0 z-40 bg-white/95 backdrop-blur-md border-t border-[#ECE9E2]"
      style={{ paddingBottom: 'env(safe-area-inset-bottom, 0px)' }}
      aria-label="Navigazione principale"
    >
      <div className="flex items-stretch justify-around h-14">
        {TABS.map(({ id, label, Icon }) => {
          const active = activeTab === id;
          return (
            <button
              key={id}
              type="button"
              onClick={() => setActiveTab(id)}
              className={`flex flex-col items-center justify-center gap-0.5 flex-1 min-w-0 cursor-pointer transition-colors ${
                active ? 'text-zinc-900' : 'text-zinc-500'
              }`}
              aria-current={active ? 'page' : undefined}
            >
              <span
                className={`px-3 py-0.5 rounded-full transition-colors ${
                  active ? 'bg-[#F1EFE9]' : ''
                }`}
              >
                <Icon className="h-[18px] w-[18px]" />
              </span>
              <span className="text-[10px] font-medium truncate max-w-full px-1">{label}</span>
            </button>
          );
        })}
      </div>
    </nav>
  );
}