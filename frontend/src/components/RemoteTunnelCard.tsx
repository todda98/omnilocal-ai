import { useCallback, useEffect, useState } from 'react';
import { Copy, ExternalLink, Globe, Loader2, Lock, Play, QrCode, RefreshCw, ShieldAlert, Sparkles, Square } from 'lucide-react';
import type { ApiUrlResolver } from '../lib/api';
import { useI18n } from '../lib/i18n';

interface TunnelStatus {
  installed: boolean;
  binary_path: string;
  running: boolean;
  url: string;
  port: number;
  error: string;
  token_configured: boolean;
  install_url: string;
}

interface RelayStatus {
  available: boolean;
  running: boolean;
  connected: boolean;
  relay_id?: string;
  url: string;
  port?: number;
  token_configured: boolean;
  local_only_blocked: boolean;
  error?: string;
}

interface RemoteTunnelCardProps {
  getApi: ApiUrlResolver;
  onUseUrl: (url: string) => void;
  onShowQr: (url: string) => void;
}

export function RemoteTunnelCard({ getApi, onUseUrl, onShowQr }: RemoteTunnelCardProps) {
  const { L } = useI18n();
  const [tunnel, setTunnel] = useState<TunnelStatus | null>(null);
  const [relay, setRelay] = useState<RelayStatus | null>(null);
  const [busy, setBusy] = useState(false);
  const [relayBusy, setRelayBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const [relayCopied, setRelayCopied] = useState(false);
  const [msg, setMsg] = useState<string>('');
  const [relayMsg, setRelayMsg] = useState<string>('');

  const load = useCallback(async () => {
    try {
      const [tRes, rRes] = await Promise.all([
        fetch(getApi('/api/system/tunnel/status')),
        fetch(getApi('/api/system/relay/status')),
      ]);
      if (tRes.ok) {
        setTunnel(await tRes.json());
      }
      if (rRes.ok) {
        setRelay(await rRes.json());
      }
    } catch {
      /* offline */
    }
  }, [getApi]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleRelayStart = async () => {
    if (relayBusy) return;
    setRelayBusy(true);
    setRelayMsg('');
    try {
      const r = await fetch(getApi('/api/system/relay/start'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ port: 8000 }),
      });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) {
        setRelayMsg(String(d?.detail || `HTTP ${r.status}`));
        return;
      }
      setRelay(d);
      setRelayMsg(L('Omniko Relay avviato sul tuo URL fisso HTTPS.', 'Omniko Relay started on your fixed HTTPS URL.'));
    } catch (e: any) {
      setRelayMsg(String(e?.message || e));
    } finally {
      setRelayBusy(false);
    }
  };

  const handleRelayStop = async () => {
    if (relayBusy) return;
    setRelayBusy(true);
    setRelayMsg('');
    try {
      const r = await fetch(getApi('/api/system/relay/stop'), { method: 'POST' });
      if (r.ok) {
        setRelay(await r.json());
        setRelayMsg(L('Omniko Relay disconnesso.', 'Omniko Relay disconnected.'));
      }
    } finally {
      setRelayBusy(false);
    }
  };

  const handleRelayRevoke = async () => {
    if (relayBusy) return;
    if (!window.confirm(L('Revocare l’URL fisso attuale e generarne uno nuovo? I telefoni collegati dovranno scansionare il nuovo QR.', 'Revoke the current fixed URL and rotate to a new one? Paired phones will need to scan the new QR.'))) {
      return;
    }
    setRelayBusy(true);
    setRelayMsg('');
    try {
      const r = await fetch(getApi('/api/system/relay/revoke'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ notify_remote: true }),
      });
      if (r.ok) {
        setRelay(await r.json());
        setRelayMsg(L('URL e segreto revocati e ruotati con successo.', 'URL and relay secret revoked and rotated.'));
      }
    } finally {
      setRelayBusy(false);
    }
  };

  const handleRelayCopy = async () => {
    if (!relay?.url) return;
    try {
      await navigator.clipboard.writeText(relay.url);
      setRelayCopied(true);
      window.setTimeout(() => setRelayCopied(false), 1800);
    } catch {
      /* ignore */
    }
  };

  const handleStart = async () => {
    if (busy) return;
    setBusy(true);
    setMsg('');
    try {
      const r = await fetch(getApi('/api/system/tunnel/start'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ port: 8000 }),
      });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) {
        setMsg(String(d?.detail || `HTTP ${r.status}`));
        return;
      }
      setTunnel(d);
      if (d?.url) {
        setMsg(L('Tunnel HTTPS attivo! Scansiona il QR dal telefono.', 'HTTPS tunnel is live! Scan the QR from your phone.'));
      } else if (d?.error) {
        setMsg(String(d.error));
      }
    } catch (e: any) {
      setMsg(String(e?.message || e));
    } finally {
      setBusy(false);
    }
  };

  const handleStop = async () => {
    if (busy) return;
    setBusy(true);
    setMsg('');
    try {
      const r = await fetch(getApi('/api/system/tunnel/stop'), { method: 'POST' });
      if (r.ok) {
        setTunnel(await r.json());
        setMsg(L('Tunnel disattivato.', 'Tunnel stopped.'));
      }
    } finally {
      setBusy(false);
    }
  };

  const handleCopy = async () => {
    if (!tunnel?.url) return;
    try {
      await navigator.clipboard.writeText(tunnel.url);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      /* ignore */
    }
  };

  return (
    <div className="space-y-3 p-4 rounded-3xl bg-white border border-[#ECE9E2] shadow-[0_1px_2px_rgba(16,16,16,0.04)] scroll-mt-6">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <div className="flex items-center gap-2 text-xs font-semibold text-zinc-800">
          <Globe className="h-4 w-4 text-blue-600" />
          <span>{L('Accesso fuori casa senza Tailscale (Cloudflare Quick Tunnel)', 'Remote access without Tailscale (Cloudflare Quick Tunnel)')}</span>
        </div>
        <span
          className={`text-[10px] px-2 py-0.5 rounded-full font-semibold border ${
            tunnel?.running && tunnel.url
              ? 'bg-emerald-500/10 text-emerald-700 border-emerald-500/30'
              : tunnel && !tunnel.installed
                ? 'bg-amber-500/10 text-amber-700 border-amber-500/30'
                : 'bg-zinc-100 text-zinc-600 border-zinc-200'
          }`}
        >
          {tunnel?.running && tunnel.url
            ? L('● Attivo', '● Active')
            : tunnel && !tunnel.installed
              ? L('cloudflared mancante', 'cloudflared missing')
              : L('○ Spento', '○ Off')}
        </span>
      </div>

      <p className="text-[11px] text-zinc-600 leading-relaxed">
        {L(
          'Crea un collegamento HTTPS temporaneo senza aprire porte sul router e senza VPN sul telefono. L’URL cambia al riavvio del PC (per un URL fisso è previsto Omniko Relay nella roadmap Pro).',
          'Creates a temporary HTTPS link without router port forwarding or a phone VPN. The URL changes when the PC restarts (a fixed URL via Omniko Relay is planned for Pro).',
        )}
      </p>

      {tunnel && !tunnel.installed && (
        <div className="flex items-center justify-between gap-2 flex-wrap rounded-2xl bg-amber-50 border border-amber-200 px-3 py-2 text-[11px] text-amber-900">
          <span>
            {L(
              'Installa cloudflared sul PC per attivare il tunnel 1-click.',
              'Install cloudflared on your PC to enable the 1-click tunnel.',
            )}
          </span>
          <a
            href={tunnel.install_url}
            target="_blank"
            rel="noopener noreferrer"
            className="px-2.5 py-1 rounded-xl bg-amber-600 hover:bg-amber-700 text-white font-semibold flex items-center gap-1 shrink-0"
          >
            <span>{L('Scarica', 'Download')}</span>
            <ExternalLink className="h-3 w-3" />
          </a>
        </div>
      )}

      {tunnel && tunnel.installed && !tunnel.token_configured && !tunnel.running && (
        <div className="flex items-start gap-2 rounded-2xl bg-amber-50 border border-amber-200 px-3 py-2 text-[11px] text-amber-900">
          <ShieldAlert className="h-4 w-4 text-amber-600 shrink-0 mt-0.5" />
          <span>
            {L(
              'Per sicurezza, imposta prima un Token API sul server (OMNILOCAL_API_TOKEN o config.json) prima di attivare un tunnel HTTPS pubblico.',
              'For safety, configure an API Token on your server (OMNILOCAL_API_TOKEN or config.json) before enabling a public HTTPS tunnel.',
            )}
          </span>
        </div>
      )}

      <div className="flex items-center gap-2 flex-wrap">
        {tunnel?.running ? (
          <button
            type="button"
            onClick={() => void handleStop()}
            disabled={busy}
            className="px-3.5 py-2 rounded-xl bg-red-600 hover:bg-red-700 text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
          >
            {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Square className="h-3.5 w-3.5" />}
            <span>{L('Ferma tunnel', 'Stop tunnel')}</span>
          </button>
        ) : (
          <button
            type="button"
            onClick={() => void handleStart()}
            disabled={busy || (tunnel !== null && (!tunnel.installed || !tunnel.token_configured))}
            className="px-3.5 py-2 rounded-xl bg-[#2563EB] hover:bg-blue-700 text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer disabled:opacity-45"
          >
            {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
            <span>{L('Attiva tunnel HTTPS', 'Start HTTPS tunnel')}</span>
          </button>
        )}

        {tunnel?.url && (
          <>
            <button
              type="button"
              onClick={() => onUseUrl(tunnel.url)}
              className="px-3 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-semibold cursor-pointer"
            >
              {L('Usa questo URL', 'Use this URL')}
            </button>
            <button
              type="button"
              onClick={() => onShowQr(tunnel.url)}
              className="px-3 py-2 rounded-xl bg-[#F3F1EA] hover:bg-[#ECE9E2] border border-[#E3E0D6] text-zinc-800 text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
            >
              <QrCode className="h-3.5 w-3.5 text-blue-700" />
              <span>{L('Mostra QR', 'Show QR')}</span>
            </button>
            <button
              type="button"
              onClick={() => void handleCopy()}
              className="px-3 py-2 rounded-xl bg-[#F3F1EA] hover:bg-[#ECE9E2] border border-[#E3E0D6] text-zinc-800 text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
            >
              <Copy className="h-3.5 w-3.5" />
              <span>{copied ? L('Copiato', 'Copied') : L('Copia', 'Copy')}</span>
            </button>
          </>
        )}
      </div>

      {tunnel?.url && (
        <div className="rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] px-3 py-2 font-mono text-[11px] text-zinc-800 break-all">
          {tunnel.url}
        </div>
      )}

      {(msg || tunnel?.error) && (
        <p className="text-[11px] text-zinc-600">{msg || tunnel?.error}</p>
      )}

      {/* Omniko Relay (Pro Fixed HTTPS URL) */}
      <div className="pt-3 mt-3 border-t border-[#ECE9E2] space-y-2.5">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <div className="flex items-center gap-2 text-xs font-semibold text-zinc-800">
            <Sparkles className="h-4 w-4 text-emerald-600" />
            <span>{L('Omniko Relay · URL HTTPS fisso (Pro)', 'Omniko Relay · Fixed HTTPS URL (Pro)')}</span>
          </div>
          <span
            className={`text-[10px] px-2 py-0.5 rounded-full font-semibold border ${
              relay?.connected
                ? 'bg-emerald-500/10 text-emerald-700 border-emerald-500/30'
                : relay?.running
                  ? 'bg-amber-500/10 text-amber-700 border-amber-500/30'
                  : 'bg-zinc-100 text-zinc-600 border-zinc-200'
            }`}
          >
            {relay?.connected
              ? L('● Connesso', '● Connected')
              : relay?.running
                ? L('◐ In connessione', '◐ Connecting')
                : relay && !relay.available
                  ? L('Pro richiesto', 'Pro required')
                  : L('○ Spento', '○ Off')}
          </span>
        </div>

        <p className="text-[11px] text-zinc-600 leading-relaxed">
          {L(
            'URL permanente per il tuo PC senza VPN, con revoca immediata e zero salvataggio dei prompt sul relay. Bloccato automaticamente quando Privacy Lock (local_only) è attivo.',
            'Permanent HTTPS URL for your PC with zero VPN, instant token revocation, and zero prompt storage on the relay. Automatically blocked while Privacy Lock (local_only) is enabled.',
          )}
        </p>

        {relay?.local_only_blocked && (
          <div className="flex items-center gap-2 rounded-2xl bg-amber-50 border border-amber-200 px-3 py-2 text-[11px] text-amber-900">
            <Lock className="h-3.5 w-3.5 text-amber-700 shrink-0" />
            <span>{L('Privacy Lock (local_only) attivo: il relay remoto è disabilitato.', 'Privacy Lock (local_only) active: remote relay is disabled.')}</span>
          </div>
        )}

        {relay?.available && (
          <>
            <div className="flex items-center gap-2 flex-wrap">
              {relay.running ? (
                <button
                  type="button"
                  onClick={() => void handleRelayStop()}
                  disabled={relayBusy}
                  className="px-3.5 py-2 rounded-xl bg-red-600 hover:bg-red-700 text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
                >
                  {relayBusy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Square className="h-3.5 w-3.5" />}
                  <span>{L('Disconnetti Relay', 'Stop Relay')}</span>
                </button>
              ) : (
                <button
                  type="button"
                  onClick={() => void handleRelayStart()}
                  disabled={relayBusy || relay.local_only_blocked || !relay.token_configured}
                  className="px-3.5 py-2 rounded-xl bg-emerald-700 hover:bg-emerald-800 text-white text-xs font-semibold flex items-center gap-1.5 cursor-pointer disabled:opacity-45"
                >
                  {relayBusy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Play className="h-3.5 w-3.5" />}
                  <span>{L('Avvia Relay fisso', 'Start Fixed Relay')}</span>
                </button>
              )}

              {relay.url && (
                <>
                  <button
                    type="button"
                    onClick={() => onUseUrl(relay.url)}
                    className="px-3 py-2 rounded-xl bg-zinc-900 hover:bg-zinc-700 text-white text-xs font-semibold cursor-pointer"
                  >
                    {L('Usa URL fisso', 'Use fixed URL')}
                  </button>
                  <button
                    type="button"
                    onClick={() => onShowQr(relay.url)}
                    className="px-3 py-2 rounded-xl bg-[#F3F1EA] hover:bg-[#ECE9E2] border border-[#E3E0D6] text-zinc-800 text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
                  >
                    <QrCode className="h-3.5 w-3.5 text-emerald-700" />
                    <span>{L('QR', 'QR')}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleRelayCopy()}
                    className="px-3 py-2 rounded-xl bg-[#F3F1EA] hover:bg-[#ECE9E2] border border-[#E3E0D6] text-zinc-800 text-xs font-semibold flex items-center gap-1.5 cursor-pointer"
                  >
                    <Copy className="h-3.5 w-3.5" />
                    <span>{relayCopied ? L('Copiato', 'Copied') : L('Copia', 'Copy')}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleRelayRevoke()}
                    disabled={relayBusy}
                    className="px-3 py-2 rounded-xl bg-[#F3F1EA] hover:bg-rose-50 hover:text-rose-700 border border-[#E3E0D6] text-zinc-700 text-xs font-semibold flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
                    title={L('Revoca e ruota URL', 'Revoke & rotate URL')}
                  >
                    <RefreshCw className="h-3.5 w-3.5" />
                    <span>{L('Revoca', 'Revoke')}</span>
                  </button>
                </>
              )}
            </div>

            {relay.url && (
              <div className="rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] px-3 py-2 font-mono text-[11px] text-zinc-800 break-all">
                {relay.url}
              </div>
            )}
          </>
        )}

        {(relayMsg || relay?.error) && (
          <p className="text-[11px] text-zinc-600">{relayMsg || relay?.error}</p>
        )}
      </div>
    </div>
  );
}
