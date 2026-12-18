import { useState } from 'react';
import { Check, ChevronDown, ChevronUp, Circle, Loader2, X } from 'lucide-react';
import type { PlanStepItem } from '../types';

interface TaskPlanCardProps {
  steps: PlanStepItem[];
  isStreaming?: boolean;
  durationS?: number | null;
}

/**
 * Scheda "stile Strata" per i task dell'agente: stage corrente, barra di
 * avanzamento e checklist numerata, comprimibile. Resta visibile anche a
 * risposta conclusa (i passi vengono salvati sul messaggio).
 */
export function TaskPlanCard({ steps, isStreaming = false, durationS }: TaskPlanCardProps) {
  const [expanded, setExpanded] = useState(true);
  if (!steps || steps.length === 0) return null;

  const total = steps.length;
  const doneCount = steps.filter(s => s.status === 'done').length;
  const failed = steps.some(s => s.status === 'failed');
  const allDone = doneCount === total;

  let activeIdx = steps.findIndex(s => s.status === 'in_progress');
  if (activeIdx < 0) activeIdx = steps.findIndex(s => s.status !== 'done' && s.status !== 'failed');
  if (activeIdx < 0) activeIdx = total - 1;

  const stageNumber = allDone ? total : activeIdx + 1;
  const stageTitle = allDone
    ? 'Tutti i task completati'
    : steps[activeIdx]?.title || 'Pianificazione in corso';

  const progressPct = allDone
    ? 100
    : Math.min(99, Math.round(((doneCount + (isStreaming ? 0.35 : 0)) / total) * 100));

  const durationLabel =
    typeof durationS === 'number' && Number.isFinite(durationS)
      ? `${Math.max(1, Math.round(durationS))}s`
      : '';

  return (
    <div className="mb-3 rounded-2xl bg-white border border-[#E7E3DA] shadow-[0_1px_2px_rgba(15,23,42,0.04)] overflow-hidden text-xs">
      <button
        type="button"
        onClick={() => setExpanded(v => !v)}
        className="w-full flex items-center gap-2.5 px-3.5 py-2.5 text-left hover:bg-[#FBFAF7]/80 transition-colors cursor-pointer"
        title={expanded ? 'Comprimi elenco task' : 'Mostra elenco task'}
      >
        {allDone ? (
          <span className="h-2.5 w-2.5 rounded-full bg-emerald-500 shrink-0" />
        ) : failed ? (
          <span className="h-2.5 w-2.5 rounded-full bg-red-500 shrink-0" />
        ) : (
          <span className="h-2.5 w-2.5 rounded-full bg-emerald-500 shrink-0 animate-pulse" />
        )}
        <span className="font-semibold text-[12.5px] text-zinc-900 whitespace-nowrap">
          Stage {stageNumber} of {total}
        </span>
        <span className="text-[12.5px] font-semibold text-zinc-900 truncate min-w-0 flex-1">
          {stageTitle}
        </span>
        <span className="flex items-center gap-1.5 shrink-0 text-[11px] font-mono text-zinc-500">
          {durationLabel && <span>{durationLabel}</span>}
          {expanded ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
        </span>
      </button>

      <div className="h-1 w-full bg-[#E8E5DE]">
        <div
          className={`h-full transition-[width] duration-500 ease-out ${
            failed ? 'bg-red-500' : 'bg-emerald-500'
          }`}
          style={{ width: `${progressPct}%` }}
        />
      </div>

      {expanded && (
        <ol className="px-3.5 py-3 space-y-2.5">
          {steps.map((step, idx) => {
            const isCurrent = !allDone && idx === activeIdx;
            const isDone = step.status === 'done';
            const isFailed = step.status === 'failed';
            return (
              <li key={`${step.title}-${idx}`} className="flex items-start gap-2.5 text-[12px] leading-snug">
                <span className="mt-0.5 h-4 w-4 shrink-0 inline-flex items-center justify-center">
                  {isDone ? (
                    <Check className="h-3.5 w-3.5 text-emerald-600" strokeWidth={2.5} />
                  ) : isFailed ? (
                    <X className="h-3.5 w-3.5 text-red-600" strokeWidth={2.5} />
                  ) : isCurrent && isStreaming ? (
                    <Loader2 className="h-3.5 w-3.5 text-emerald-600 animate-spin" />
                  ) : isCurrent ? (
                    <span className="h-2 w-2 rounded-full bg-emerald-500 ring-4 ring-emerald-500/15" />
                  ) : (
                    <Circle className="h-3 w-3 text-zinc-300" />
                  )}
                </span>
                <span
                  className={`min-w-0 break-words ${
                    isCurrent
                      ? 'font-semibold text-zinc-900'
                      : isDone
                        ? 'text-zinc-700'
                        : isFailed
                          ? 'text-red-700'
                          : 'text-zinc-400'
                  }`}
                >
                  <span className="mr-1 tabular-nums">{idx + 1}.</span>
                  {step.title}
                </span>
              </li>
            );
          })}
        </ol>
      )}
    </div>
  );
}
