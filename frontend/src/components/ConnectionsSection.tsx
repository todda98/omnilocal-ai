import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  Activity,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Lock,
  Mail,
  Plug,
  Plus,
  RefreshCw,
  ShieldCheck,
  Smartphone,
  Trash2,
  Upload,
  Wrench,
  XCircle,
} from 'lucide-react';
import type { ApiUrlResolver } from '../lib/api';

interface EmailPreset {
  id: string;
  label: string;
  imap_host: string;
  imap_port: number;
  imap_ssl: boolean;
  smtp_host: string;
  smtp_port: number;
  smtp_ssl: boolean;
  hint: string;
}

interface EmailAccountItem {
  id: string;
  label: string;
  provider: string;
  email_address: string;
  imap_host: string;
  imap_port: number;
  imap_ssl: boolean;
  smtp_host: string;
  smtp_port: number;
  smtp_ssl: boolean;
  username: string;
  has_password: boolean;
  password_masked: string;
  enabled: boolean;
  last_sync_at?: string | null;
  last_error?: string;
}

interface McpPreset {
  id: string;
  label: string;
  transport: string;
  command: string;
  args: string[];
  url: string;
  allowed_domains: string[];
  read_only: boolean;
  env_hint: string;
  headers_hint: string;
  hint: string;
}

interface McpToolMeta {
  openai_name: string;
  raw_name: string;
  description: string;
  mutative?: boolean;
}

interface McpServerItem {
  id: string;
  name: string;
  transport: string;
  command: string;
  args: string[];
  url: string;
  env_keys: string[];
  header_keys: string[];
  allowed_domains: string[];
  enabled: boolean;
  read_only: boolean;
  tools: McpToolMeta[];
  last_status: string;
  last_error: string;
  last_sync_at?: string | null;
}

interface HealthSummaryMetric {
  label: string;
  count: number;
  latest_at?: string;
  latest_value?: number | null;
  latest_text?: string;
  unit?: string;
  avg?: number;
  latest_day_total?: number;
  daily_avg?: number;
}

interface HealthSummary {
  total_records: number;
  sources: string[];
  metrics: Record<string, HealthSummaryMetric>;
}

const DOMAIN_OPTIONS: { id: string; label: string }[] = [
  { id: '*', label: 'Tutti (*)' },
  { id: 'mail', label: '📬 @mail' },
  { id: 'home', label: '🏠 @casa' },
  { id: 'health', label: '🩺 @salute' },
  { id: 'fitness', label: '🏋️ @coach' },
  { id: 'work', label: '💼 Lavoro' },
  { id: 'dev', label: '💻 Dev' },
];

function splitCommandArgs(raw: string): string[] {
  const res: string[] = [];
  const re = /"([^"]*)"|'([^']*)'|(\S+)/g;
  let m: RegExpExecArray | null;
  while ((m = re.exec(raw)) !== null) {
    res.push(m[1] ?? m[2] ?? m[3]);
  }
  return res;
}

function getDeviceBridge(): any {
  return (window as any).OmniLocalDevice || null;
}

export function ConnectionsSection({ getApi }: { getApi: ApiUrlResolver }) {
  const [subTab, setSubTab] = useState<'email' | 'health' | 'mcp'>('email');
  const [loading, setLoading] = useState(false);
  const [statusBanner, setStatusBanner] = useState<{ kind: 'ok' | 'err'; text: string } | null>(null);

  // Email state
  const [emailPresets, setEmailPresets] = useState<EmailPreset[]>([]);
  const [emailAccounts, setEmailAccounts] = useState<EmailAccountItem[]>([]);
  const [showEmailForm, setShowEmailForm] = useState(false);
  const [emailTestingId, setEmailTestingId] = useState<string | null>(null);
  const [emailDraft, setEmailDraft] = useState({
    provider: 'gmail',
    label: '',
    email_address: '',
    imap_host: 'imap.gmail.com',
    imap_port: 993,
    imap_ssl: true,
    smtp_host: 'smtp.gmail.com',
    smtp_port: 465,
    smtp_ssl: true,
    username: '',
    password: '',
  });

  // Health state
  const [healthSummary, setHealthSummary] = useState<HealthSummary>({ total_records: 0, sources: [], metrics: {} });
  const [healthBusy, setHealthBusy] = useState(false);
  const healthFileRef = useRef<HTMLInputElement | null>(null);
  const [hcAvailability, setHcAvailability] = useState<string>('unavailable');
  const [hcPermsGranted, setHcPermsGranted] = useState<boolean>(false);

  // MCP state
  const [mcpPresets, setMcpPresets] = useState<McpPreset[]>([]);
  const [mcpServers, setMcpServers] = useState<McpServerItem[]>([]);
  const [showMcpForm, setShowMcpForm] = useState(false);
  const [mcpSyncingId, setMcpSyncingId] = useState<string | null>(null);
  const [expandedMcpId, setExpandedMcpId] = useState<string | null>(null);
  const [mcpDraft, setMcpDraft] = useState({
    name: '',
    transport: 'stdio',
    command: 'npx',
    argsText: '-y @cocal/google-calendar-mcp',
    url: '',
    envJson: '',
    headersJson: '',
    allowed_domains: ['*'] as string[],
    read_only: true,
  });

  const loadOverview = useCallback(async () => {
    setLoading(true);
    try {
      const r = await fetch(getApi('/api/integrations/overview'));
      if (r.ok) {
        const d = await r.json();
        setEmailPresets(d.email?.presets || []);
        setEmailAccounts(d.email?.accounts || []);
        setMcpPresets(d.mcp?.presets || []);
        setMcpServers(d.mcp?.servers || []);
        setHealthSummary(d.health?.summary || { total_records: 0, sources: [], metrics: {} });
      }
    } catch {
      // ignore offline transient
    } finally {
      setLoading(false);
    }
  }, [getApi]);

  useEffect(() => {
    void loadOverview();
  }, [loadOverview]);

  // Android Health Connect bridge listeners
  useEffect(() => {
    const bridge = getDeviceBridge();
    if (!bridge?.getHealthConnectAvailability) return;
    try {
      const avail = String(bridge.getHealthConnectAvailability() || 'unavailable');
      setHcAvailability(avail);
      if (avail === 'available' && bridge.checkHealthConnectStatus) {
        bridge.checkHealthConnectStatus();
      }
    } catch {
      // ignore
    }

    const onHcStatus = (e: any) => {
      const det = e?.detail || {};
      if (det.sdkStatus) setHcAvailability(String(det.sdkStatus));
      setHcPermsGranted(Boolean(det.hasPermissions || (det.grantedCount && det.grantedCount > 0)));
    };
    const onHcPerms = (e: any) => {
      const det = e?.detail || {};
      const ok = Boolean(det.granted);
      setHcPermsGranted(ok);
      setStatusBanner({
        kind: ok ? 'ok' : 'err',
        text: ok
          ? `Permessi Health Connect concessi (${det.grantedCount || ''} tipi dato). Ora puoi sincronizzare!`
          : 'Permessi Health Connect non concessi o annullati.',
      });
    };
    const onHcData = async (e: any) => {
      const det = e?.detail || {};
      if (det.error) {
        setHealthBusy(false);
        setStatusBanner({ kind: 'err', text: `Health Connect: ${det.error}` });
        return;
      }
      const records = Array.isArray(det.records) ? det.records : [];
      if (records.length === 0) {
        setHealthBusy(false);
        setStatusBanner({
          kind: 'ok',
          text: 'Nessun record recente trovato in Health Connect. Verifica in Samsung Health -> Impostazioni -> Health Connect che i permessi siano attivi.',
        });
        return;
      }
      try {
        const res = await fetch(getApi('/api/integrations/health/sync'), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ source: 'health_connect', records }),
        });
        const data = await res.json();
        if (!res.ok) throw new Error(data.detail || 'Errore salvataggio sync');
        if (data.summary) setHealthSummary(data.summary);
        setStatusBanner({
          kind: 'ok',
          text: `Sincronizzati ${data.saved} record da Android Health Connect!`,
        });
      } catch (err: any) {
        setStatusBanner({ kind: 'err', text: String(err?.message || err) });
      } finally {
        setHealthBusy(false);
      }
    };

    window.addEventListener('omnilocal-hc-status', onHcStatus);
    window.addEventListener('omnilocal-hc-permissions', onHcPerms);
    window.addEventListener('omnilocal-hc-data', onHcData as EventListener);
    return () => {
      window.removeEventListener('omnilocal-hc-status', onHcStatus);
      window.removeEventListener('omnilocal-hc-permissions', onHcPerms);
      window.removeEventListener('omnilocal-hc-data', onHcData as EventListener);
    };
  }, [getApi]);

  const applyEmailPreset = (pid: string) => {
    const p = emailPresets.find(x => x.id === pid);
    if (!p) return;
    setEmailDraft(prev => ({
      ...prev,
      provider: p.id,
      imap_host: p.imap_host,
      imap_port: p.imap_port,
      imap_ssl: p.imap_ssl,
      smtp_host: p.smtp_host,
      smtp_port: p.smtp_port,
      smtp_ssl: p.smtp_ssl,
    }));
  };

  const handleSaveEmail = async (e: React.FormEvent) => {
    e.preventDefault();
    setStatusBanner(null);
    try {
      const res = await fetch(getApi('/api/integrations/email/accounts'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(emailDraft),
      });
      const d = await res.json();
      if (!res.ok) throw new Error(d.detail || 'Errore salvataggio email');
      setShowEmailForm(false);
      setEmailDraft(prev => ({ ...prev, label: '', email_address: '', username: '', password: '' }));
      setStatusBanner({ kind: 'ok', text: `Casella ${d.account?.email_address} salvata con cifratura locale.` });
      await loadOverview();
    } catch (err: any) {
      setStatusBanner({ kind: 'err', text: String(err?.message || err) });
    }
  };

  const handleTestEmail = async (id: string) => {
    setEmailTestingId(id);
    setStatusBanner(null);
    try {
      const res = await fetch(getApi(`/api/integrations/email/accounts/${encodeURIComponent(id)}/test`), { method: 'POST' });
      const d = await res.json();
      setStatusBanner({
        kind: d.ok ? 'ok' : 'err',
        text: d.ok
          ? `Connessione IMAP + SMTP riuscita! Messaggi in INBOX: ${d.inbox_count ?? 0}.`
          : `Test fallito: ${d.error || d.detail || 'errore sconosciuto'}`,
      });
      await loadOverview();
    } catch (err: any) {
      setStatusBanner({ kind: 'err', text: String(err?.message || err) });
    } finally {
      setEmailTestingId(null);
    }
  };

  const handleToggleEmail = async (acc: EmailAccountItem) => {
    await fetch(getApi(`/api/integrations/email/accounts/${encodeURIComponent(acc.id)}`), {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ enabled: !acc.enabled }),
    });
    await loadOverview();
  };

  const handleDeleteEmail = async (id: string) => {
    await fetch(getApi(`/api/integrations/email/accounts/${encodeURIComponent(id)}`), { method: 'DELETE' });
    await loadOverview();
  };

  const handleHealthUpload = async (file: File) => {
    setHealthBusy(true);
    setStatusBanner(null);
    try {
      const fd = new FormData();
      fd.append('file', file);
      const res = await fetch(getApi('/api/integrations/health/import'), { method: 'POST', body: fd });
      const d = await res.json();
      if (!res.ok) throw new Error(d.detail || 'Importazione fallita');
      if (d.summary) setHealthSummary(d.summary);
      setStatusBanner({
        kind: 'ok',
        text: `Importati ${d.saved} record da '${file.name}' (${(d.files_parsed || []).length} file elaborati).`,
      });
    } catch (err: any) {
      setStatusBanner({ kind: 'err', text: String(err?.message || err) });
    } finally {
      setHealthBusy(false);
    }
  };

  const handleClearHealth = async () => {
    if (!window.confirm('Vuoi eliminare tutti i dati Samsung Health / Health Connect importati dal database locale?')) return;
    setHealthBusy(true);
    try {
      await fetch(getApi('/api/integrations/health/records'), { method: 'DELETE' });
      await loadOverview();
      setStatusBanner({ kind: 'ok', text: 'Dati salute locali rimossi.' });
    } finally {
      setHealthBusy(false);
    }
  };

  const applyMcpPreset = (pid: string) => {
    const p = mcpPresets.find(x => x.id === pid);
    if (!p) return;
    setMcpDraft({
      name: p.label.split('(')[0].trim(),
      transport: p.transport,
      command: p.command,
      argsText: (p.args || []).join(' '),
      url: p.url,
      envJson: p.env_hint || '',
      headersJson: p.headers_hint || '',
      allowed_domains: p.allowed_domains || ['*'],
      read_only: p.read_only,
    });
  };

  const toggleMcpDomain = (domId: string) => {
    setMcpDraft(prev => {
      if (domId === '*') return { ...prev, allowed_domains: ['*'] };
      const withoutAll = prev.allowed_domains.filter(d => d !== '*');
      const exists = withoutAll.includes(domId);
      const next = exists ? withoutAll.filter(d => d !== domId) : [...withoutAll, domId];
      return { ...prev, allowed_domains: next.length ? next : ['*'] };
    });
  };

  const handleSaveMcp = async (e: React.FormEvent) => {
    e.preventDefault();
    setStatusBanner(null);
    let parsedEnv: Record<string, string> | undefined;
    let parsedHeaders: Record<string, string> | undefined;
    try {
      if (mcpDraft.envJson.trim()) parsedEnv = JSON.parse(mcpDraft.envJson);
    } catch {
      setStatusBanner({ kind: 'err', text: 'JSON Env non valido. Esempio: {"API_KEY": "xxx"}' });
      return;
    }
    try {
      if (mcpDraft.headersJson.trim()) parsedHeaders = JSON.parse(mcpDraft.headersJson);
    } catch {
      setStatusBanner({ kind: 'err', text: 'JSON Headers non valido. Esempio: {"Authorization": "Bearer ..."}' });
      return;
    }

    try {
      const res = await fetch(getApi('/api/integrations/mcp/servers'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: mcpDraft.name,
          transport: mcpDraft.transport,
          command: mcpDraft.command,
          args: splitCommandArgs(mcpDraft.argsText),
          url: mcpDraft.url,
          env: parsedEnv,
          headers: parsedHeaders,
          allowed_domains: mcpDraft.allowed_domains,
          read_only: mcpDraft.read_only,
          enabled: true,
        }),
      });
      const d = await res.json();
      if (!res.ok) throw new Error(d.detail || 'Errore salvataggio MCP');
      setShowMcpForm(false);
      setStatusBanner({ kind: 'ok', text: `Server MCP '${d.server?.name}' salvato! Clicca "Test & Scopri Tool" per collegarlo.` });
      await loadOverview();
      if (d.server?.id) {
        void handleSyncMcp(d.server.id);
      }
    } catch (err: any) {
      setStatusBanner({ kind: 'err', text: String(err?.message || err) });
    }
  };

  const handleSyncMcp = async (id: string) => {
    setMcpSyncingId(id);
    setStatusBanner(null);
    try {
      const res = await fetch(getApi(`/api/integrations/mcp/servers/${encodeURIComponent(id)}/sync`), { method: 'POST' });
      const d = await res.json();
      setStatusBanner({
        kind: d.ok ? 'ok' : 'err',
        text: d.ok
          ? `Server MCP sincronizzato: ${d.count} tool disponibili per gli agenti autorizzati!`
          : `Sync MCP fallito: ${d.error || d.detail || 'impossibile connettersi'}`,
      });
      await loadOverview();
    } catch (err: any) {
      setStatusBanner({ kind: 'err', text: String(err?.message || err) });
    } finally {
      setMcpSyncingId(null);
    }
  };

  const handlePatchMcp = async (srv: McpServerItem, patch: Partial<Pick<McpServerItem, 'enabled' | 'read_only'>>) => {
    await fetch(getApi(`/api/integrations/mcp/servers/${encodeURIComponent(srv.id)}`), {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(patch),
    });
    await loadOverview();
  };

  const handleDeleteMcp = async (id: string) => {
    await fetch(getApi(`/api/integrations/mcp/servers/${encodeURIComponent(id)}`), { method: 'DELETE' });
    await loadOverview();
  };

  const activeEmailHint = emailPresets.find(p => p.id === emailDraft.provider)?.hint || '';

  return (
    <div id="sec-connessioni" className="pt-3 border-t border-[#E2DDD4] space-y-3">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <div className="space-y-0.5">
          <div className="flex items-center gap-2 text-xs font-semibold text-zinc-800">
            <Plug className="h-4 w-4 text-emerald-700" />
            Connessioni: Email, Samsung Health &amp; Server MCP
          </div>
          <p className="text-[11px] text-zinc-600">
            Collega le tue caselle IMAP/SMTP (<code className="font-mono">@mail</code>), i dati Samsung Health / Health Connect (<code className="font-mono">@salute</code>, <code className="font-mono">@coach</code>) e qualsiasi server MCP esterno.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadOverview()}
          disabled={loading}
          className="px-2.5 py-1 rounded-lg bg-[#EFECE6] hover:bg-[#E5E0D6] text-[11px] text-zinc-700 cursor-pointer flex items-center gap-1"
        >
          <RefreshCw className={`h-3 w-3 ${loading ? 'animate-spin' : ''}`} />
          Aggiorna
        </button>
      </div>

      {/* Sub-navigation pills */}
      <div className="flex flex-wrap gap-1.5">
        <button
          type="button"
          onClick={() => setSubTab('email')}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium cursor-pointer transition-colors ${
            subTab === 'email' ? 'bg-violet-600 text-white' : 'bg-[#F7F5F0] border border-[#E2DDD4] text-zinc-700 hover:bg-[#EFECE6]'
          }`}
        >
          <Mail className="h-3.5 w-3.5" />
          Email ({emailAccounts.length})
        </button>
        <button
          type="button"
          onClick={() => setSubTab('health')}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium cursor-pointer transition-colors ${
            subTab === 'health' ? 'bg-emerald-600 text-white' : 'bg-[#F7F5F0] border border-[#E2DDD4] text-zinc-700 hover:bg-[#EFECE6]'
          }`}
        >
          <Activity className="h-3.5 w-3.5" />
          Samsung Health ({healthSummary.total_records})
        </button>
        <button
          type="button"
          onClick={() => setSubTab('mcp')}
          className={`flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-medium cursor-pointer transition-colors ${
            subTab === 'mcp' ? 'bg-blue-600 text-white' : 'bg-[#F7F5F0] border border-[#E2DDD4] text-zinc-700 hover:bg-[#EFECE6]'
          }`}
        >
          <Wrench className="h-3.5 w-3.5" />
          Server MCP ({mcpServers.length})
        </button>
      </div>

      {statusBanner && (
        <div
          className={`text-xs px-3 py-2 rounded-xl border flex items-center gap-2 ${
            statusBanner.kind === 'ok'
              ? 'bg-emerald-50 border-emerald-200 text-emerald-800'
              : 'bg-red-50 border-red-200 text-red-800'
          }`}
        >
          {statusBanner.kind === 'ok' ? <CheckCircle2 className="h-4 w-4 shrink-0" /> : <XCircle className="h-4 w-4 shrink-0" />}
          <span>{statusBanner.text}</span>
        </div>
      )}

      {/* TAB 1: EMAIL IMAP/SMTP */}
      {subTab === 'email' && (
        <div className="bg-[#F7F5F0] border border-[#E2DDD4] rounded-2xl p-3 space-y-3">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <div className="text-[11px] text-zinc-600">
              Password cifrate in locale (<code className="font-mono">Fernet</code>). L&apos;agente <code className="font-mono">@mail</code> legge in autonomia ma <strong>chiede conferma in chat prima di inviare</strong>.
            </div>
            <button
              type="button"
              onClick={() => setShowEmailForm(v => !v)}
              className="flex items-center gap-1 px-3 py-1.5 rounded-xl bg-violet-600 hover:bg-violet-700 text-white text-xs font-medium cursor-pointer"
            >
              <Plus className="h-3.5 w-3.5" />
              {showEmailForm ? 'Chiudi modulo' : 'Aggiungi casella'}
            </button>
          </div>

          {showEmailForm && (
            <form onSubmit={handleSaveEmail} className="bg-white border border-[#E2DDD4] rounded-xl p-3 space-y-2.5">
              <div className="flex flex-wrap gap-1">
                {emailPresets.map(p => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => applyEmailPreset(p.id)}
                    className={`px-2.5 py-1 rounded-full text-[11px] border cursor-pointer ${
                      emailDraft.provider === p.id
                        ? 'bg-violet-50 border-violet-400 text-violet-800 font-semibold'
                        : 'bg-[#F7F5F0] border-[#E2DDD4] text-zinc-600'
                    }`}
                  >
                    {p.label}
                  </button>
                ))}
              </div>
              {activeEmailHint && <p className="text-[11px] text-amber-800 bg-amber-50 border border-amber-200 rounded-lg px-2.5 py-1.5">{activeEmailHint}</p>}
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                <input
                  type="email"
                  required
                  value={emailDraft.email_address}
                  onChange={e => setEmailDraft({ ...emailDraft, email_address: e.target.value })}
                  placeholder="Indirizzo email (es. nome@gmail.com)"
                  className="bg-[#F7F5F0] border border-[#E2DDD4] rounded-lg px-2.5 py-1.5 text-xs"
                />
                <input
                  type="password"
                  required
                  value={emailDraft.password}
                  onChange={e => setEmailDraft({ ...emailDraft, password: e.target.value })}
                  placeholder="Password o App Password"
                  className="bg-[#F7F5F0] border border-[#E2DDD4] rounded-lg px-2.5 py-1.5 text-xs"
                />
                <input
                  type="text"
                  required
                  value={emailDraft.imap_host}
                  onChange={e => setEmailDraft({ ...emailDraft, imap_host: e.target.value })}
                  placeholder="IMAP Host (es. imap.gmail.com)"
                  className="bg-[#F7F5F0] border border-[#E2DDD4] rounded-lg px-2.5 py-1.5 text-xs font-mono"
                />
                <div className="flex gap-2">
                  <input
                    type="number"
                    value={emailDraft.imap_port}
                    onChange={e => setEmailDraft({ ...emailDraft, imap_port: Number(e.target.value) || 993 })}
                    placeholder="Porta IMAP"
                    className="w-24 bg-[#F7F5F0] border border-[#E2DDD4] rounded-lg px-2.5 py-1.5 text-xs font-mono"
                  />
                  <label className="flex items-center gap-1.5 text-[11px] text-zinc-700">
                    <input
                      type="checkbox"
                      checked={emailDraft.imap_ssl}
                      onChange={e => setEmailDraft({ ...emailDraft, imap_ssl: e.target.checked })}
                    />
                    IMAP SSL
                  </label>
                </div>
                <input
                  type="text"
                  value={emailDraft.smtp_host}
                  onChange={e => setEmailDraft({ ...emailDraft, smtp_host: e.target.value })}
                  placeholder="SMTP Host (es. smtp.gmail.com)"
                  className="bg-[#F7F5F0] border border-[#E2DDD4] rounded-lg px-2.5 py-1.5 text-xs font-mono"
                />
                <div className="flex gap-2">
                  <input
                    type="number"
                    value={emailDraft.smtp_port}
                    onChange={e => setEmailDraft({ ...emailDraft, smtp_port: Number(e.target.value) || 465 })}
                    placeholder="Porta SMTP"
                    className="w-24 bg-[#F7F5F0] border border-[#E2DDD4] rounded-lg px-2.5 py-1.5 text-xs font-mono"
                  />
                  <label className="flex items-center gap-1.5 text-[11px] text-zinc-700">
                    <input
                      type="checkbox"
                      checked={emailDraft.smtp_ssl}
                      onChange={e => setEmailDraft({ ...emailDraft, smtp_ssl: e.target.checked })}
                    />
                    SMTP SSL
                  </label>
                </div>
              </div>
              <div className="flex justify-end">
                <button
                  type="submit"
                  className="px-3.5 py-1.5 rounded-lg bg-violet-600 hover:bg-violet-700 text-white text-xs font-semibold cursor-pointer"
                >
                  Salva casella email
                </button>
              </div>
            </form>
          )}

          <div className="space-y-2">
            {emailAccounts.map(acc => (
              <div key={acc.id} className="bg-white border border-[#E2DDD4] rounded-xl p-2.5 flex items-center justify-between gap-2 flex-wrap">
                <div className="min-w-0">
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="text-xs font-semibold text-zinc-800">{acc.email_address}</span>
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-[#EFECE6] text-zinc-600 uppercase">{acc.provider}</span>
                    <span className={`text-[10px] px-1.5 py-0.5 rounded ${acc.enabled ? 'bg-emerald-50 text-emerald-700' : 'bg-zinc-100 text-zinc-500'}`}>
                      {acc.enabled ? 'Attivo' : 'Disattivo'}
                    </span>
                  </div>
                  <div className="text-[11px] text-zinc-500 font-mono truncate">
                    IMAP {acc.imap_host}:{acc.imap_port} · SMTP {acc.smtp_host || '-'}:{acc.smtp_port}
                  </div>
                  {acc.last_error && <div className="text-[11px] text-red-700 mt-0.5">{acc.last_error}</div>}
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    onClick={() => void handleTestEmail(acc.id)}
                    disabled={emailTestingId === acc.id}
                    className="px-2.5 py-1 rounded-lg bg-[#EFECE6] hover:bg-[#E5E0D6] text-[11px] text-zinc-800 cursor-pointer"
                  >
                    {emailTestingId === acc.id ? 'Test...' : 'Testa'}
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleToggleEmail(acc)}
                    className="px-2.5 py-1 rounded-lg bg-white border border-[#E2DDD4] hover:bg-[#F7F5F0] text-[11px] text-zinc-700 cursor-pointer"
                  >
                    {acc.enabled ? 'Disattiva' : 'Attiva'}
                  </button>
                  <button
                    type="button"
                    onClick={() => void handleDeleteEmail(acc.id)}
                    className="p-1.5 text-zinc-400 hover:text-red-700 cursor-pointer"
                    title="Rimuovi casella"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              </div>
            ))}
            {emailAccounts.length === 0 && !showEmailForm && (
              <p className="text-[11px] text-zinc-500 italic">Nessuna casella collegata. Aggiungi Gmail (App Password), Aruba, PEC o iCloud.</p>
            )}
          </div>
        </div>
      )}

      {/* TAB 2: SAMSUNG HEALTH & ANDROID HEALTH CONNECT */}
      {subTab === 'health' && (
        <div className="bg-[#F7F5F0] border border-[#E2DDD4] rounded-2xl p-3 space-y-3">
          <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
            {/* Import Export Samsung Health */}
            <div className="bg-white border border-[#E2DDD4] rounded-xl p-3 space-y-2">
              <div className="text-xs font-semibold text-zinc-800">1. Importa Export Samsung Health (.zip / .csv / .json)</div>
              <p className="text-[11px] text-zinc-600">
                Su Samsung Health: <em>Impostazioni → Scarica i dati personali</em>, poi carica qui lo ZIP o i CSV (passi, sonno, battito, peso, allenamenti).
              </p>
              <div className="flex items-center gap-2 flex-wrap">
                <button
                  type="button"
                  disabled={healthBusy}
                  onClick={() => healthFileRef.current?.click()}
                  className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-40 text-white text-xs font-medium cursor-pointer"
                >
                  <Upload className="h-3.5 w-3.5" />
                  {healthBusy ? 'Elaborazione...' : 'Carica Export Samsung Health'}
                </button>
                <input
                  ref={healthFileRef}
                  type="file"
                  accept=".zip,.csv,.json,application/zip,text/csv,application/json"
                  className="hidden"
                  onChange={e => {
                    const f = e.target.files?.[0];
                    e.target.value = '';
                    if (f) void handleHealthUpload(f);
                  }}
                />
                {healthSummary.total_records > 0 && (
                  <button
                    type="button"
                    disabled={healthBusy}
                    onClick={() => void handleClearHealth()}
                    className="px-2.5 py-1.5 rounded-lg border border-red-200 text-red-700 hover:bg-red-50 text-[11px] cursor-pointer"
                  >
                    Svuota dati
                  </button>
                )}
              </div>
            </div>

            {/* Bridge Android Health Connect */}
            <div className="bg-white border border-[#E2DDD4] rounded-xl p-3 space-y-2">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-zinc-800">
                  <Smartphone className="h-4 w-4 text-emerald-700" />
                  2. Sync Diretto Android Health Connect
                </div>
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-[#EFECE6] text-zinc-600 font-mono">
                  {hcAvailability === 'available' ? 'APK pronto' : hcAvailability === 'update_required' ? 'Aggiorna HC' : 'Solo da APK'}
                </span>
              </div>
              <p className="text-[11px] text-zinc-600">
                Collega Samsung Health a <strong>Health Connect</strong> nelle impostazioni del telefono, poi usa i pulsanti qui sotto dentro l&apos;APK OmniLocal.
              </p>
              {getDeviceBridge()?.syncHealthConnect ? (
                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => getDeviceBridge()?.requestHealthConnectPermissions()}
                    className="px-2.5 py-1.5 rounded-lg border border-emerald-300 bg-emerald-50 hover:bg-emerald-100 text-emerald-800 text-xs font-medium cursor-pointer"
                  >
                    {hcPermsGranted ? 'Permessi attivi ✓' : 'Concedi permessi'}
                  </button>
                  <button
                    type="button"
                    disabled={healthBusy}
                    onClick={() => {
                      setHealthBusy(true);
                      setStatusBanner(null);
                      getDeviceBridge()?.syncHealthConnect(30);
                    }}
                    className="px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 disabled:opacity-40 text-white text-xs font-semibold cursor-pointer"
                  >
                    {healthBusy ? 'Lettura dal telefono...' : 'Sincronizza ultimi 30 giorni'}
                  </button>
                </div>
              ) : (
                <p className="text-[11px] text-zinc-500 italic">
                  Apri questa pagina dall&apos;APK Android installato sul telefono per usare la sincronizzazione automatica con Health Connect.
                </p>
              )}
            </div>
          </div>

          {/* Metriche importate */}
          {healthSummary.total_records > 0 ? (
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2">
              {Object.entries(healthSummary.metrics).map(([k, m]) => (
                <div key={k} className="bg-white border border-[#E2DDD4] rounded-xl p-2.5 space-y-0.5">
                  <div className="text-[10px] uppercase tracking-wider text-zinc-500 font-semibold">{m.label}</div>
                  <div className="text-sm font-bold text-zinc-900">
                    {k === 'steps' && m.daily_avg != null
                      ? `${Math.round(m.daily_avg)} /g`
                      : m.latest_value != null
                        ? `${m.latest_value} ${m.unit || ''}`
                        : m.latest_text || '-'}
                  </div>
                  <div className="text-[10px] text-zinc-500">{m.count} record</div>
                </div>
              ))}
            </div>
          ) : (
            <p className="text-[11px] text-zinc-500 italic">
              Nessun dato biometrico salvato. Carica un export Samsung Health o sincronizza da Health Connect sull&apos;APK.
            </p>
          )}
        </div>
      )}

      {/* TAB 3: SERVER MCP UNIVERSALI */}
      {subTab === 'mcp' && (
        <div className="bg-[#F7F5F0] border border-[#E2DDD4] rounded-2xl p-3 space-y-3">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <div className="text-[11px] text-zinc-600">
              Supporta server <code className="font-mono">stdio</code> (<code className="font-mono">npx</code>, <code className="font-mono">uvx</code>, <code className="font-mono">python</code>) e remoti <code className="font-mono">HTTP / SSE</code>. Scegli quali domini possono usare ciascun MCP.
            </div>
            <button
              type="button"
              onClick={() => setShowMcpForm(v => !v)}
              className="flex items-center gap-1 px-3 py-1.5 rounded-xl bg-blue-600 hover:bg-blue-700 text-white text-xs font-medium cursor-pointer"
            >
              <Plus className="h-3.5 w-3.5" />
              {showMcpForm ? 'Chiudi modulo' : 'Aggiungi MCP'}
            </button>
          </div>

          {showMcpForm && (
            <form onSubmit={handleSaveMcp} className="bg-white border border-[#E2DDD4] rounded-xl p-3 space-y-2.5">
              <div className="flex flex-wrap gap-1">
                {mcpPresets.map(p => (
                  <button
                    key={p.id}
                    type="button"
                    onClick={() => applyMcpPreset(p.id)}
                    className="px-2.5 py-1 rounded-full text-[11px] border bg-[#F7F5F0] border-[#E2DDD4] hover:border-blue-400 text-zinc-700 cursor-pointer"
                  >
                    {p.label}
                  </button>
                ))}
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                <input
                  type="text"
                  required
                  value={mcpDraft.name}
                  onChange={e => setMcpDraft({ ...mcpDraft, name: e.target.value })}
                  placeholder="Nome MCP (es. Home Assistant)"
                  className="bg-[#F7F5F0] border border-[#E2DDD4] rounded-lg px-2.5 py-1.5 text-xs"
                />
                <select
                  value={mcpDraft.transport}
                  onChange={e => setMcpDraft({ ...mcpDraft, transport: e.target.value })}
                  className="bg-[#F7F5F0] border border-[#E2DDD4] rounded-lg px-2.5 py-1.5 text-xs"
                >
                  <option value="stdio">Locale (stdio: npx / uvx / python)</option>
                  <option value="http">Remoto (Streamable HTTP / fallback SSE)</option>
                  <option value="sse">Remoto (SSE esplicito)</option>
                </select>
                <label className="flex items-center gap-2 text-xs text-zinc-700 px-2">
                  <input
                    type="checkbox"
                    checked={mcpDraft.read_only}
                    onChange={e => setMcpDraft({ ...mcpDraft, read_only: e.target.checked })}
                  />
                  <span>Sola lettura (consigliato)</span>
                </label>
              </div>

              {mcpDraft.transport === 'stdio' ? (
                <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
                  <input
                    type="text"
                    required
                    value={mcpDraft.command}
                    onChange={e => setMcpDraft({ ...mcpDraft, command: e.target.value })}
                    placeholder="Comando (es. npx, uvx, python)"
                    className="bg-[#F7F5F0] border border-[#E2DDD4] rounded-lg px-2.5 py-1.5 text-xs font-mono"
                  />
                  <input
                    type="text"
                    value={mcpDraft.argsText}
                    onChange={e => setMcpDraft({ ...mcpDraft, argsText: e.target.value })}
                    placeholder="Argomenti (es. -y @cocal/google-calendar-mcp)"
                    className="sm:col-span-2 bg-[#F7F5F0] border border-[#E2DDD4] rounded-lg px-2.5 py-1.5 text-xs font-mono"
                  />
                  <textarea
                    rows={2}
                    value={mcpDraft.envJson}
                    onChange={e => setMcpDraft({ ...mcpDraft, envJson: e.target.value })}
                    placeholder='Variabili Env JSON opzionali (cifrate): {"TOKEN": "..."}'
                    className="sm:col-span-3 bg-[#F7F5F0] border border-[#E2DDD4] rounded-lg px-2.5 py-1.5 text-xs font-mono"
                  />
                </div>
              ) : (
                <div className="space-y-2">
                  <input
                    type="url"
                    required
                    value={mcpDraft.url}
                    onChange={e => setMcpDraft({ ...mcpDraft, url: e.target.value })}
                    placeholder="URL MCP (es. http://homeassistant.local:8123/mcp_server/sse)"
                    className="w-full bg-[#F7F5F0] border border-[#E2DDD4] rounded-lg px-2.5 py-1.5 text-xs font-mono"
                  />
                  <textarea
                    rows={2}
                    value={mcpDraft.headersJson}
                    onChange={e => setMcpDraft({ ...mcpDraft, headersJson: e.target.value })}
                    placeholder='Headers JSON opzionali (cifrati): {"Authorization": "Bearer ..."}'
                    className="w-full bg-[#F7F5F0] border border-[#E2DDD4] rounded-lg px-2.5 py-1.5 text-xs font-mono"
                  />
                </div>
              )}

              <div className="space-y-1">
                <div className="text-[11px] font-semibold text-zinc-700">Agenti / Domini autorizzati:</div>
                <div className="flex flex-wrap gap-1.5">
                  {DOMAIN_OPTIONS.map(d => {
                    const active = mcpDraft.allowed_domains.includes(d.id);
                    return (
                      <button
                        key={d.id}
                        type="button"
                        onClick={() => toggleMcpDomain(d.id)}
                        className={`px-2 py-0.5 rounded-full text-[11px] border cursor-pointer ${
                          active ? 'bg-blue-50 border-blue-400 text-blue-800 font-semibold' : 'bg-[#F7F5F0] border-[#E2DDD4] text-zinc-600'
                        }`}
                      >
                        {d.label}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="flex justify-end">
                <button
                  type="submit"
                  className="px-3.5 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-semibold cursor-pointer"
                >
                  Salva e Scopri Tool
                </button>
              </div>
            </form>
          )}

          <div className="space-y-2">
            {mcpServers.map(srv => {
              const isExpanded = expandedMcpId === srv.id;
              return (
                <div key={srv.id} className="bg-white border border-[#E2DDD4] rounded-xl p-2.5 space-y-2">
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="text-xs font-semibold text-zinc-800">{srv.name}</span>
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-[#EFECE6] text-zinc-600 uppercase font-mono">{srv.transport}</span>
                        <span className="text-[10px] px-1.5 py-0.5 rounded bg-blue-50 text-blue-700 font-mono">
                          {srv.tools.length} tool
                        </span>
                        <span className={`inline-flex items-center gap-1 text-[10px] px-1.5 py-0.5 rounded ${srv.read_only ? 'bg-emerald-50 text-emerald-700' : 'bg-amber-50 text-amber-800'}`}>
                          {srv.read_only ? <Lock className="h-2.5 w-2.5" /> : <ShieldCheck className="h-2.5 w-2.5" />}
                          {srv.read_only ? 'Sola lettura' : 'Scrittura con conferma'}
                        </span>
                      </div>
                      <div className="text-[11px] text-zinc-500 font-mono truncate">
                        {srv.transport === 'stdio' ? `${srv.command} ${(srv.args || []).join(' ')}` : srv.url} · domini: {(srv.allowed_domains || ['*']).join(', ')}
                      </div>
                      {srv.last_error && <div className="text-[11px] text-red-700 mt-0.5">{srv.last_error}</div>}
                    </div>
                    <div className="flex items-center gap-1.5 shrink-0 flex-wrap">
                      <button
                        type="button"
                        onClick={() => void handleSyncMcp(srv.id)}
                        disabled={mcpSyncingId === srv.id}
                        className="px-2.5 py-1 rounded-lg bg-[#EFECE6] hover:bg-[#E5E0D6] text-[11px] text-zinc-800 cursor-pointer"
                      >
                        {mcpSyncingId === srv.id ? 'Sync...' : 'Test & Scopri'}
                      </button>
                      <button
                        type="button"
                        onClick={() => void handlePatchMcp(srv, { read_only: !srv.read_only })}
                        className="px-2 py-1 rounded-lg bg-white border border-[#E2DDD4] hover:bg-[#F7F5F0] text-[11px] text-zinc-700 cursor-pointer"
                      >
                        {srv.read_only ? 'Sblocca scrittura' : 'Blocca lettura'}
                      </button>
                      <button
                        type="button"
                        onClick={() => void handlePatchMcp(srv, { enabled: !srv.enabled })}
                        className="px-2 py-1 rounded-lg bg-white border border-[#E2DDD4] hover:bg-[#F7F5F0] text-[11px] text-zinc-700 cursor-pointer"
                      >
                        {srv.enabled ? 'Disattiva' : 'Attiva'}
                      </button>
                      {srv.tools.length > 0 && (
                        <button
                          type="button"
                          onClick={() => setExpandedMcpId(isExpanded ? null : srv.id)}
                          className="p-1 text-zinc-500 hover:text-zinc-800 cursor-pointer"
                          title="Mostra tool scoperti"
                        >
                          {isExpanded ? <ChevronUp className="h-4 w-4" /> : <ChevronDown className="h-4 w-4" />}
                        </button>
                      )}
                      <button
                        type="button"
                        onClick={() => void handleDeleteMcp(srv.id)}
                        className="p-1.5 text-zinc-400 hover:text-red-700 cursor-pointer"
                        title="Elimina MCP"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>

                  {isExpanded && srv.tools.length > 0 && (
                    <div className="pt-2 border-t border-[#E2DDD4] grid grid-cols-1 sm:grid-cols-2 gap-1.5">
                      {srv.tools.map(t => (
                        <div key={t.openai_name} className="bg-[#F7F5F0] rounded-lg px-2 py-1 text-[11px]">
                          <div className="flex items-center gap-1.5">
                            <code className="font-mono font-semibold text-zinc-800">{t.raw_name}</code>
                            {t.mutative && <span className="text-[9px] px-1 rounded bg-amber-100 text-amber-800">mutativo</span>}
                          </div>
                          {t.description && <div className="text-zinc-600 line-clamp-2">{t.description}</div>}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
            {mcpServers.length === 0 && !showMcpForm && (
              <p className="text-[11px] text-zinc-500 italic">
                Nessun server MCP configurato. Aggiungi Home Assistant, Google Calendar o un MCP custom con i preset sopra.
              </p>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
