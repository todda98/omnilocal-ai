import React, { useState } from 'react';
import { Search, Download, Sparkles, Flame, Cpu, CheckCircle2, AlertTriangle, Loader2 } from 'lucide-react';

export interface DiscoveredHubModel {
  id: string;
  name: string;
  author: string;
  kind: 'llm' | 'image';
  downloads: number;
  likes: number;
  params_b?: number | null;
  est_vram_gb: number;
  recommended_file?: string;
  arch: string;
  pipeline?: string | null;
  is_turbo?: boolean;
  is_downloaded: boolean;
  fit_tier: 'optimal' | 'tight' | 'heavy';
  fit_score: number;
  fit_label: string;
}

interface ModelDiscoverBarProps {
  kind: 'llm' | 'image';
  getApi: (path: string) => string;
  hwLabel?: string;
  onLlmDownloaded?: () => void;
  onImageModelSelected?: (repoId: string, isTurbo?: boolean) => void;
}

function formatDownloads(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}k`;
  return String(n);
}

export const ModelDiscoverBar: React.FC<ModelDiscoverBarProps> = ({
  kind,
  getApi,
  hwLabel,
  onLlmDownloaded,
  onImageModelSelected,
}) => {
  const [query, setQuery] = useState('');
  const [sort, setSort] = useState<'recommended' | 'downloads'>('recommended');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [results, setResults] = useState<DiscoveredHubModel[]>([]);
  const [hwInfo, setHwInfo] = useState<{ name: string; capacity_gb: number } | null>(null);
  const [opened, setOpened] = useState(false);
  const [dlState, setDlState] = useState<any>(null);
  const [addingId, setAddingId] = useState<string | null>(null);

  const runSearch = async (targetQuery = query, targetSort = sort) => {
    setLoading(true);
    setError(null);
    setOpened(true);
    try {
      const qs = new URLSearchParams({
        kind,
        q: targetQuery.trim(),
        sort: targetSort,
      });
      const res = await fetch(getApi(`/api/models/discover?${qs.toString()}`));
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `Errore HTTP ${res.status}`);
      }
      const data = await res.json();
      setResults(data.models || []);
      setHwInfo(data.hw || null);
    } catch (e: any) {
      setError(e?.message || 'Errore ricerca su Hugging Face Hub');
    } finally {
      setLoading(false);
    }
  };

  const handleDownloadLlm = async (m: DiscoveredHubModel) => {
    if (!m.recommended_file) return;
    setAddingId(m.id);
    try {
      await fetch(getApi('/api/models/download'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          model_id: m.id,
          repo_id: m.id,
          filename: m.recommended_file,
          size_gb: m.est_vram_gb,
        }),
      });
      const poll = setInterval(async () => {
        try {
          const r = await fetch(getApi('/api/models/download/status'));
          if (r.ok) {
            const st = await r.json();
            setDlState(st);
            if (st.status !== 'downloading') {
              clearInterval(poll);
              setAddingId(null);
              if (st.status === 'done') {
                setResults(prev => prev.map(x => (x.id === m.id ? { ...x, is_downloaded: true } : x)));
                onLlmDownloaded?.();
              }
            }
          }
        } catch {
          clearInterval(poll);
          setAddingId(null);
        }
      }, 1500);
    } catch {
      setAddingId(null);
    }
  };

  const handleAddImageRepo = async (m: DiscoveredHubModel) => {
    setAddingId(m.id);
    try {
      const res = await fetch(getApi('/api/media/custom-models'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          repo_id: m.id,
          est_gb: m.est_vram_gb,
          arch: m.arch,
          is_turbo: Boolean(m.is_turbo),
        }),
      });
      if (res.ok) {
        onImageModelSelected?.(m.id, m.is_turbo);
      }
    } finally {
      setAddingId(null);
    }
  };

  const accent = kind === 'image' ? 'purple' : 'emerald';

  return (
    <div className="rounded-xl border border-[#E2DDD4] bg-[#F7F5F0] p-3 space-y-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-zinc-800">
          <Sparkles className={`h-3.5 w-3.5 text-${accent}-400`} />
          <span>
            {kind === 'llm' ? 'Esplora & Scarica Modelli Chat (HF Hub)' : 'Esplora Modelli Immagine (HF Hub)'}
          </span>
        </div>
        <span className="text-[10px] text-zinc-600 flex items-center gap-1">
          <Cpu className="h-3 w-3 text-zinc-500" />
          Target HW: <strong className="text-zinc-800">{hwInfo?.name || hwLabel || 'GPU Host'}</strong>
          {hwInfo ? ` (${hwInfo.capacity_gb} GB)` : ''}
        </span>
      </div>

      <form
        onSubmit={e => {
          e.preventDefault();
          runSearch(query, sort);
        }}
        className="flex flex-wrap gap-2"
      >
        <div className="relative flex-1 min-w-[180px]">
          <Search className="h-3.5 w-3.5 text-zinc-500 absolute left-2.5 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            value={query}
            onChange={e => setQuery(e.target.value)}
            placeholder={
              kind === 'llm'
                ? 'Cerca GGUF su HF (es. Qwen3, Llama, Gemma, DeepSeek)...'
                : 'Cerca Diffusers su HF (es. RealVisXL, Flux, Anime, Pony)...'
            }
            className="w-full bg-white border border-[#E2DDD4] rounded-lg pl-8 pr-3 py-1.5 text-xs text-zinc-900 placeholder-zinc-400 focus:outline-none focus:border-blue-600"
          />
        </div>
        <button
          type="submit"
          disabled={loading}
          className={`px-3 py-1.5 rounded-lg text-xs font-medium border transition-colors cursor-pointer disabled:opacity-50 ${
            kind === 'image'
              ? 'bg-[#2563EB]/25 hover:bg-[#2563EB]/35 border-blue-600/40 text-blue-700'
              : 'bg-emerald-600/25 hover:bg-emerald-600/35 border-emerald-500/40 text-emerald-700'
          }`}
        >
          {loading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : 'Cerca'}
        </button>
      </form>

      <div className="flex flex-wrap items-center gap-1.5">
        <button
          type="button"
          onClick={() => {
            setSort('recommended');
            runSearch(query, 'recommended');
          }}
          className={`px-2.5 py-1 rounded-md text-[10px] font-medium border flex items-center gap-1 cursor-pointer ${
            sort === 'recommended' && opened
              ? 'bg-emerald-500/20 border-emerald-500/40 text-emerald-700'
              : 'bg-white border-[#E2DDD4] text-zinc-600 hover:text-zinc-800'
          }`}
        >
          <Sparkles className="h-3 w-3" />
          <span>Consigliati per il tuo HW</span>
        </button>
        <button
          type="button"
          onClick={() => {
            setSort('downloads');
            runSearch(query, 'downloads');
          }}
          className={`px-2.5 py-1 rounded-md text-[10px] font-medium border flex items-center gap-1 cursor-pointer ${
            sort === 'downloads' && opened
              ? 'bg-amber-500/20 border-amber-500/40 text-amber-700'
              : 'bg-white border-[#E2DDD4] text-zinc-600 hover:text-zinc-800'
          }`}
        >
          <Flame className="h-3 w-3" />
          <span>Più scaricati ora</span>
        </button>
        {opened && (
          <button
            type="button"
            onClick={() => setOpened(false)}
            className="ml-auto text-[10px] text-zinc-500 hover:text-zinc-700"
          >
            Chiudi
          </button>
        )}
      </div>

      {dlState?.status === 'downloading' && kind === 'llm' && (
        <div className="p-2 rounded-lg bg-emerald-50/80 border border-emerald-500/30 text-[11px] text-emerald-700 font-mono">
          {dlState.message || `Download ${dlState.progress_pct}%`}
        </div>
      )}

      {error && (
        <div className="p-2 rounded-lg bg-red-50/80 border border-red-500/30 text-[11px] text-red-700">
          {error}
        </div>
      )}

      {opened && !loading && results.length === 0 && !error && (
        <div className="text-[11px] text-zinc-500 py-2">Nessun modello compatibile trovato per questa ricerca.</div>
      )}

      {opened && results.length > 0 && (
        <div className="max-h-72 overflow-y-auto space-y-1.5 pr-1">
          {results.map(m => {
            const fitBadge =
              m.fit_tier === 'optimal'
                ? 'bg-emerald-500/15 text-emerald-700 border-emerald-500/30'
                : m.fit_tier === 'tight'
                ? 'bg-amber-500/15 text-amber-700 border-amber-500/30'
                : 'bg-red-500/15 text-red-700 border-red-500/30';
            return (
              <div
                key={m.id}
                className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 p-2.5 rounded-lg bg-white border border-[#E2DDD4] text-[11px]"
              >
                <div className="min-w-0 space-y-1">
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className="font-semibold text-zinc-900 truncate">{m.name}</span>
                    <span className="px-1.5 py-0.5 rounded bg-[#EFECE6] text-zinc-700 text-[9px] font-mono">
                      {m.arch}
                    </span>
                    <span className="text-[10px] text-zinc-600">↓ {formatDownloads(m.downloads)}</span>
                    {m.params_b && <span className="text-[10px] text-zinc-500">{m.params_b}B</span>}
                  </div>
                  <div className="text-[10px] text-zinc-500 truncate">
                    {m.id}
                    {m.recommended_file ? ` • ${m.recommended_file}` : ''}
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <span className={`px-1.5 py-0.5 rounded border text-[9px] font-medium ${fitBadge}`}>
                      {m.fit_tier === 'heavy' && <AlertTriangle className="h-2.5 w-2.5 inline mr-1" />}
                      {m.fit_label}
                    </span>
                  </div>
                </div>

                <div className="shrink-0 flex items-center gap-1.5">
                  {m.is_downloaded ? (
                    <span className="px-2 py-1 rounded-lg bg-emerald-500/15 text-emerald-700 border border-emerald-500/30 text-[10px] flex items-center gap-1">
                      <CheckCircle2 className="h-3 w-3" /> Pronto
                    </span>
                  ) : kind === 'llm' ? (
                    <button
                      type="button"
                      disabled={Boolean(addingId)}
                      onClick={() => handleDownloadLlm(m)}
                      className="px-2.5 py-1 rounded-lg bg-emerald-600/25 hover:bg-emerald-600/35 border border-emerald-500/40 text-emerald-700 text-[10px] font-medium flex items-center gap-1 cursor-pointer disabled:opacity-40"
                    >
                      <Download className="h-3 w-3" />
                      <span>{addingId === m.id ? 'Download...' : 'Scarica'}</span>
                    </button>
                  ) : (
                    <button
                      type="button"
                      disabled={Boolean(addingId)}
                      onClick={() => handleAddImageRepo(m)}
                      className="px-2.5 py-1 rounded-lg bg-[#2563EB]/25 hover:bg-[#2563EB]/35 border border-blue-600/40 text-blue-700 text-[10px] font-medium flex items-center gap-1 cursor-pointer disabled:opacity-40"
                    >
                      <Download className="h-3 w-3" />
                      <span>{addingId === m.id ? 'Aggiunta...' : 'Aggiungi & Usa'}</span>
                    </button>
                  )}
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
};
