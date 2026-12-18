import { useEffect, useState } from 'react';
import { createPortal } from 'react-dom';
import { HelpCircle, X } from 'lucide-react';
import { useI18n } from '../lib/i18n';

interface HelpPopoverProps {
  title: string;
  summary: string;
  steps?: string[];
  example?: string;
  note?: string;
  label?: string;
}

/**
 * Bottone contestuale "? Come funziona" che apre una mini-guida leggibile
 * su qualsiasi funzione avanzata (Agente CLI, MCP, Plugin/Skills, Memoria v2,
 * Server Locale API, Supervisione /loop, Salute & Fitness).
 */
export function HelpPopover({ title, summary, steps = [], example, note, label }: HelpPopoverProps) {
  const { L } = useI18n();
  const btnLabel = label ?? L('Come funziona', 'How it works');
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setOpen(false);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open]);

  return (
    <>
      <button
        type="button"
        onClick={e => {
          e.stopPropagation();
          setOpen(true);
        }}
        className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-[#F3F1EA] hover:bg-[#ECE9E2] border border-[#ECE9E2] text-[10.5px] font-medium text-zinc-700 transition-colors cursor-pointer shrink-0"
        title={`Guida: ${title}`}
      >
        <HelpCircle className="h-3 w-3 text-[var(--ol-accent)] shrink-0" />
        <span>{btnLabel}</span>
      </button>

      {open &&
        createPortal(
          <div className="fixed inset-0 z-[120] flex items-center justify-center p-4" role="dialog" aria-modal="true" aria-label={title}>
            <div className="absolute inset-0 bg-black/45 backdrop-blur-[2px]" onClick={() => setOpen(false)} aria-hidden="true" />
            <div className="relative z-10 w-full max-w-lg rounded-3xl border border-[#ECE9E2] bg-white shadow-2xl p-5 space-y-3.5 max-h-[85vh] overflow-y-auto">
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-center gap-2 min-w-0">
                  <span className="inline-flex h-8 w-8 items-center justify-center rounded-xl bg-[#F3F1EA] text-[var(--ol-accent)] shrink-0">
                    <HelpCircle className="h-4 w-4" />
                  </span>
                  <h3 className="text-sm font-semibold text-zinc-900">{title}</h3>
                </div>
                <button
                  type="button"
                  onClick={() => setOpen(false)}
                  className="p-1.5 rounded-full hover:bg-[#F3F1EA] text-zinc-500 cursor-pointer shrink-0"
                  aria-label="Chiudi guida"
                >
                  <X className="h-4 w-4" />
                </button>
              </div>

              <p className="text-xs leading-relaxed text-zinc-700">{summary}</p>

              {steps.length > 0 && (
                <div className="rounded-2xl bg-[#FBFAF7] border border-[#ECE9E2] p-3.5 space-y-2">
                  <div className="text-[11px] font-semibold uppercase tracking-wide text-zinc-500">{L('Come impostarlo', 'How to set it up')}</div>
                  <ol className="space-y-1.5 list-decimal list-inside text-xs text-zinc-700 leading-relaxed">
                    {steps.map((s, idx) => (
                      <li key={idx}>{s}</li>
                    ))}
                  </ol>
                </div>
              )}

              {example && (
                <div className="space-y-1">
                  <div className="text-[11px] font-semibold uppercase tracking-wide text-zinc-500">Esempio</div>
                  <pre className="rounded-xl bg-[#F3F1EA] border border-[#ECE9E2] px-3 py-2 text-[11px] font-mono text-zinc-800 whitespace-pre-wrap break-all">
                    {example}
                  </pre>
                </div>
              )}

              {note && (
                <p className="text-[11px] text-zinc-500 leading-relaxed border-t border-[#F3F1EA] pt-2.5">{note}</p>
              )}

              <div className="flex justify-end pt-1">
                <button
                  type="button"
                  onClick={() => setOpen(false)}
                  className="px-4 py-1.5 rounded-full ol-btn-primary text-xs font-semibold cursor-pointer"
                >
                  Ho capito
                </button>
              </div>
            </div>
          </div>,
          document.body,
        )}
    </>
  );
}
