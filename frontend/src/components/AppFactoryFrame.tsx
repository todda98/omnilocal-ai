import { useEffect, type RefObject } from 'react';
import { ArrowLeft, ShieldCheck } from 'lucide-react';
import { useI18n } from '../lib/i18n';
import { getApiToken } from '../lib/token';
import {
  APP_BRIDGE_CHANNEL,
  buildWebAppFrameUrl,
  extractAppSlug,
  getWebAppSandboxAttr,
  isAllowedBridgePath,
  isBuiltinTrustedWebApp,
  sanitizeOwnerId,
  type WebAppDescriptor,
} from '../lib/appFactorySandbox';

interface AppFactoryFrameProps {
  app: WebAppDescriptor & { name: string; target_url: string };
  getApi: (path: string) => string;
  iframeRef: RefObject<HTMLIFrameElement | null>;
  onClose: () => void;
}

/**
 * Full-screen host for internal web apps.
 * - First-party bundled apps (expense-tracker, allenamento-pro) keep same-origin access.
 * - App Factory generated apps run in an opaque-origin sandbox (NO `allow-same-origin`,
 *   NO master API token) and communicate strictly via a slug-scoped `postMessage` bridge.
 */
export function AppFactoryFrame({ app, getApi, iframeRef, onClose }: AppFactoryFrameProps) {
  const { L } = useI18n();
  const isBuiltin = isBuiltinTrustedWebApp(app);
  const slug = extractAppSlug(app.target_url);
  const frameUrl = buildWebAppFrameUrl(app.target_url, getApi, isBuiltin, getApiToken());
  const sandboxAttr = getWebAppSandboxAttr(isBuiltin);

  useEffect(() => {
    if (isBuiltin || !slug) return;

    const onMessage = async (event: MessageEvent) => {
      const frameWin = iframeRef.current?.contentWindow;
      if (!frameWin || event.source !== frameWin) return;
      const msg = event.data;
      if (!msg || typeof msg !== 'object' || msg.channel !== APP_BRIDGE_CHANNEL || !msg.id) return;

      const reply = (payload: { result?: unknown; error?: string }) => {
        try {
          frameWin.postMessage({ channel: APP_BRIDGE_CHANNEL, id: msg.id, ...payload }, '*');
        } catch {
          // frame closed
        }
      };

      const method = String(msg.method || '');
      const params = (msg.params && typeof msg.params === 'object') ? msg.params : {};
      const ownerId = sanitizeOwnerId(params.owner_id);
      const stateUrl = getApi(`/api/apps/${encodeURIComponent(slug)}/state?owner_id=${encodeURIComponent(ownerId)}`);

      try {
        if (method === 'state.load') {
          const res = await fetch(stateUrl);
          const data = await res.json().catch(() => ({}));
          if (!res.ok) {
            reply({ error: data?.detail || `HTTP ${res.status}` });
            return;
          }
          reply({ result: data });
          return;
        }

        if (method === 'state.save') {
          const res = await fetch(stateUrl, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ state: params.state ?? {} }),
          });
          const data = await res.json().catch(() => ({}));
          if (!res.ok) {
            reply({ error: data?.detail || `HTTP ${res.status}` });
            return;
          }
          reply({ result: data });
          return;
        }

        if (method === 'state.fetch') {
          const reqPath = String(params.path || '');
          const reqMethod = String(params.method || 'GET').toUpperCase();
          if (!isAllowedBridgePath(slug, reqPath) || (reqMethod !== 'GET' && reqMethod !== 'PUT')) {
            reply({ error: 'Forbidden by Omniko App Sandbox: only GET/PUT /api/apps/<slug>/state is permitted.' });
            return;
          }
          const res = await fetch(getApi(reqPath), {
            method: reqMethod,
            headers: reqMethod === 'PUT' ? { 'Content-Type': 'application/json' } : undefined,
            body: reqMethod === 'PUT' ? (typeof params.body === 'string' ? params.body : JSON.stringify(params.body ?? {})) : undefined,
          });
          const data = await res.json().catch(() => ({}));
          reply({ result: { status: res.status, body: data } });
          return;
        }

        reply({ error: `Unsupported sandbox bridge method: ${method}` });
      } catch (err: any) {
        reply({ error: err?.message || 'Sandbox bridge error' });
      }
    };

    window.addEventListener('message', onMessage);
    return () => window.removeEventListener('message', onMessage);
  }, [getApi, iframeRef, isBuiltin, slug]);

  return (
    <div
      className="fixed inset-0 z-50 flex flex-col bg-[#090D16]"
      role="dialog"
      aria-modal="true"
      aria-label={app.name}
    >
      <div className="fixed top-3 left-3 z-[60] flex items-center gap-2">
        <button
          type="button"
          className="inline-flex items-center gap-1.5 rounded-full px-3 h-9 text-xs font-semibold bg-zinc-950/75 text-white/90 border border-white/15 backdrop-blur-md shadow-lg hover:bg-zinc-900 hover:text-white transition-all cursor-pointer"
          onClick={onClose}
          title={L('Torna indietro', 'Go back')}
          aria-label={L('Torna indietro', 'Go back')}
        >
          <ArrowLeft className="h-4 w-4" />
          <span className="hidden sm:inline">{L('Indietro', 'Back')}</span>
        </button>
        {!isBuiltin && (
          <span
            className="inline-flex items-center gap-1 rounded-full px-2.5 h-8 text-[11px] font-medium bg-emerald-950/80 text-emerald-200 border border-emerald-500/30 backdrop-blur-md shadow"
            title={L(
              'Origine isolata: nessun accesso a localStorage o al token API Omniko',
              'Isolated opaque origin: no access to localStorage or Omniko API token',
            )}
          >
            <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" />
            <span>{L('Sandbox isolata', 'Isolated sandbox')}</span>
          </span>
        )}
      </div>
      <iframe
        ref={iframeRef}
        src={frameUrl}
        title={app.name}
        sandbox={sandboxAttr}
        className="flex-1 w-full h-full border-0 bg-[#090D16]"
      />
    </div>
  );
}
