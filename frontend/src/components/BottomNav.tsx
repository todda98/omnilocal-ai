import { Bot, FolderGit2, MessageSquare, Settings, Wand2 } from 'lucide-react';

type Tab = 'chat' | 'media' | 'projects' | 'agents' | 'settings';

const TABS: { id: Tab; label: string; Icon: typeof MessageSquare }[] = [
  { id: 'chat', label: 'Chat', Icon: MessageSquare },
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
  activeTab: Tab;
  setActiveTab: (tab: Tab) => void;
}) {
  return (
    <nav
      className="md:hidden fixed bottom-0 inset-x-0 z-40 bg-white/95 backdrop-blur-md border-t border-[#E2DDD4]"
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
                active ? 'text-emerald-700' : 'text-zinc-500'
              }`}
              aria-current={active ? 'page' : undefined}
            >
              <span
                className={`px-3 py-0.5 rounded-full transition-colors ${
                  active ? 'bg-emerald-600/12' : ''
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