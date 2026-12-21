import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeft,
  BookOpen,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Cpu,
  Download,
  ExternalLink,
  Eye,
  FolderOpen,
  HardDrive,
  Heart,
  Image as ImageIcon,
  Layers,
  Loader2,
  Play,
  RefreshCw,
  Search,
  Sparkles,
  X,
  Zap,
} from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import type { GlobalSettings, ImageModel, ModelItem, ServerStatus } from '../types';
import type { ApiUrlResolver } from '../lib/api';

interface HubVariant {
  filename: string;
  size_gb?: number | null;
  trunk_gb?: number | null;
  shard_count?: number;
  est_vram_gb?: number;
  quant?: string;
  quality?: string;
  note?: string;
  fit_tier?: 'optimal' | 'tight' | 'heavy';
  fit_label?: string;
  is_downloaded?: boolean;
}

interface HubRepoDetail {
  repo_id: string;
  name: string;
  author: string;
  revision: string;
  branches: string[];
  downloads: number;
  likes: number;
  pipeline_tag?: string | null;
  last_modified?: string | null;
  license?: string | null;
  base_model?: string | null;
  tags: string[];
  arch: string;
  context_length?: number | null;
  params_b?: number | null;
  readme: string;
  variants: HubVariant[];
  mmproj_file?: string | null;
  aux_files: string[];
}

interface HubModelItem {
  id: string;
  name: string;
  author: string;
  kind: 'llm' | 'image';
  downloads: number;
  likes: number;
  params_b?: number | null;
  est_vram_gb: number;
  recommended_file?: string;
  available_files?: string[];
  mmproj_file?: string | null;
  aux_files?: string[];
  is_vision?: boolean;
  arch: string;
  pipeline?: string | null;
  last_modified?: string | null;
  context_length?: number | null;
  is_turbo?: boolean;
  is_downloaded: boolean;
  fit_tier: 'optimal' | 'tight' | 'heavy';
  fit_score: number;
  fit_label: string;
}

interface ModelHubViewProps {
  getApi: ApiUrlResolver;
  status: ServerStatus | null;
  settings: GlobalSettings;
  gpuTelemetry: any;
  serverGpuName: string;
  models: ModelItem[];
  imageModels: ImageModel[];
  ggufCatalog: any[];
  ggufDownload: any;
  setGgufDownload: (d: any) => void;
  isLoadingModel: boolean;
  onFetchGgufCatalog: () => void;
  onFetchModels: () => void;
  onLoadModelToGpu: (modelId: string, modelPath?: string) => void;
  onUnloadGpuAll: () => void;
  onOpenImageModelInStudio: (repoId: string, isTurbo?: boolean) => void;
}

function fmtCompact(n: number): string {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`;
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`;
  return String(n || 0);
}

function fmtPipeline(p?: string | null): string {
  if (!p) return 'GGUF';
  if (p === 'image-text-to-text') return 'Image Text To Text';
  if (p === 'text-generation') return 'Text Generation';
  if (p === 'any-to-any') return 'Any To Any';
  if (p === 'text-to-image') return 'Text To Image';
  return p;
}

function modelFamilyAvatar(name: string, author: string): { letter: string; cls: string } {
  const s = `${name} ${author}`.toLowerCase();
  if (s.includes('qwen')) return { letter: 'Q', cls: 'bg-indigo-600/15 text-indigo-600 dark:text-indigo-300 border-indigo-500/30' };
  if (s.includes('deepseek')) return { letter: 'D', cls: 'bg-blue-600/15 text-blue-600 dark:text-blue-300 border-blue-500/30' };
  if (s.includes('gemma') || s.includes('google')) return { letter: 'G', cls: 'bg-emerald-600/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30' };
  if (s.includes('llama') || s.includes('meta')) return { letter: 'L', cls: 'bg-sky-600/15 text-sky-700 dark:text-sky-300 border-sky-500/30' };
  if (s.includes('flux') || s.includes('sdxl') || s.includes('z-image')) return { letter: 'F', cls: 'bg-amber-600/15 text-amber-700 dark:text-amber-300 border-amber-500/30' };
  if (s.includes('minimax') || s.includes('mistral')) return { letter: 'M', cls: 'bg-rose-600/15 text-rose-700 dark:text-rose-300 border-rose-500/30' };
  const ch = (name || author || 'M').trim().charAt(0).toUpperCase() || 'M';
  return { letter: ch, cls: 'bg-[#F3F1EA] text-[var(--ol-accent)] border-[#ECE9E2]' };
}

export const ModelHubView: React.FC<ModelHubViewProps> = ({
  getApi,
  status,
  gpuTelemetry,
  serverGpuName,
  models,
  imageModels,
  ggufCatalog,
  ggufDownload,
  setGgufDownload,
  isLoadingModel,
  onFetchGgufCatalog,
  onFetchModels,
  onLoadModelToGpu,
  onUnloadGpuAll,
  onOpenImageModelInStudio,
}) => {
  const [subTab, setSubTab] = useState<'discover' | 'local'>('discover');
  const [kind, setKind] = useState<'llm' | 'image'>('llm');
  const [query, setQuery] = useState('');
  const [activeQuery, setActiveQuery] = useState('');
  const [sort, setSort] = useState<'recommended' | 'trending' | 'latest' | 'downloads' | 'likes'>('recommended');

  const [trending, setTrending] = useState<HubModelItem[]>([]);
  const [results, setResults] = useState<HubModelItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [hwInfo, setHwInfo] = useState<{ name: string; capacity_gb: number } | null>(null);

  // Stato selezione quantizzazione per singolo repo
  const [expandedRepo, setExpandedRepo] = useState<string | null>(null);
  const [repoRevDraft, setRepoRevDraft] = useState<Record<string, string>>({});
  const [repoFilesMap, setRepoFilesMap] = useState<
    Record<string, { variants: HubVariant[]; mmproj_file?: string | null; aux_files?: string[]; loading?: boolean; error?: string }>
  >({});
  const [selectedFileMap, setSelectedFileMap] = useState<Record<string, string>>({});
  const [addingId, setAddingId] = useState<string | null>(null);

  // Vista dettaglio modello (stile "< Back to Hub") con README e tabella quantizzazioni
  const [detailRepoId, setDetailRepoId] = useState<string | null>(null);
  const [detailData, setDetailData] = useState<HubRepoDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);

  // Cartella di destinazione download LLM (con G:\Modelli\LLM rilevata automaticamente)
  const [downloadTargets, setDownloadTargets] = useState<Array<{ path: string; label: string; free_gb?: number | null; is_default?: boolean }>>([]);
  const [selectedDownloadDir, setSelectedDownloadDir] = useState<string>('');
  const [customDirMode, setCustomDirMode] = useState(false);
  const [customDirDraft, setCustomDirDraft] = useState('');
  const [savingDir, setSavingDir] = useState(false);
  const [dirMsg, setDirMsg] = useState<string | null>(null);
  const [dirBarOpen, setDirBarOpen] = useState(false);

  const vramTotalGb = status?.gpu?.memory_total_mb ? Math.round(status.gpu.memory_total_mb / 1024) : 32;
  const vramFreeGb = status?.gpu?.memory_free_mb ? (status.gpu.memory_free_mb / 1024).toFixed(1) : String(vramTotalGb);
  const vramWarning = gpuTelemetry?.vram_warning || status?.gpu?.vram_warning;
  const cachedImagesCount = useMemo(() => imageModels.filter(m => m.is_cached).length, [imageModels]);
  const localCount = models.length + cachedImagesCount;

  const fetchHub = async (targetKind = kind, targetQuery = query, targetSort = sort) => {
    setLoading(true);
    setError(null);
    setActiveQuery(targetQuery.trim());
    try {
      const qs = new URLSearchParams({
        kind: targetKind,
        q: targetQuery.trim(),
        sort: targetSort,
      });
      const res = await fetch(getApi(`/api/models/discover?${qs.toString()}`));
      if (!res.ok) {
        if (res.status === 401) {
          throw new Error('Accesso API protetto da token (401). Configura il Token API in Impostazioni → Remoto e LAN.');
        }
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `Errore HTTP ${res.status}`);
      }
      const data = await res.json();
      setResults(data.models || []);
      setHwInfo(data.hw || null);
    } catch (e: any) {
      setError(e?.message || 'Errore connessione a Hugging Face Hub');
    } finally {
      setLoading(false);
    }
  };

  const fetchTrending = async (targetKind = kind) => {
    try {
      const qs = new URLSearchParams({ kind: targetKind, q: '', sort: 'trending' });
      const res = await fetch(getApi(`/api/models/discover?${qs.toString()}`));
      if (res.ok) {
        const data = await res.json();
        setTrending((data.models || []).slice(0, 8));
      }
    } catch {}
  };

  const fetchDownloadTargets = async () => {
    try {
      const r = await fetch(getApi('/api/models/download/dirs'));
      if (r.ok) {
        const d = await r.json();
        setDownloadTargets(d.candidates || []);
        if (d.default_dir) {
          setSelectedDownloadDir(prev => prev || d.default_dir);
          setCustomDirDraft(prev => prev || d.default_dir);
        }
      }
    } catch {}
  };

  const handleSaveDefaultDownloadDir = async (dirPath: string) => {
    const trimmed = dirPath.trim();
    if (!trimmed) return;
    setSavingDir(true);
    setDirMsg(null);
    try {
      const r = await fetch(getApi('/api/models/download/dirs'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ dest_dir: trimmed }),
      });
      const d = await r.json().catch(() => ({}));
      if (!r.ok) {
        setDirMsg(`⚠️ ${d.detail || 'Percorso non valido'}`);
      } else {
        setDownloadTargets(d.candidates || []);
        setSelectedDownloadDir(d.default_dir || trimmed);
        setCustomDirDraft(d.default_dir || trimmed);
        setCustomDirMode(false);
        setDirMsg(`✓ Cartella salvata: ${d.default_dir || trimmed}`);
        onFetchModels();
      }
    } catch (e: any) {
      setDirMsg(`⚠️ ${e?.message || e}`);
    } finally {
      setSavingDir(false);
    }
  };

  const handleCancelDownload = async () => {
    try {
      const r = await fetch(getApi('/api/models/download/cancel'), { method: 'POST' });
      if (r.ok) {
        const d = await r.json();
        if (d.status) setGgufDownload(d.status);
      }
    } catch {}
  };

  useEffect(() => {
    onFetchGgufCatalog();
    void fetchDownloadTargets();
    void fetchTrending(kind);
    void fetchHub(kind, '', sort);
  }, [kind, getApi]);

  const downloadPollRef = useRef<ReturnType<typeof setInterval> | null>(null);

  useEffect(() => {
    return () => {
      if (downloadPollRef.current !== null) {
        clearInterval(downloadPollRef.current);
        downloadPollRef.current = null;
      }
    };
  }, []);

  const pollDownloadStatus = () => {
    if (downloadPollRef.current !== null) {
      clearInterval(downloadPollRef.current);
      downloadPollRef.current = null;
    }
    const poll = setInterval(async () => {
      try {
        const r = await fetch(getApi('/api/models/download/status'));
        if (r.ok) {
          const st = await r.json();
          setGgufDownload(st);
          if (st.status !== 'downloading') {
            clearInterval(poll);
            if (downloadPollRef.current === poll) downloadPollRef.current = null;
            setAddingId(null);
            onFetchGgufCatalog();
            onFetchModels();
            if (st.status === 'done') {
              setResults(prev => prev.map(x => (x.id === st.model_id ? { ...x, is_downloaded: true } : x)));
            }
          }
        }
      } catch {
        clearInterval(poll);
        if (downloadPollRef.current === poll) downloadPollRef.current = null;
        setAddingId(null);
      }
    }, 1500);
    downloadPollRef.current = poll;
  };

  const handleDownloadCatalogItem = async (itemId: string) => {
    setAddingId(itemId);
    try {
      const res = await fetch(getApi('/api/models/download'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          model_id: itemId,
          dest_dir: selectedDownloadDir || undefined,
        }),
      });
      if (!res.ok) {
        setAddingId(null);
        return;
      }
      pollDownloadStatus();
    } catch {
      setAddingId(null);
    }
  };

  const handleDownloadHubLlm = async (m: HubModelItem) => {
    const chosenFile = selectedFileMap[m.id] || m.recommended_file;
    if (!chosenFile) return;
    const rev = (repoRevDraft[m.id] || 'main').trim() || 'main';
    const inspected = repoFilesMap[m.id];
    const extras: string[] = [];
    const mmproj = inspected?.mmproj_file ?? m.mmproj_file;
    if (mmproj) extras.push(mmproj);
    for (const ax of inspected?.aux_files ?? m.aux_files ?? []) {
      if (ax.toLowerCase().includes('repair') || ax.toLowerCase().includes('ngram')) {
        extras.push(ax);
      }
    }
    const chosenVar = inspected?.variants.find(v => v.filename === chosenFile);
    setAddingId(m.id);
    try {
      const res = await fetch(getApi('/api/models/download'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          model_id: m.id,
          repo_id: m.id,
          filename: chosenFile,
          size_gb: chosenVar?.size_gb || m.est_vram_gb,
          revision: rev,
          extra_files: extras,
          dest_dir: selectedDownloadDir || undefined,
        }),
      });
      if (!res.ok) {
        setAddingId(null);
        return;
      }
      pollDownloadStatus();
    } catch {
      setAddingId(null);
    }
  };

  const handleAddImageRepo = async (m: HubModelItem) => {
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
        onOpenImageModelInStudio(m.id, m.is_turbo);
      }
    } finally {
      setAddingId(null);
    }
  };

  const openRepoDetail = async (repoId: string, revision = 'main') => {
    setDetailRepoId(repoId);
    setDetailLoading(true);
    setDetailError(null);
    try {
      const qs = new URLSearchParams({ repo_id: repoId, revision: revision || 'main' });
      const res = await fetch(getApi(`/api/models/hub/detail?${qs.toString()}`));
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `Errore HTTP ${res.status}`);
      }
      const d: HubRepoDetail = await res.json();
      setDetailData(d);
    } catch (e: any) {
      setDetailError(e?.message || 'Impossibile caricare la scheda del modello');
    } finally {
      setDetailLoading(false);
    }
  };

  const handleDownloadVariant = async (
    repoId: string,
    v: HubVariant,
    revision: string,
    mmprojFile?: string | null,
    auxFiles?: string[],
  ) => {
    const extras: string[] = [];
    if (mmprojFile) extras.push(mmprojFile);
    for (const ax of auxFiles || []) {
      if (ax.toLowerCase().includes('repair') || ax.toLowerCase().includes('ngram')) {
        extras.push(ax);
      }
    }
    setAddingId(`${repoId}:${v.filename}`);
    try {
      await fetch(getApi('/api/models/download'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          model_id: `${repoId}:${v.filename}`,
          repo_id: repoId,
          filename: v.filename,
          size_gb: v.size_gb || v.est_vram_gb || 6,
          revision: revision || 'main',
          extra_files: extras,
          dest_dir: selectedDownloadDir || undefined,
        }),
      });
      pollDownloadStatus();
    } catch {
      setAddingId(null);
    }
  };

  const inspectRepoVariants = async (repoId: string, revisionOverride?: string) => {
    const rev = (revisionOverride ?? repoRevDraft[repoId] ?? 'main').trim() || 'main';
    setRepoFilesMap(prev => ({
      ...prev,
      [repoId]: { ...(prev[repoId] || { variants: [] }), loading: true, error: undefined },
    }));
    try {
      const qs = new URLSearchParams({ repo_id: repoId, revision: rev });
      const res = await fetch(getApi(`/api/models/hub/files?${qs.toString()}`));
      if (!res.ok) {
        const err = await res.json().catch(() => ({}));
        throw new Error(err.detail || `HTTP ${res.status}`);
      }
      const d = await res.json();
      setRepoFilesMap(prev => ({
        ...prev,
        [repoId]: {
          variants: d.variants || [],
          mmproj_file: d.mmproj_file,
          aux_files: d.aux_files || [],
          loading: false,
        },
      }));
      if (d.variants?.[0]?.filename && !selectedFileMap[repoId]) {
        setSelectedFileMap(prev => ({ ...prev, [repoId]: d.variants[0].filename }));
      }
    } catch (e: any) {
      setRepoFilesMap(prev => ({
        ...prev,
        [repoId]: { ...(prev[repoId] || { variants: [] }), loading: false, error: e?.message || 'Errore lettura file' },
      }));
    }
  };

  const filteredCatalog = useMemo(() => {
    const q = activeQuery.toLowerCase();
    if (!q) return ggufCatalog;
    return ggufCatalog.filter(
      item =>
        String(item.name || '').toLowerCase().includes(q) ||
        String(item.repo_id || '').toLowerCase().includes(q) ||
        String(item.badge || '').toLowerCase().includes(q),
    );
  }, [ggufCatalog, activeQuery]);

  const filteredLocalModels = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return models;
    return models.filter(m => m.name.toLowerCase().includes(q) || m.id.toLowerCase().includes(q));
  }, [models, query]);

  const fitBadge = (tier: HubModelItem['fit_tier'], label: string) => {
    if (tier === 'optimal') {
      return <span className="px-2 py-0.5 rounded-full text-[10px] font-medium bg-emerald-500/15 text-emerald-700 border border-emerald-500/30">{label}</span>;
    }
    if (tier === 'tight') {
      return <span className="px-2 py-0.5 rounded-full text-[10px] font-medium bg-amber-500/15 text-amber-700 border border-amber-500/30">{label}</span>;
    }
    return <span className="px-2 py-0.5 rounded-full text-[10px] font-medium bg-red-500/15 text-red-700 border border-red-500/30">{label}</span>;
  };

  return (
    <div className="flex-1 overflow-y-auto px-4 sm:px-8 py-5 sm:py-7">
      <div className="max-w-6xl mx-auto space-y-6 pb-16">
        {/* HEADER STILE UNSLOTH MODEL HUB */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-2xl sm:text-3xl font-bold tracking-tight text-zinc-900">
              Hub dei modelli
            </h2>
            <p className="text-xs sm:text-sm text-zinc-500 mt-0.5">
              Scopri e scarica modelli GGUF, Vision e Diffusers in locale.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-1.5 text-[11px] tabular-nums">
            <button
              type="button"
              onClick={() => setDirBarOpen(v => !v)}
              className={`inline-flex items-center gap-1.5 h-8 px-2.5 rounded-full border transition-colors cursor-pointer ${
                dirBarOpen ? 'ol-nav-active border-[var(--ol-accent)]' : 'bg-white border-[#ECE9E2] text-zinc-700 hover:bg-[#F3F1EA]'
              }`}
              title="Scegli cartella di destinazione download"
            >
              <FolderOpen className="h-3.5 w-3.5 text-[var(--ol-accent)]" />
              <span className="hidden sm:inline">Cartella</span>
            </button>
            <span className="inline-flex items-center gap-1.5 h-8 px-3 rounded-full bg-white border border-[#ECE9E2] text-zinc-700 font-medium">
              <Layers className="h-3.5 w-3.5 text-zinc-500" />
              <strong>{cachedImagesCount}</strong> Cache
            </span>
            <span className="inline-flex items-center gap-1.5 h-8 px-3 rounded-full bg-white border border-[#ECE9E2] text-zinc-700 font-medium">
              <HardDrive className="h-3.5 w-3.5 text-zinc-500" />
              <strong>{localCount}</strong> Locali
            </span>
            <span className="inline-flex items-center gap-1.5 h-8 px-3 rounded-full bg-white border border-[#ECE9E2] text-zinc-800 font-medium">
              <Cpu className="h-3.5 w-3.5 text-[var(--ol-accent)]" />
              <strong>{vramTotalGb} GiB</strong> VRAM
              <span className="text-zinc-500 hidden sm:inline">({vramFreeGb} liberi)</span>
            </span>
            <span className="hidden md:inline-flex items-center gap-1.5 h-8 px-3 rounded-full bg-white border border-[#ECE9E2] text-zinc-600 font-mono">
              {hwInfo?.name || serverGpuName}
            </span>
          </div>
        </div>

        {/* BARRA CONTROLLI FLOATING STILE UNSLOTH (Discover/On Device + Search + Tipo + Sort) */}
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="inline-flex items-center h-10 rounded-full bg-[#F3F1EA] p-1 border border-[#ECE9E2] shrink-0">
            <button
              type="button"
              onClick={() => setSubTab('discover')}
              className={`h-8 inline-flex items-center px-4 rounded-full text-xs font-semibold leading-none transition-all cursor-pointer ${
                subTab === 'discover' ? 'ol-nav-active shadow-2xs' : 'text-zinc-600 hover:text-zinc-900'
              }`}
            >
              Discover
            </button>
            <button
              type="button"
              onClick={() => setSubTab('local')}
              className={`h-8 inline-flex items-center px-4 rounded-full text-xs font-semibold leading-none transition-all cursor-pointer ${
                subTab === 'local' ? 'ol-nav-active shadow-2xs' : 'text-zinc-600 hover:text-zinc-900'
              }`}
            >
              On Device ({localCount})
            </button>
          </div>

          <form
            onSubmit={e => {
              e.preventDefault();
              if (subTab === 'discover') {
                void fetchHub(kind, query, sort);
              }
            }}
            className="flex-1 min-w-[210px] flex items-center gap-2"
          >
            <div className="relative flex-1">
              <Search className="h-4 w-4 text-zinc-400 absolute left-3.5 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                value={query}
                onChange={e => setQuery(e.target.value)}
                placeholder={
                  subTab === 'local'
                    ? 'Cerca tra i modelli installati...'
                    : kind === 'llm'
                      ? 'Cerca tutti i modelli (Qwen4, DeepSeek, Gemma, Llama...)'
                      : 'Cerca modelli immagini (Flux, Z-Image, SDXL...)'
                }
                className="w-full h-10 bg-white border border-[#ECE9E2] rounded-full pl-10 pr-4 text-xs sm:text-sm text-zinc-900 placeholder-zinc-400 focus:outline-none focus:border-[var(--ol-accent)]"
              />
            </div>
          </form>

          {subTab === 'discover' && (
            <>
              <div className="inline-flex items-center h-10 rounded-full bg-[#F3F1EA] p-1 border border-[#ECE9E2] shrink-0">
                <button
                  type="button"
                  onClick={() => setKind('llm')}
                  className={`h-8 inline-flex items-center px-3.5 rounded-full text-xs font-medium leading-none cursor-pointer transition-colors ${
                    kind === 'llm' ? 'ol-btn-primary' : 'text-zinc-600 hover:text-zinc-900'
                  }`}
                >
                  LLM
                </button>
                <button
                  type="button"
                  onClick={() => setKind('image')}
                  className={`h-8 inline-flex items-center px-3.5 rounded-full text-xs font-medium leading-none cursor-pointer transition-colors ${
                    kind === 'image' ? 'ol-btn-primary' : 'text-zinc-600 hover:text-zinc-900'
                  }`}
                >
                  Immagini
                </button>
              </div>

              <select
                value={sort}
                onChange={e => {
                  const next = e.target.value as typeof sort;
                  setSort(next);
                  void fetchHub(kind, query, next);
                }}
                aria-label="Ordina modelli"
                className="h-10 bg-white border border-[#ECE9E2] rounded-full px-3.5 py-0 text-xs font-medium leading-10 text-zinc-800 focus:outline-none cursor-pointer shrink-0"
              >
                <option value="recommended">Recommended</option>
                <option value="latest">Latest</option>
                <option value="trending">Trending</option>
                <option value="downloads">Downloads</option>
                <option value="likes">Likes</option>
              </select>
            </>
          )}
        </div>

        {/* CARTELLA DESTINAZIONE DOWNLOAD (COLLASSABILE PER TENERE L'HUB PULITO) */}
        {dirBarOpen && (
          <div className="rounded-2xl bg-white border border-[#ECE9E2] p-3.5 flex flex-wrap items-center gap-2 text-xs">
            <span className="inline-flex items-center gap-1.5 font-semibold text-zinc-700 shrink-0">
              <FolderOpen className="h-3.5 w-3.5 text-[var(--ol-accent)]" />
              Cartella download LLM:
            </span>
            {!customDirMode ? (
              <select
                value={selectedDownloadDir}
                onChange={e => {
                  const val = e.target.value;
                  if (val === '__custom__') {
                    setCustomDirMode(true);
                    setCustomDirDraft(selectedDownloadDir);
                  } else {
                    setSelectedDownloadDir(val);
                    setDirMsg(null);
                  }
                }}
                className="flex-1 min-w-[220px] max-w-xl bg-[#FBFAF7] border border-[#ECE9E2] rounded-xl px-2.5 py-1.5 text-xs font-mono text-zinc-800"
              >
                {downloadTargets.map(t => (
                  <option key={t.path} value={t.path}>
                    {t.path}{typeof t.free_gb === 'number' ? ` (${t.free_gb} GB liberi)` : ''}
                  </option>
                ))}
                <option value="__custom__">✏️ Inserisci altro percorso...</option>
              </select>
            ) : (
              <div className="flex-1 min-w-[220px] flex items-center gap-1.5">
                <input
                  type="text"
                  value={customDirDraft}
                  onChange={e => setCustomDirDraft(e.target.value)}
                  placeholder="es. G:\Modelli\LLM"
                  className="flex-1 bg-[#FBFAF7] border border-[#ECE9E2] rounded-xl px-2.5 py-1.5 text-xs font-mono text-zinc-900"
                />
                <button
                  type="button"
                  onClick={() => setCustomDirMode(false)}
                  className="px-2 py-1.5 rounded-xl bg-[#F3F1EA] text-zinc-700 text-xs cursor-pointer"
                >
                  Annulla
                </button>
              </div>
            )}
            <button
              type="button"
              disabled={savingDir}
              onClick={() => void handleSaveDefaultDownloadDir(customDirMode ? customDirDraft : selectedDownloadDir)}
              className="px-3 py-1.5 rounded-xl ol-btn-primary text-[11px] font-semibold cursor-pointer shrink-0 disabled:opacity-50"
            >
              {savingDir ? 'Salvo...' : 'Imposta predefinita'}
            </button>
            {dirMsg && <span className="text-[11px] text-[var(--ol-accent)] font-medium">{dirMsg}</span>}
          </div>
        )}

        {/* AVVISO VRAM OCCUPATA DA ALTRO MOTORE */}
        {vramWarning && (
          <div className="flex items-center justify-between gap-3 p-3.5 rounded-2xl bg-amber-50/95 border border-amber-500/40 text-xs text-amber-900">
            <div className="flex items-center gap-2 min-w-0">
              <AlertTriangle className="h-4 w-4 text-amber-600 shrink-0" />
              <span>{vramWarning}</span>
            </div>
            <button
              type="button"
              onClick={() => void onUnloadGpuAll()}
              className="px-3 py-1.5 rounded-xl bg-amber-600/15 hover:bg-amber-600/25 border border-amber-500/40 text-amber-900 text-xs font-semibold shrink-0 cursor-pointer"
            >
              Libera VRAM
            </button>
          </div>
        )}

        {/* STATO DOWNLOAD ATTIVO */}
        {ggufDownload && ggufDownload.status !== 'idle' && (
          <div
            className={`p-3.5 rounded-2xl border text-xs space-y-2 ${
              ggufDownload.status === 'error'
                ? 'bg-red-50/90 border-red-500/35 text-red-900'
                : ggufDownload.status === 'cancelled'
                  ? 'bg-amber-50/90 border-amber-500/35 text-amber-900'
                  : ggufDownload.status === 'done'
                    ? 'bg-emerald-50/90 border-emerald-500/35 text-emerald-900'
                    : 'bg-blue-50/90 border-blue-500/35 text-blue-900'
            }`}
          >
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <div className="min-w-0">
                <div className="font-semibold flex items-center gap-1.5">
                  {ggufDownload.status === 'downloading' && <Loader2 className="h-3.5 w-3.5 animate-spin shrink-0" />}
                  {ggufDownload.status === 'done' && <CheckCircle2 className="h-3.5 w-3.5 text-emerald-700 shrink-0" />}
                  <span className="truncate">{ggufDownload.message || `Download ${ggufDownload.progress_pct}%`}</span>
                </div>
                {ggufDownload.dest_dir && (
                  <div className="text-[10px] font-mono opacity-80 truncate mt-0.5">
                    Destinazione: {ggufDownload.dest_dir}
                  </div>
                )}
              </div>
              <div className="flex items-center gap-2 shrink-0">
                <span className="font-mono font-bold">{ggufDownload.progress_pct ?? 0}%</span>
                {ggufDownload.status === 'downloading' && (
                  <button
                    type="button"
                    onClick={() => void handleCancelDownload()}
                    className="px-2.5 py-1 rounded-xl bg-red-600 hover:bg-red-500 text-white text-[11px] font-semibold cursor-pointer inline-flex items-center gap-1"
                  >
                    <X className="h-3 w-3" />
                    Blocca ed Elimina
                  </button>
                )}
              </div>
            </div>
            {ggufDownload.status === 'downloading' && (
              <div className="w-full h-2 rounded-full bg-white/80 overflow-hidden">
                <div
                  className="h-full bg-emerald-600 rounded-full transition-all duration-300"
                  style={{ width: `${Math.min(100, Math.max(2, ggufDownload.progress_pct || 0))}%` }}
                />
              </div>
            )}
          </div>
        )}

        {detailRepoId ? (
          /* SCHEDA DETTAGLIO MODELLO (STILE UNSLOTH "< Back to Hub") */
          <div className="space-y-4">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <button
                type="button"
                onClick={() => {
                  setDetailRepoId(null);
                  setDetailError(null);
                }}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-white border border-[#ECE9E2] hover:bg-[#F3F1EA] text-xs font-semibold text-zinc-800 cursor-pointer"
              >
                <ArrowLeft className="h-3.5 w-3.5" />
                Torna all&apos;Hub
              </button>
              <a
                href={`https://huggingface.co/${detailRepoId}`}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-white border border-[#ECE9E2] hover:bg-[#F3F1EA] text-xs font-medium text-blue-700"
              >
                Apri su Hugging Face
                <ExternalLink className="h-3.5 w-3.5" />
              </a>
            </div>

            {detailLoading && !detailData ? (
              <div className="p-10 rounded-3xl bg-white border border-[#ECE9E2] flex items-center justify-center gap-2 text-xs text-zinc-600">
                <Loader2 className="h-4 w-4 animate-spin" />
                Caricamento scheda, README e quantizzazioni da Hugging Face...
              </div>
            ) : detailError ? (
              <div className="p-4 rounded-2xl bg-red-50 border border-red-500/30 text-xs text-red-800">
                {detailError}
              </div>
            ) : detailData ? (
              <>
                {/* INTESTAZIONE DETTAGLIO MODELLO */}
                <div className="rounded-3xl bg-white border border-[#ECE9E2] p-5 shadow-[0_1px_2px_rgba(16,16,16,0.04)] space-y-3">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="space-y-1 min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <h3 className="text-lg sm:text-xl font-bold text-zinc-900">{detailData.name}</h3>
                        {detailData.mmproj_file && (
                          <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-sky-500/15 text-sky-700 border border-sky-500/30">
                            <Eye className="h-3.5 w-3.5" /> Vision ({detailData.mmproj_file})
                          </span>
                        )}
                      </div>
                      <div className="text-xs text-zinc-600 flex flex-wrap items-center gap-2">
                        <span className="font-semibold text-zinc-800">{detailData.author}</span>
                        <span>•</span>
                        <span>{fmtPipeline(detailData.pipeline_tag)}</span>
                        {detailData.params_b ? (
                          <>
                            <span>•</span>
                            <span className="font-mono">{detailData.params_b}B parametri</span>
                          </>
                        ) : null}
                        {detailData.context_length ? (
                          <>
                            <span>•</span>
                            <span>Contesto {Math.round(detailData.context_length / 1024)}K</span>
                          </>
                        ) : null}
                        {detailData.license ? (
                          <>
                            <span>•</span>
                            <span>Licenza {detailData.license}</span>
                          </>
                        ) : null}
                        <span>•</span>
                        <span className="inline-flex items-center gap-1"><Download className="h-3.5 w-3.5" /> {fmtCompact(detailData.downloads)}</span>
                        <span className="inline-flex items-center gap-1"><Heart className="h-3.5 w-3.5" /> {fmtCompact(detailData.likes)}</span>
                      </div>
                      {detailData.base_model && (
                        <div className="text-[11px] text-zinc-500">
                          Modello base: <span className="font-mono text-zinc-700">{detailData.base_model}</span>
                        </div>
                      )}
                    </div>

                    <div className="flex items-center gap-2">
                      <span className="text-[11px] text-zinc-500">Branch:</span>
                      <select
                        value={detailData.revision}
                        onChange={e => void openRepoDetail(detailData.repo_id, e.target.value)}
                        className="bg-[#FBFAF7] border border-[#ECE9E2] rounded-xl px-2.5 py-1.5 text-xs font-mono text-zinc-800 cursor-pointer"
                      >
                        {detailData.branches.map(b => (
                          <option key={b} value={b}>{b}</option>
                        ))}
                      </select>
                    </div>
                  </div>

                  {detailData.aux_files.length > 0 && (
                    <div className="text-[11px] text-emerald-800 bg-emerald-50/80 border border-emerald-500/25 rounded-xl px-3 py-2">
                      File companion rilevati e inclusi automaticamente al download:{' '}
                      <span className="font-mono">
                        {[detailData.mmproj_file, ...detailData.aux_files].filter(Boolean).join(', ')}
                      </span>
                    </div>
                  )}
                </div>

                {/* TABELLA DETTAGLIATA QUANTIZZAZIONI */}
                <div className="rounded-3xl bg-white border border-[#ECE9E2] p-5 shadow-[0_1px_2px_rgba(16,16,16,0.04)] space-y-3">
                  <div className="flex items-center justify-between gap-2">
                    <h4 className="text-sm font-bold text-zinc-900 flex items-center gap-2">
                      <Layers className="h-4 w-4 text-emerald-700" />
                      Quantizzazioni Disponibili ({detailData.variants.length})
                    </h4>
                    {detailLoading && <Loader2 className="h-4 w-4 animate-spin text-zinc-500" />}
                  </div>

                  {detailData.variants.length === 0 ? (
                    <p className="text-xs text-zinc-500">Nessun file GGUF primario trovato su questo branch.</p>
                  ) : (
                    <div className="divide-y divide-[#ECE9E2]">
                      {detailData.variants.map(v => (
                        <div key={v.filename} className="py-3 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                          <div className="min-w-0 space-y-1">
                            <div className="flex items-center gap-2 flex-wrap">
                              <span className="px-2 py-0.5 rounded-lg bg-zinc-900 text-white text-[11px] font-mono font-bold">
                                {v.quant || 'GGUF'}
                              </span>
                              <span className="text-xs font-semibold text-zinc-800">{v.quality || 'Standard'}</span>
                              {v.fit_tier && v.fit_label && fitBadge(v.fit_tier, v.fit_label)}
                              {v.shard_count && v.shard_count > 1 && (
                                <span className="px-2 py-0.5 rounded-full bg-[#F3F1EA] text-zinc-700 text-[10px] font-medium">
                                  {v.shard_count} shard
                                </span>
                              )}
                            </div>
                            <div className="text-xs text-zinc-600">{v.note}</div>
                            <div className="text-[11px] font-mono text-zinc-500 truncate">
                              {v.filename}
                              {v.size_gb ? ` • Disco ${v.size_gb} GB` : ''}
                              {v.trunk_gb && v.trunk_gb !== v.size_gb ? ` (GPU ~${v.trunk_gb} GB + PLE RAM)` : ''}
                            </div>
                          </div>

                          <div className="shrink-0 flex items-center gap-2">
                            {v.is_downloaded ? (
                              <>
                                <span className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-emerald-500/15 text-emerald-700 border border-emerald-500/30 text-[11px] font-semibold">
                                  ✓ Scaricato
                                </span>
                                <button
                                  type="button"
                                  disabled={isLoadingModel}
                                  onClick={() => {
                                    const baseFn = v.filename.split(/[/\\]/).pop() || v.filename;
                                    const foundLocal = models.find(m => m.id.endsWith(baseFn));
                                    onLoadModelToGpu(foundLocal?.id || baseFn, foundLocal?.id);
                                  }}
                                  className="px-3 py-1.5 rounded-xl bg-zinc-900 hover:bg-zinc-800 text-white text-xs font-semibold cursor-pointer disabled:opacity-50 inline-flex items-center gap-1"
                                >
                                  <Play className="h-3.5 w-3.5" />
                                  <span>Carica su GPU</span>
                                </button>
                              </>
                            ) : (
                              <button
                                type="button"
                                disabled={ggufDownload?.status === 'downloading' || addingId === `${detailData.repo_id}:${v.filename}`}
                                onClick={() =>
                                  void handleDownloadVariant(
                                    detailData.repo_id,
                                    v,
                                    detailData.revision,
                                    detailData.mmproj_file,
                                    detailData.aux_files,
                                  )
                                }
                                className="px-3.5 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold cursor-pointer disabled:opacity-50 inline-flex items-center gap-1.5"
                              >
                                {addingId === `${detailData.repo_id}:${v.filename}` ? (
                                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                                ) : (
                                  <Download className="h-3.5 w-3.5" />
                                )}
                                <span>Scarica{v.size_gb ? ` (${v.size_gb} GB)` : ''}</span>
                              </button>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                {/* DESCRIZIONE / README COMPLETO */}
                <div className="rounded-3xl bg-white border border-[#ECE9E2] p-5 shadow-[0_1px_2px_rgba(16,16,16,0.04)] space-y-3">
                  <h4 className="text-sm font-bold text-zinc-900 flex items-center gap-2 border-b border-[#ECE9E2] pb-2">
                    <BookOpen className="h-4 w-4 text-blue-700" />
                    Descrizione e Scheda del Modello (README)
                  </h4>
                  {detailData.readme ? (
                    <div className="prose prose-sm max-w-none text-zinc-800 prose-headings:text-zinc-900 prose-a:text-blue-700 prose-code:text-zinc-900 prose-pre:bg-[#FBFAF7] prose-pre:border prose-pre:border-[#ECE9E2] prose-table:text-xs overflow-x-auto">
                      <ReactMarkdown remarkPlugins={[remarkGfm]}>{detailData.readme}</ReactMarkdown>
                    </div>
                  ) : (
                    <p className="text-xs text-zinc-500">Nessun README disponibile su Hugging Face per questo repository.</p>
                  )}
                </div>
              </>
            ) : null}
          </div>
        ) : subTab === 'discover' ? (
          <>
            {/* SEZIONE 1: CATALOGO VERIFICATO 1-CLIC (INCLUDE QWEN4 UNCENSORED AD-IQ4_XS) */}
            {kind === 'llm' && filteredCatalog.length > 0 && (
              <div className="space-y-2.5">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-bold text-zinc-900 flex items-center gap-1.5">
                    <Sparkles className="h-4 w-4 text-emerald-700" />
                    Modelli Pronti &amp; Verificati (1-Clic)
                  </h3>
                  <button
                    type="button"
                    onClick={onFetchGgufCatalog}
                    className="text-xs text-zinc-600 hover:text-zinc-900 flex items-center gap-1 cursor-pointer"
                  >
                    <RefreshCw className="h-3 w-3" /> Aggiorna stato
                  </button>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {filteredCatalog.map(item => (
                    <div
                      key={item.id}
                      className="rounded-2xl bg-white border border-[#ECE9E2] p-3.5 shadow-[0_1px_2px_rgba(16,16,16,0.03)] flex items-center justify-between gap-3"
                    >
                      <div className="min-w-0 space-y-1">
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <button
                            type="button"
                            onClick={() => void openRepoDetail(item.repo_id, item.revision || 'main')}
                            className="text-sm font-semibold text-zinc-900 hover:text-emerald-700 hover:underline text-left truncate cursor-pointer"
                          >
                            {item.name}
                          </button>
                          {item.id.includes('qwen4') && (
                            <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-500/15 text-emerald-700 border border-emerald-500/30">
                              V100 PLE + Vision
                            </span>
                          )}
                        </div>
                        <div className="text-[11px] text-zinc-500 font-mono truncate">{item.repo_id}</div>
                        <div className="text-[11px] text-zinc-600">
                          {item.badge} • <strong className="text-zinc-800">{item.size_gb} GB</strong>
                        </div>
                      </div>
                      <div className="flex items-center gap-1.5 shrink-0">
                        <button
                          type="button"
                          onClick={() => void openRepoDetail(item.repo_id, item.revision || 'main')}
                          className="px-2.5 py-2 rounded-xl bg-[#F3F1EA] hover:bg-[#ECE9E2] text-zinc-700 text-xs font-medium cursor-pointer"
                        >
                          Dettagli &amp; Quant
                        </button>
                        {item.is_downloaded ? (
                          <button
                            type="button"
                            disabled={isLoadingModel}
                            onClick={() => onLoadModelToGpu(item.local_path || item.filename, item.local_path || undefined)}
                            className="px-3 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold shrink-0 cursor-pointer flex items-center gap-1.5 disabled:opacity-50"
                          >
                            <Play className="h-3.5 w-3.5" />
                            Carica
                          </button>
                        ) : (
                          <button
                            type="button"
                            disabled={ggufDownload?.status === 'downloading' || addingId === item.id}
                            onClick={() => void handleDownloadCatalogItem(item.id)}
                            className="px-3.5 py-2 rounded-xl bg-zinc-900 hover:bg-zinc-800 text-white text-xs font-semibold shrink-0 cursor-pointer disabled:opacity-50 flex items-center gap-1.5"
                          >
                            {addingId === item.id ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Download className="h-3.5 w-3.5" />}
                            Scarica
                          </button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {/* SEZIONE 2: TRENDING NOW HORIZONTAL STRIP (STILE UNSLOTH) */}
            {!activeQuery && trending.length > 0 && (
              <div className="space-y-3">
                <h3 className="text-sm font-semibold text-zinc-900 flex items-center gap-1.5">
                  <span>Trending Now</span>
                  <span className="text-zinc-400">›</span>
                </h3>
                <div className="flex gap-3 overflow-x-auto pb-2">
                  {trending.map(m => {
                    const av = modelFamilyAvatar(m.name, m.author);
                    return (
                      <button
                        key={`tr-${m.id}`}
                        type="button"
                        onClick={() => void openRepoDetail(m.id, 'main')}
                        className="min-w-[236px] max-w-[248px] shrink-0 text-left rounded-2xl bg-white border border-[#ECE9E2] hover:border-[var(--ol-accent)] p-3.5 transition-all cursor-pointer flex flex-col justify-between gap-3"
                      >
                        <div className="flex items-start gap-2.5">
                          <span className={`h-9 w-9 rounded-xl border flex items-center justify-center text-sm font-bold shrink-0 ${av.cls}`}>
                            {av.letter}
                          </span>
                          <div className="min-w-0">
                            <div className="text-xs font-semibold text-zinc-900 leading-snug line-clamp-2">{m.name}</div>
                            <div className="text-[11px] text-zinc-500 truncate mt-0.5">{m.author}</div>
                          </div>
                        </div>
                        <div className="flex items-center justify-between text-[11px] text-zinc-500 tabular-nums">
                          <span className="flex items-center gap-2.5">
                            <span className="inline-flex items-center gap-1"><Download className="h-3 w-3" /> {fmtCompact(m.downloads)}</span>
                            <span className="inline-flex items-center gap-1"><Heart className="h-3 w-3" /> {fmtCompact(m.likes)}</span>
                          </span>
                          {m.params_b ? (
                            <span className="px-2 py-0.5 rounded-full bg-[#F3F1EA] text-[10px] font-mono font-semibold text-zinc-700 shrink-0">
                              {m.params_b}B
                            </span>
                          ) : null}
                        </div>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}

            {/* SEZIONE 3: RISULTATI HUGGING FACE HUB (GRIGLIA 2 COLONNE STILE UNSLOTH) */}
            <div className="space-y-3">
              <div className="flex items-center justify-between gap-2">
                <h3 className="text-sm font-semibold text-zinc-900 flex items-center gap-2">
                  <span>{activeQuery ? `Risultati per "${activeQuery}"` : 'Latest Models'}</span>
                  <button
                    type="button"
                    onClick={() => {
                      void fetchTrending(kind);
                      void fetchHub(kind, query, sort);
                    }}
                    className="p-1 rounded-full text-zinc-400 hover:text-zinc-800 hover:bg-[#F3F1EA] cursor-pointer"
                    title="Aggiorna elenco modelli"
                    aria-label="Aggiorna elenco modelli"
                  >
                    <RefreshCw className={`h-3.5 w-3.5 ${loading ? 'animate-spin' : ''}`} />
                  </button>
                </h3>
                {activeQuery && (
                  <button
                    type="button"
                    onClick={() => {
                      setQuery('');
                      void fetchHub(kind, '', sort);
                    }}
                    className="text-xs text-[var(--ol-accent)] hover:underline cursor-pointer"
                  >
                    Mostra tutti
                  </button>
                )}
              </div>

              {error && (
                <div className="p-3.5 rounded-2xl bg-red-50 dark:bg-red-950/60 border border-red-300 dark:border-red-500/40 text-xs text-red-900 dark:text-red-100 flex items-center justify-between gap-3">
                  <span>Impossibile caricare il catalogo online ({error}). Verifica che il server backend sia attivo e connesso a internet.</span>
                  <button
                    type="button"
                    onClick={() => {
                      void fetchTrending(kind);
                      void fetchHub(kind, query, sort);
                    }}
                    className="px-3 py-1.5 rounded-xl bg-red-700 hover:bg-red-800 text-white text-xs font-semibold shrink-0 cursor-pointer"
                  >
                    Riprova
                  </button>
                </div>
              )}

              {loading && results.length === 0 ? (
                <div className="p-8 rounded-2xl bg-white border border-[#ECE9E2] text-center text-xs text-zinc-500 flex items-center justify-center gap-2">
                  <Loader2 className="h-4 w-4 animate-spin" /> Ricerca su Hugging Face Hub...
                </div>
              ) : (
                <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
                  {results.map(m => {
                    const av = modelFamilyAvatar(m.name, m.author);
                    const isExpanded = expandedRepo === m.id;
                    const inspected = repoFilesMap[m.id];
                    const fileOptions: HubVariant[] = inspected?.variants?.length
                      ? inspected.variants
                      : (m.available_files || (m.recommended_file ? [m.recommended_file] : [])).map(fn => ({ filename: fn }));
                    const currentChosen = selectedFileMap[m.id] || m.recommended_file || '';

                    return (
                      <div
                        key={m.id}
                        className="rounded-2xl bg-white border border-[#ECE9E2] hover:border-[var(--ol-accent)] p-3.5 shadow-[0_1px_2px_rgba(16,16,16,0.03)] transition-colors space-y-2.5"
                      >
                        <div className="flex items-start gap-3">
                          <span className={`h-10 w-10 rounded-xl border flex items-center justify-center text-sm font-bold shrink-0 ${av.cls}`}>
                            {av.letter}
                          </span>
                          <div className="min-w-0 flex-1 space-y-0.5">
                            <div className="flex items-center justify-between gap-2">
                              <button
                                type="button"
                                onClick={() => void openRepoDetail(m.id, repoRevDraft[m.id] || 'main')}
                                className="text-sm font-semibold text-zinc-900 hover:text-[var(--ol-accent)] hover:underline text-left truncate cursor-pointer flex items-center gap-1.5"
                              >
                                <span className="truncate">{m.name}</span>
                                {m.is_vision && (
                                  <span className="h-2 w-2 rounded-full bg-sky-500 shrink-0" title="Supporta Visione" />
                                )}
                              </button>
                              {fitBadge(m.fit_tier, m.fit_label)}
                            </div>
                            <div className="text-[11px] text-zinc-500 truncate">{m.author}</div>
                            <div className="text-[11px] text-zinc-500 flex flex-wrap items-center gap-1.5 tabular-nums pt-0.5">
                              <span>{fmtPipeline(m.pipeline)}</span>
                              {m.params_b ? (
                                <>
                                  <span>·</span>
                                  <span className="font-mono">{m.params_b}B</span>
                                </>
                              ) : null}
                              <span>·</span>
                              <span className="inline-flex items-center gap-0.5"><Download className="h-3 w-3" /> {fmtCompact(m.downloads)}</span>
                              <span className="inline-flex items-center gap-0.5"><Heart className="h-3 w-3" /> {fmtCompact(m.likes)}</span>
                            </div>
                          </div>
                        </div>

                        {m.kind === 'llm' ? (
                          <>
                            <div className="flex items-center justify-between gap-2 pt-1">
                              <div className="text-[11px] font-mono text-zinc-600 truncate">
                                {currentChosen || 'Nessun GGUF'}
                              </div>
                              <div className="flex items-center gap-1.5 shrink-0">
                                <button
                                  type="button"
                                  onClick={() => void openRepoDetail(m.id, repoRevDraft[m.id] || 'main')}
                                  className="px-2.5 py-1.5 rounded-xl bg-[#F3F1EA] hover:bg-[#ECE9E2] text-zinc-800 text-[11px] font-medium cursor-pointer"
                                >
                                  Dettagli
                                </button>
                                <button
                                  type="button"
                                  onClick={() => {
                                    if (isExpanded) {
                                      setExpandedRepo(null);
                                    } else {
                                      setExpandedRepo(m.id);
                                      if (!repoFilesMap[m.id]) {
                                        void inspectRepoVariants(m.id);
                                      }
                                    }
                                  }}
                                  className="px-2.5 py-1.5 rounded-xl bg-[#F3F1EA] hover:bg-[#ECE9E2] text-zinc-700 text-[11px] font-medium cursor-pointer flex items-center gap-1"
                                >
                                  <span>Quant</span>
                                  {isExpanded ? <ChevronUp className="h-3 w-3" /> : <ChevronDown className="h-3 w-3" />}
                                </button>
                                {m.is_downloaded && !selectedFileMap[m.id] ? (
                                  <span className="px-2.5 py-1.5 rounded-xl bg-emerald-500/15 text-emerald-700 border border-emerald-500/30 text-[11px] font-semibold">
                                    ✓ Installato
                                  </span>
                                ) : (
                                  <button
                                    type="button"
                                    disabled={!currentChosen || ggufDownload?.status === 'downloading' || addingId === m.id}
                                    onClick={() => void handleDownloadHubLlm(m)}
                                    className="px-3 py-1.5 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold cursor-pointer disabled:opacity-50 flex items-center gap-1"
                                  >
                                    {addingId === m.id ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Download className="h-3.5 w-3.5" />}
                                    <span>Scarica</span>
                                  </button>
                                )}
                              </div>
                            </div>

                            {isExpanded && (
                              <div className="p-2.5 rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] space-y-2 text-[11px]">
                                <div className="flex items-center gap-2">
                                  <span className="text-zinc-600 shrink-0">Branch HF:</span>
                                  <input
                                    type="text"
                                    value={repoRevDraft[m.id] ?? 'main'}
                                    onChange={e => setRepoRevDraft(prev => ({ ...prev, [m.id]: e.target.value }))}
                                    placeholder="main (o v6)"
                                    className="w-28 bg-white border border-[#ECE9E2] rounded-lg px-2 py-1 text-[11px] font-mono text-zinc-800"
                                  />
                                  <button
                                    type="button"
                                    onClick={() => void inspectRepoVariants(m.id, repoRevDraft[m.id] ?? 'main')}
                                    className="px-2.5 py-1 rounded-lg bg-[#F3F1EA] hover:bg-[#ECE9E2] text-zinc-800 text-[11px] font-medium cursor-pointer"
                                  >
                                    {inspected?.loading ? 'Carico...' : 'Leggi file'}
                                  </button>
                                  {(inspected?.mmproj_file || m.mmproj_file) && (
                                    <span className="ml-auto text-[10px] text-emerald-700 font-medium">
                                      + mmproj Vision automatico
                                    </span>
                                  )}
                                </div>
                                {inspected?.error && <div className="text-red-700">{inspected.error}</div>}
                                <select
                                  value={currentChosen}
                                  onChange={e => setSelectedFileMap(prev => ({ ...prev, [m.id]: e.target.value }))}
                                  className="w-full bg-white border border-[#ECE9E2] rounded-lg px-2.5 py-1.5 text-[11px] font-mono text-zinc-800"
                                >
                                  {fileOptions.map(v => (
                                    <option key={v.filename} value={v.filename}>
                                      {v.filename}{v.size_gb ? ` (${v.size_gb} GB)` : ''}
                                    </option>
                                  ))}
                                </select>
                              </div>
                            )}
                          </>
                        ) : (
                          <div className="flex items-center justify-between gap-2 pt-1">
                            <span className="text-[11px] text-zinc-600">{m.arch} • ~{m.est_vram_gb} GB VRAM</span>
                            <button
                              type="button"
                              disabled={addingId === m.id}
                              onClick={() => void handleAddImageRepo(m)}
                              className="px-3 py-1.5 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold cursor-pointer disabled:opacity-50 flex items-center gap-1"
                            >
                              <ImageIcon className="h-3.5 w-3.5" />
                              <span>{m.is_downloaded ? 'Apri in Media Studio' : 'Aggiungi a Media Studio'}</span>
                            </button>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </>
        ) : (
          /* TAB INSTALLATI SU QUESTO PC */
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-bold text-zinc-900 flex items-center gap-1.5">
                <Zap className="h-4 w-4 text-blue-700" />
                Modelli LLM GGUF su disco ({filteredLocalModels.length})
              </h3>
              <button
                type="button"
                onClick={onFetchModels}
                className="text-xs text-zinc-600 hover:text-zinc-900 flex items-center gap-1 cursor-pointer"
              >
                <RefreshCw className="h-3 w-3" /> Riscansiona
              </button>
            </div>
            {filteredLocalModels.length === 0 ? (
              <div className="p-6 rounded-2xl bg-white border border-[#ECE9E2] text-center text-xs text-zinc-500">
                Nessun modello GGUF trovato con questo filtro. Passa a &quot;Scopri Online&quot; per scaricarne uno.
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {filteredLocalModels.map(m => (
                  <div
                    key={m.id}
                    className={`rounded-2xl border p-4 flex items-center justify-between gap-3 ${
                      m.active ? 'bg-emerald-50/70 border-emerald-500/40' : 'bg-white border-[#ECE9E2]'
                    }`}
                  >
                    <div className="min-w-0 space-y-1">
                      <div className="flex items-center gap-1.5">
                        <span className="text-sm font-bold text-zinc-900 truncate">{m.name}</span>
                        {m.active && (
                          <span className="px-2 py-0.5 rounded-full bg-emerald-600 text-white text-[10px] font-semibold">
                            Attivo su GPU
                          </span>
                        )}
                      </div>
                      <div className="text-[11px] text-zinc-500 font-mono truncate">{m.id}</div>
                      <div className="text-[11px] text-zinc-600">
                        {m.vram_mb ? `${(m.vram_mb / 1024).toFixed(1)} GB` : 'GGUF'} • ctx {Math.round((m.context_tokens || 32768) / 1024)}K
                      </div>
                    </div>
                    {m.active ? (
                      <button
                        type="button"
                        onClick={onUnloadGpuAll}
                        className="px-3 py-1.5 rounded-xl bg-zinc-900 hover:bg-zinc-800 text-white text-xs font-semibold shrink-0 cursor-pointer"
                      >
                        Scarica GPU
                      </button>
                    ) : (
                      <button
                        type="button"
                        disabled={isLoadingModel}
                        onClick={() => onLoadModelToGpu(m.id, m.id)}
                        className="px-3 py-1.5 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold shrink-0 cursor-pointer disabled:opacity-50 flex items-center gap-1"
                      >
                        <Play className="h-3.5 w-3.5" />
                        Carica
                      </button>
                    )}
                  </div>
                ))}
              </div>
            )}

            <div className="space-y-2.5 pt-2">
              <h3 className="text-sm font-bold text-zinc-900 flex items-center gap-1.5">
                <ImageIcon className="h-4 w-4 text-purple-700" />
                Modelli Immagini Diffusers ({imageModels.length})
              </h3>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {imageModels.map(im => (
                  <div key={im.id} className="rounded-2xl bg-white border border-[#ECE9E2] p-3.5 flex items-center justify-between gap-3">
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5">
                        <span className="text-sm font-semibold text-zinc-900 truncate">{im.name}</span>
                        {im.is_cached && (
                          <span className="px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-700 text-[10px] font-semibold">
                            In cache
                          </span>
                        )}
                      </div>
                      <div className="text-[11px] text-zinc-500 truncate">
                        ~{(im.vram_mb / 1024).toFixed(1)} GB VRAM • {im.badge || im.family}
                      </div>
                    </div>
                    <button
                      type="button"
                      onClick={() => onOpenImageModelInStudio(im.id, im.default_steps <= 6)}
                      className="px-3 py-1.5 rounded-xl bg-[#F3F1EA] hover:bg-[#ECE9E2] text-zinc-800 text-xs font-semibold shrink-0 cursor-pointer"
                    >
                      Apri Media
                    </button>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
