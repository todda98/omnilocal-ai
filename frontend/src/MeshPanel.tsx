import React, { useEffect, useState } from 'react';
import { Radio, ShieldCheck, Coins, Play, Square, RefreshCw, Send } from 'lucide-react';

interface MeshPanelProps {
  getApi: (path: string) => string;
}

export const MeshPanel: React.FC<MeshPanelProps> = ({ getApi }) => {
  const [meshStatus, setMeshStatus] = useState<any>(null);
  const [peers, setPeers] = useState<any[]>([]);
  const [relayUrl, setRelayUrl] = useState<string>('ws://127.0.0.1:8000/ws/mesh/worker');
  const [workerMode, setWorkerMode] = useState<'auto' | 'llm' | 'media'>('auto');
  const [busy, setBusy] = useState(false);
  const [testPrompt, setTestPrompt] = useState('Ciao, rispondi in 1 riga confermando E2EE attiva.');
  const [testOutput, setTestOutput] = useState<string | null>(null);

  const refresh = async () => {
    try {
      const [sRes, pRes] = await Promise.all([
        fetch(getApi('/api/mesh/status')),
        fetch(getApi('/api/mesh/peers')),
      ]);
      if (sRes.ok) {
        const s = await sRes.json();
        setMeshStatus(s);
        if (s.worker?.relay_url) setRelayUrl(s.worker.relay_url);
      }
      if (pRes.ok) {
        const p = await pRes.json();
        setPeers(p.peers || []);
      }
    } catch {
      // ignore polling error
    }
  };

  useEffect(() => {
    refresh();
  }, []);

  const toggleWorker = async () => {
    setBusy(true);
    try {
      const running = Boolean(meshStatus?.worker?.running);
      if (running) {
        await fetch(getApi('/api/mesh/worker/stop'), { method: 'POST' });
      } else {
        await fetch(getApi('/api/mesh/worker/start'), {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ relay_url: relayUrl.trim(), worker_mode: workerMode }),
        });
      }
      setTimeout(refresh, 700);
    } finally {
      setBusy(false);
    }
  };

  const runE2eeTest = async () => {
    if (!testPrompt.trim()) return;
    setBusy(true);
    setTestOutput('Invio job cifrato X25519 al peer Mesh...');
    try {
      const res = await fetch(getApi('/api/mesh/dispatch'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          kind: 'llm_chat',
          payload: {
            messages: [{ role: 'user', content: testPrompt.trim() }],
            max_tokens: 128,
            temperature: 0.4,
          },
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        setTestOutput(`Errore: ${data.detail || 'Impossibile completare job Mesh'}`);
      } else {
        setTestOutput(
          `[${data.worker_gpu} • ${data.points_settled} pts]\n${data.result?.content || ''}`
        );
        refresh();
      }
    } catch (e: any) {
      setTestOutput(`Errore: ${e?.message || e}`);
    } finally {
      setBusy(false);
    }
  };

  const worker = meshStatus?.worker || {};
  const ledger = meshStatus?.ledger || {};

  return (
    <div className="space-y-3 p-4 rounded-xl bg-[#F7F5F0] border border-[#E2DDD4]">
      <div className="flex items-center justify-between border-b border-[#E2DDD4] pb-2">
        <div className="flex items-center gap-2">
          <Radio className="h-4 w-4 text-blue-600" />
          <span className="text-xs font-semibold text-zinc-900">Community GPU Mesh & Compute Points (E2EE)</span>
        </div>
        <div className="flex items-center gap-2">
          <span className="px-2 py-0.5 rounded-full bg-amber-600/10 border border-amber-600/25 text-amber-800 text-[10px] font-semibold flex items-center gap-1">
            <Coins className="h-3 w-3" />
            {ledger.points_balance ?? 100} pts
          </span>
          <span
            className={`text-[10px] font-semibold px-2 py-0.5 rounded-full ${
              worker.connected
                ? 'bg-emerald-600/12 text-emerald-800 border border-emerald-600/25'
                : 'bg-[#EFECE6] text-zinc-600 border border-[#D6D0C4]'
            }`}
          >
            {worker.connected ? 'Tunnel Attivo' : 'Offline'}
          </span>
        </div>
      </div>

      <div className="text-[11px] text-zinc-600 flex flex-wrap items-center gap-2">
        <span className="flex items-center gap-1 text-blue-700 font-medium">
          <ShieldCheck className="h-3.5 w-3.5" /> X25519 + AES-256-GCM Blind Relay
        </span>
        <span>•</span>
        <span>Ruolo: <strong className="text-zinc-900">{worker.role || 'node'}</strong></span>
        <span>•</span>
        <span>Peer online: <strong className="text-zinc-900">{peers.length}</strong></span>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-4 gap-2">
        <input
          type="text"
          value={relayUrl}
          onChange={e => setRelayUrl(e.target.value)}
          placeholder="ws://127.0.0.1:8000/ws/mesh/worker"
          className="sm:col-span-2 bg-white border border-[#D6D0C4] rounded-lg px-2.5 py-1.5 text-xs text-zinc-900 focus:outline-none focus:border-blue-600"
        />
        <select
          value={workerMode}
          onChange={e => setWorkerMode(e.target.value as any)}
          className="bg-white border border-[#D6D0C4] rounded-lg px-2 py-1.5 text-xs text-zinc-900 focus:outline-none focus:border-blue-600"
        >
          <option value="auto">LLM + Media</option>
          <option value="llm">Solo LLM</option>
          <option value="media">Solo Media</option>
        </select>
        <div className="flex gap-1.5">
          <button
            type="button"
            disabled={busy}
            onClick={toggleWorker}
            className={`flex-1 px-2.5 py-1.5 rounded-lg text-xs font-medium border flex items-center justify-center gap-1 cursor-pointer disabled:opacity-40 ${
              worker.running
                ? 'bg-red-600/10 border-red-600/30 text-red-700 hover:bg-red-600/20'
                : 'bg-blue-600/10 border-blue-600/30 text-blue-700 hover:bg-blue-600/20'
            }`}
          >
            {worker.running ? <Square className="h-3 w-3" /> : <Play className="h-3 w-3" />}
            <span>{worker.running ? 'Stop' : 'Connetti'}</span>
          </button>
          <button
            type="button"
            onClick={refresh}
            className="px-2 py-1.5 rounded-lg bg-white border border-[#D6D0C4] text-zinc-600 hover:text-zinc-900 cursor-pointer"
            title="Aggiorna Mesh"
          >
            <RefreshCw className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {peers.length > 0 && (
        <div className="space-y-1.5">
          {peers.map(p => (
            <div key={p.node_id} className="flex items-center justify-between p-2 rounded-lg bg-white border border-[#E2DDD4] text-[11px]">
              <div className="min-w-0">
                <div className="font-medium text-zinc-900 truncate">{p.gpu_name} ({p.vram_gb} GB)</div>
                <div className="text-[10px] text-zinc-500 truncate">{p.node_id} • {(p.capabilities || []).join(', ')}</div>
              </div>
              <span className="text-[10px] text-emerald-700 font-mono shrink-0 font-semibold">
                {p.jobs_served || 0} job • {p.points_balance || 0} pts
              </span>
            </div>
          ))}
        </div>
      )}

      {peers.length > 0 && (
        <div className="pt-2 border-t border-[#E2DDD4] space-y-2">
          <div className="flex gap-1.5">
            <input
              type="text"
              value={testPrompt}
              onChange={e => setTestPrompt(e.target.value)}
              className="flex-1 bg-white border border-[#D6D0C4] rounded-lg px-2.5 py-1 text-[11px] text-zinc-900 focus:outline-none focus:border-blue-600"
            />
            <button
              type="button"
              disabled={busy}
              onClick={runE2eeTest}
              className="px-2.5 py-1 rounded-lg bg-blue-600/10 hover:bg-blue-600/20 border border-blue-600/30 text-blue-700 text-[11px] font-semibold flex items-center gap-1 cursor-pointer disabled:opacity-40"
            >
              <Send className="h-3 w-3" /> Test E2EE
            </button>
          </div>
          {testOutput && (
            <div className="p-2 rounded-lg bg-white border border-[#E2DDD4] text-[11px] text-zinc-700 whitespace-pre-wrap font-mono">
              {testOutput}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
