import React from 'react';
import { AlertCircle, CheckCircle2, ChevronDown, ChevronRight, RefreshCw, Terminal } from 'lucide-react';
import type { ToolEvent } from '../types';

interface ToolTraceListProps {
  events: ToolEvent[] | undefined;
  prefix: string;
  expandedTools: Record<string, boolean>;
  setExpandedTools: React.Dispatch<React.SetStateAction<Record<string, boolean>>>;
}

export function ToolTraceList({ events, prefix, expandedTools, setExpandedTools }: ToolTraceListProps) {
  if (!events || events.length === 0) return null;
  return (
    <div className="mb-3 space-y-1.5">
      {events.map((ev, idx) => {
        const key = `${prefix}-${ev.id || idx}`;
        const isOpen = !!expandedTools[key];
        const isRunning = ev.status === 'running';
        const isOk = ev.status === 'error' || ev.ok === false ? false : true;
        const argsObj = ev.arguments || {};
        const previewArg =
          argsObj.command || argsObj.path || argsObj.pattern || argsObj.query || '';
        const shortArg =
          typeof previewArg === 'string' && previewArg.length > 52
            ? previewArg.slice(0, 52) + '...'
            : String(previewArg || '');

        return (
          <div
            key={key}
            className="rounded-xl bg-zinc-950/85 border border-zinc-800/90 overflow-hidden text-xs"
          >
            <button
              type="button"
              onClick={() => setExpandedTools(prev => ({ ...prev, [key]: !prev[key] }))}
              className="flex items-center justify-between w-full px-3 py-1.5 text-left hover:bg-zinc-900/60 transition-colors gap-2"
            >
              <span className="flex items-center gap-2 min-w-0">
                {isRunning ? (
                  <RefreshCw className="h-3.5 w-3.5 animate-spin text-emerald-400 shrink-0" />
                ) : isOk ? (
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400 shrink-0" />
                ) : (
                  <AlertCircle className="h-3.5 w-3.5 text-red-400 shrink-0" />
                )}
                <Terminal className="h-3 w-3 text-purple-400 shrink-0" />
                <span className="font-mono font-semibold text-[11px] text-zinc-200 shrink-0">
                  {ev.name}
                </span>
                {shortArg && (
                  <span className="font-mono text-[10px] text-zinc-400 truncate">
                    {shortArg}
                  </span>
                )}
              </span>
              <span className="flex items-center gap-1.5 shrink-0 text-[10px] text-zinc-500 font-mono">
                {typeof ev.duration_ms === 'number' && <span>{ev.duration_ms}ms</span>}
                {isOpen ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
              </span>
            </button>
            {isOpen && (
              <div className="px-3 py-2 border-t border-zinc-800/60 bg-black/40 space-y-1.5">
                {Object.keys(argsObj).length > 0 && (
                  <pre className="text-[10px] text-purple-300/90 font-mono whitespace-pre-wrap break-all">
                    {JSON.stringify(argsObj, null, 2)}
                  </pre>
                )}
                {ev.result_preview && (
                  <pre className="text-[10px] text-zinc-300 font-mono whitespace-pre-wrap break-words max-h-56 overflow-y-auto border-t border-zinc-800/50 pt-1.5">
                    {ev.result_preview}
                  </pre>
                )}
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
