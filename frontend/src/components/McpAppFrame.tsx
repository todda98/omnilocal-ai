import { useEffect, useRef, useState } from 'react';
import { AppWindow, AlertCircle, Loader2, Maximize2, Minimize2, RefreshCw } from 'lucide-react';
import type { McpAppMeta } from '../types';
import { useI18n } from '../lib/i18n';

interface Props {
  app: McpAppMeta;
  getApi: (path: string) => string;
  inline?: boolean;
  onSendMessage?: (text: string) => void;
}

/**
 * Renderer sandboxato per MCP Apps (standard aperto SEP-1865: ui:// + JSON-RPC postMessage).
 * L'iframe gira con `sandbox="allow-scripts allow-forms"` (senza allow-same-origin),
 * isolato dal DOM e dai token di OmniLocal, e comunica solo via bridge controllato.
 */
export function McpAppFrame({ app, getApi, inline = true, onSendMessage }: Props) {
  const { L } = useI18n();
  const iframeRef = useRef<HTMLIFrameElement | null>(null);
  const [html, setHtml] = useState<string>('');
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string | null>(null);
  const [heightPx, setHeightPx] = useState<number>(inline ? 340 : 620);
  const [expanded, setExpanded] = useState<boolean>(false);

  const loadResource = async () => {
    setLoading(true);
    setError(null);
    try {
      const qs = new URLSearchParams({
        server_id: app.server_id,
        resource_uri: app.resource_uri,
      });
      const res = await fetch(getApi(`/api/integrations/mcp/apps/resource?${qs.toString()}`));
      const json = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(json.detail || L(`Errore HTTP ${res.status}`, `HTTP error ${res.status}`));
      }
      setHtml(String(json.html || ''));
    } catch (e: any) {
      setError(e?.message || L('Impossibile caricare la MCP App.', 'Unable to load MCP App.'));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadResource();
  }, [app.server_id, app.resource_uri, getApi]);

  useEffect(() => {
    const onMessage = async (event: MessageEvent) => {
      const frameWin = iframeRef.current?.contentWindow;
      if (!frameWin || event.source !== frameWin) return;
      const msg = event.data;
      if (!msg || typeof msg !== 'object' || msg.jsonrpc !== '2.0') return;

      const reply = (id: any, result?: any, err?: { code: number; message: string }) => {
        if (id === undefined || id === null) return;
        const payload = err
          ? { jsonrpc: '2.0', id, error: err }
          : { jsonrpc: '2.0', id, result: result ?? {} };
        try {
          frameWin.postMessage(payload, '*');
        } catch {
          // ignore closed frame
        }
      };

      const method = String(msg.method || '');
      const isDark = document.documentElement.classList.contains('dark');

      if (method === 'ui/initialize') {
        reply(msg.id, {
          protocolVersion: '2026-01-26',
          hostInfo: { name: 'Omniko', version: '3.2.0' },
          hostCapabilities: {
            serverTools: true,
            openLinks: true,
            message: Boolean(onSendMessage),
          },
          hostContext: {
            theme: isDark ? 'dark' : 'light',
            displayMode: inline ? 'inline' : 'fullscreen',
            containerDimensions: { maxHeight: inline ? 800 : 2000 },
          },
        });
        return;
      }

      if (method === 'ui/notifications/initialized') {
        // Invia input e risultato iniziali del tool (SEP-1865 lifecycle)
        try {
          frameWin.postMessage(
            {
              jsonrpc: '2.0',
              method: 'ui/notifications/tool-input',
              params: { arguments: app.arguments || {} },
            },
            '*',
          );
          if (app.result_text) {
            frameWin.postMessage(
              {
                jsonrpc: '2.0',
                method: 'ui/notifications/tool-result',
                params: {
                  content: [{ type: 'text', text: app.result_text }],
                },
              },
              '*',
            );
          }
        } catch {
          // ignore
        }
        return;
      }

      if (method === 'ui/notifications/size-changed' || method === 'ui/size-changed') {
        const nextH = Number(msg.params?.height || 0);
        if (nextH >= 120 && inline) {
          setHeightPx(Math.min(800, Math.max(160, Math.round(nextH))));
        }
        return;
      }

      if (method === 'ui/open-link') {
        const rawUrl = String(msg.params?.url || '').trim();
        if (/^https?:\/\//i.test(rawUrl)) {
          window.open(rawUrl, '_blank', 'noopener,noreferrer');
          reply(msg.id, { ok: true });
        } else {
          reply(msg.id, undefined, { code: -32602, message: L('Solo URL http/https consentiti.', 'Only http/https URLs allowed.') });
        }
        return;
      }

      if (method === 'ui/message') {
        const text = String(msg.params?.content?.[0]?.text || msg.params?.text || '').trim();
        if (text && onSendMessage) {
          onSendMessage(text);
          reply(msg.id, { ok: true });
        } else {
          reply(msg.id, undefined, { code: -32601, message: L('Messaggi non disponibili in questa vista.', 'Messages unavailable in this view.') });
        }
        return;
      }

      if (method === 'tools/call') {
        const toolName = String(msg.params?.name || '').trim();
        const toolArgs = (msg.params?.arguments && typeof msg.params.arguments === 'object') ? msg.params.arguments : {};
        try {
          const r = await fetch(getApi('/api/integrations/mcp/apps/call'), {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
              server_id: app.server_id,
              tool_name: toolName,
              arguments: toolArgs,
            }),
          });
          const data = await r.json().catch(() => ({}));
          if (!r.ok) {
            reply(msg.id, undefined, { code: -32000, message: data.detail || `HTTP ${r.status}` });
            return;
          }
          reply(msg.id, {
            content: data.content || [],
            structuredContent: data.structuredContent,
            isError: Boolean(data.isError),
          });
        } catch (e: any) {
          reply(msg.id, undefined, { code: -32000, message: e?.message || L('Errore chiamata tool MCP', 'MCP tool call error') });
        }
        return;
      }

      if (msg.id !== undefined) {
        reply(msg.id, undefined, { code: -32601, message: L(`Metodo non supportato: ${method}`, `Unsupported method: ${method}`) });
      }
    };

    window.addEventListener('message', onMessage);
    return () => window.removeEventListener('message', onMessage);
  }, [app.server_id, app.arguments, app.result_text, getApi, inline, onSendMessage]);

  return (
    <div className="rounded-2xl border border-[#ECE9E2] bg-white overflow-hidden shadow-[0_1px_3px_rgba(16,16,16,0.06)] my-2">
      <div className="px-3.5 py-2 bg-[#F3F1EA] border-b border-[#ECE9E2] flex items-center justify-between gap-2 text-xs">
        <div className="flex items-center gap-2 min-w-0">
          <AppWindow className="h-3.5 w-3.5 text-[var(--ol-accent)] shrink-0" />
          <span className="font-semibold text-zinc-900 truncate">{app.title || app.tool_name}</span>
          <span className="text-[10px] font-mono text-zinc-500 truncate hidden sm:inline">
            {app.server_name} · {app.resource_uri}
          </span>
        </div>
        <div className="flex items-center gap-1 shrink-0">
          <button
            type="button"
            onClick={() => void loadResource()}
            className="p-1 rounded-lg hover:bg-white text-zinc-500 cursor-pointer"
            title={L('Ricarica MCP App', 'Reload MCP App')}
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
          </button>
          {inline && (
            <button
              type="button"
              onClick={() => setExpanded(e => !e)}
              className="p-1 rounded-lg hover:bg-white text-zinc-500 cursor-pointer"
              title={expanded ? L('Riduci altezza', 'Collapse') : L('Espandi', 'Expand')}
            >
              {expanded ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
            </button>
          )}
        </div>
      </div>

      {loading ? (
        <div className="p-6 flex items-center justify-center gap-2 text-xs text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" />
          {L('Caricamento MCP App sandboxata...', 'Loading sandboxed MCP App...')}
        </div>
      ) : error ? (
        <div className="p-4 flex items-center gap-2 text-xs text-red-700 bg-red-50/70">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      ) : (
        <iframe
          ref={iframeRef}
          title={`MCP App: ${app.title || app.tool_name}`}
          srcDoc={html}
          sandbox="allow-scripts allow-forms"
          referrerPolicy="no-referrer"
          className="w-full border-0 block bg-white"
          style={{ height: `${expanded ? 640 : heightPx}px` }}
        />
      )}
    </div>
  );
}
