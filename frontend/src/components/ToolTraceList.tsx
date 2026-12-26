import React from 'react';
import { AlertCircle, CheckCircle2, ChevronDown, ChevronRight, Eye, RefreshCw, Terminal } from 'lucide-react';
import type { ToolEvent } from '../types';
import { appendApiTokenQuery } from '../lib/token';

interface ToolTraceListProps {
  events: ToolEvent[] | undefined;
  prefix: string;
  expandedTools: Record<string, boolean>;
  setExpandedTools: React.Dispatch<React.SetStateAction<Record<string, boolean>>>;
  getApi?: (path: string) => string;
  onPreviewPath?: (path: string) => void;
}

function extractPreviewMetadata(ev: ToolEvent): { openPath: string | null; screenshotUrl: string | null; screenshotPath: string | null } {
  const args = ev.arguments || {};
  let openPath: string | null = null;
  if (['write_file', 'edit_file', 'read_file'].includes(ev.name) && typeof args.path === 'string' && args.path.trim()) {
    openPath = args.path.trim();
  } else if (ev.name === 'browser_inspect' && typeof args.target === 'string' && !/^https?:\/\//i.test(args.target.trim())) {
    openPath = args.target.trim();
  }

  let screenshotUrl: string | null = null;
  let screenshotPath: string | null = null;
  if (ev.result_preview && ev.result_preview.includes('screenshot_')) {
    const pm = ev.result_preview.match(/"screenshot_path":\s*"([^"]+)"/);
    const um = ev.result_preview.match(/"screenshot_url":\s*"([^"]+)"/);
    if (pm) screenshotPath = pm[1];
    if (um) screenshotUrl = um[1];
    if (!openPath && screenshotPath) openPath = screenshotPath;
  }
  return { openPath, screenshotUrl, screenshotPath };
}

export function ToolTraceList({
  events,
  prefix,
  expandedTools,
  setExpandedTools,
  getApi,
  onPreviewPath,
}: ToolTraceListProps) {
  if (!events || events.length === 0) return null;
  const resolveUrl = (p: string) => appendApiTokenQuery(getApi ? getApi(p) : p);

  return (
    <div className="mb-3 space-y-1.5">
      {events.map((ev, idx) => {
        const key = `${prefix}-${ev.id || idx}`;
        const isOpen = !!expandedTools[key];
        const isRunning = ev.status === 'running';
        const isOk = ev.status === 'error' || ev.ok === false ? false : true;
        const argsObj = ev.arguments || {};
        const previewArg =
          argsObj.command || argsObj.path || argsObj.target || argsObj.pattern || argsObj.query || '';
        const shortArg =
          typeof previewArg === 'string' && previewArg.length > 52
            ? previewArg.slice(0, 52) + '...'
            : String(previewArg || '');
        const { openPath, screenshotUrl, screenshotPath } = extractPreviewMetadata(ev);

        return (
          <div
            key={key}
            className="rounded-xl bg-white border border-[#ECE9E2] shadow-2xs overflow-hidden text-xs"
          >
            <div className="flex items-center justify-between w-full px-3 py-1.5 hover:bg-[#F3F1EA]/70 transition-colors gap-2">
              <button
                type="button"
                onClick={() => setExpandedTools(prev => ({ ...prev, [key]: !prev[key] }))}
                className="flex items-center gap-2 min-w-0 flex-1 text-left cursor-pointer"
              >
                {isRunning ? (
                  <RefreshCw className="h-3.5 w-3.5 animate-spin text-emerald-600 shrink-0" />
                ) : isOk ? (
                  <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 shrink-0" />
                ) : (
                  <AlertCircle className="h-3.5 w-3.5 text-red-600 shrink-0" />
                )}
                <Terminal className="h-3 w-3 text-blue-600 shrink-0" />
                <span className="font-mono font-semibold text-[11px] text-zinc-900 shrink-0">
                  {ev.name}
                </span>
                {shortArg && (
                  <span className="font-mono text-[10px] text-zinc-500 truncate">
                    {shortArg}
                  </span>
                )}
              </button>

              <div className="flex items-center gap-1.5 shrink-0 text-[10px] text-zinc-500 font-mono">
                {!isRunning && isOk && openPath && onPreviewPath && (
                  <button
                    type="button"
                    onClick={() => onPreviewPath(openPath)}
                    className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 border border-blue-200 hover:bg-blue-100 font-sans font-semibold text-[10px] cursor-pointer"
                    title={`Apri anteprima: ${openPath}`}
                  >
                    <Eye className="h-2.5 w-2.5" />
                    <span>Apri</span>
                  </button>
                )}
                {typeof ev.duration_ms === 'number' && <span>{ev.duration_ms}ms</span>}
                <button
                  type="button"
                  onClick={() => setExpandedTools(prev => ({ ...prev, [key]: !prev[key] }))}
                  className="cursor-pointer p-0.5"
                >
                  {isOpen ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
                </button>
              </div>
            </div>

            {screenshotUrl && (
              <div className="px-3 pb-2.5 pt-1 border-t border-[#F3F1EA] bg-[#FFFFFF]">
                <button
                  type="button"
                  onClick={() => onPreviewPath && onPreviewPath(screenshotPath || screenshotUrl)}
                  className="block rounded-xl overflow-hidden border border-[#ECE9E2] hover:border-blue-400 transition-colors cursor-pointer bg-white"
                  title="Clicca per ingrandire screenshot"
                >
                  <img
                    src={resolveUrl(screenshotUrl)}
                    alt="Screenshot browser"
                    className="max-h-44 w-auto object-contain"
                  />
                </button>
              </div>
            )}

            {isOpen && (
              <div className="px-3 py-2 border-t border-[#ECE9E2] bg-[#FBFAF7] space-y-1.5">
                {Object.keys(argsObj).length > 0 && (
                  <pre className="text-[10px] text-blue-700 font-mono whitespace-pre-wrap break-all">
                    {JSON.stringify(argsObj, null, 2)}
                  </pre>
                )}
                {ev.result_preview && (
                  <pre className="text-[10px] text-zinc-700 font-mono whitespace-pre-wrap break-words max-h-56 overflow-y-auto border-t border-[#ECE9E2] pt-1.5">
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
