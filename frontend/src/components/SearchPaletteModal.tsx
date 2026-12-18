import { useEffect, useMemo, useRef, useState } from 'react';
import { Compass, FolderGit2, MessageSquare, Search, X } from 'lucide-react';
import type { Conversation, ProjectItem } from '../types';
import { buildSearchIndex, filterSearchResults, type SearchPaletteItem } from '../lib/searchPalette';

interface SearchPaletteModalProps {
  open: boolean;
  onClose: () => void;
  conversations: Conversation[];
  projects: ProjectItem[];
  onSelectResult: (item: SearchPaletteItem) => void | Promise<void>;
}

const KIND_LABELS: Record<SearchPaletteItem['kind'], string> = {
  destination: 'Destinazione',
  chat: 'Chat recente',
  project: 'Progetto',
};

/**
 * Palette di ricerca rapida Ctrl/Cmd+K (OL-17):
 * - Cerca destinazioni, chat recenti e progetti (nessun dato finanziario)
 * - Navigazione da tastiera ↑/↓/Invio/Esc
 * - Ripristina il focus sull'elemento precedente alla chiusura con Esc/X
 */
export function SearchPaletteModal({
  open,
  onClose,
  conversations,
  projects,
  onSelectResult,
}: SearchPaletteModalProps) {
  const [query, setQuery] = useState('');
  const [activeIdx, setActiveIdx] = useState(0);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);
  const navigatedAwayRef = useRef(false);

  const index = useMemo(
    () => buildSearchIndex({ conversations, projects }),
    [conversations, projects],
  );
  const results = useMemo(() => filterSearchResults(index, query), [index, query]);
  const boundedIdx = results.length > 0 ? Math.min(activeIdx, results.length - 1) : -1;

  useEffect(() => {
    if (!open) return;
    navigatedAwayRef.current = false;
    previousFocusRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const t = window.setTimeout(() => {
      setQuery('');
      setActiveIdx(0);
      inputRef.current?.focus();
    }, 0);
    return () => {
      window.clearTimeout(t);
      if (!navigatedAwayRef.current) {
        previousFocusRef.current?.focus?.();
      }
    };
  }, [open]);

  if (!open) return null;

  const handleCloseOnly = () => {
    navigatedAwayRef.current = false;
    onClose();
  };

  const handlePick = (item: SearchPaletteItem) => {
    navigatedAwayRef.current = true;
    onClose();
    void onSelectResult(item);
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Escape') {
      e.preventDefault();
      handleCloseOnly();
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      if (results.length > 0) setActiveIdx(i => (i + 1) % results.length);
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      if (results.length > 0) setActiveIdx(i => (i - 1 + results.length) % results.length);
    } else if (e.key === 'Enter' && boundedIdx >= 0 && results[boundedIdx]) {
      e.preventDefault();
      handlePick(results[boundedIdx]);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center p-3 sm:p-6 pt-[8vh] sm:pt-[12vh]"
      role="dialog"
      aria-modal="true"
      aria-label="Ricerca rapida"
      onKeyDown={handleKeyDown}
    >
      <div className="fixed inset-0 bg-black/45 backdrop-blur-[1px]" onClick={handleCloseOnly} aria-hidden="true" />
      <div className="relative w-full max-w-xl rounded-2xl border border-[#ECE9E2] bg-white shadow-2xl overflow-hidden flex flex-col max-h-[75dvh]">
        <div className="flex items-center gap-2.5 px-3.5 py-2.5 border-b border-[#ECE9E2]">
          <Search className="h-4 w-4 text-zinc-500 shrink-0" aria-hidden="true" />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={e => {
              setQuery(e.target.value);
              setActiveIdx(0);
            }}
            placeholder="Vai a schermata, chat recente o progetto..."
            aria-label="Cerca destinazioni, chat recenti e progetti"
            aria-activedescendant={boundedIdx >= 0 && results[boundedIdx] ? `ol-sp-opt-${results[boundedIdx].id}` : undefined}
            className="flex-1 min-w-0 bg-transparent border-0 text-sm text-zinc-900 placeholder-zinc-400 outline-none"
          />
          <button
            type="button"
            onClick={handleCloseOnly}
            aria-label="Chiudi ricerca rapida"
            className="min-h-[36px] min-w-[36px] inline-flex items-center justify-center rounded-full text-zinc-500 hover:bg-[#F3F1EA] hover:text-zinc-900 cursor-pointer shrink-0"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div role="listbox" aria-label="Risultati ricerca" className="overflow-y-auto p-1.5 space-y-0.5">
          {results.length === 0 ? (
            <div className="px-4 py-8 text-center text-xs text-zinc-500">
              Nessuna corrispondenza per &quot;{query}&quot; tra destinazioni, chat e progetti.
            </div>
          ) : (
            results.map((item, idx) => {
              const active = idx === boundedIdx;
              const Icon =
                item.kind === 'destination'
                  ? Compass
                  : item.kind === 'project'
                    ? FolderGit2
                    : MessageSquare;
              return (
                <button
                  key={item.id}
                  id={`ol-sp-opt-${item.id}`}
                  type="button"
                  role="option"
                  aria-selected={active}
                  onMouseEnter={() => setActiveIdx(idx)}
                  onClick={() => handlePick(item)}
                  className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-xl text-left transition-colors cursor-pointer ${
                    active ? 'bg-[#F3F1EA] text-zinc-900' : 'text-zinc-800 hover:bg-[#FBFAF7]'
                  }`}
                >
                  <span className="h-8 w-8 rounded-lg border border-[#ECE9E2] bg-white inline-flex items-center justify-center text-zinc-600 shrink-0">
                    <Icon className="h-4 w-4" aria-hidden="true" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="text-[13px] font-medium text-zinc-900 truncate">{item.label}</div>
                    <div className="text-[11px] text-zinc-500 truncate">{item.subtitle}</div>
                  </div>
                  <span className="text-[10px] font-medium px-2 py-0.5 rounded-full border border-[#ECE9E2] bg-white text-zinc-600 shrink-0">
                    {KIND_LABELS[item.kind]}
                  </span>
                </button>
              );
            })
          )}
        </div>

        <div className="px-3.5 py-2 border-t border-[#ECE9E2] bg-[#FBFAF7] flex items-center justify-between gap-2 text-[11px] text-zinc-500">
          <span>Destinazioni · Chat · Progetti</span>
          <span className="hidden sm:inline font-mono">↑↓ scorri · Invio apri · Esc chiudi</span>
        </div>
      </div>
    </div>
  );
}
