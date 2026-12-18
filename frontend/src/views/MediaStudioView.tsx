import React, { useState } from 'react';
import {
  Check,
  ChevronDown,
  Columns2,
  Copy,
  Cpu,
  Download,
  Image as ImageIcon,
  Layers,
  RefreshCw,
  Search,
  SlidersHorizontal,
  Sparkles,
  Terminal,
  Trash2,
  Upload,
  Wand2,
  X,
} from 'lucide-react';
import type { GalleryItem, GlobalSettings, ImageModel, MediaJobStatus } from '../types';
import type { ApiUrlResolver } from '../lib/api';
import { copyTextUniversal } from '../lib/clipboard';
import { withApiToken } from '../lib/server';
import type { MediaBusyNotice } from '../hooks/useMediaStudio';
import { isMediaJobBusyUi, isMediaJobGpuActive } from '../lib/mediaStudioState';
import { useI18n } from '../lib/i18n';
import { ModelDiscoverBar } from '../ModelDiscoverBar';

interface MediaStudioViewProps {
  getApi: ApiUrlResolver;
  serverGpuName: string;
  serverGpuVram: string;
  imageModels: ImageModel[];
  selectedImageModel: string;
  setSelectedImageModel: (id: string) => void;
  setMediaSteps: (n: number) => void;
  setMediaGuidance: (n: number) => void;
  settings: GlobalSettings;
  setSettings: React.Dispatch<React.SetStateAction<GlobalSettings>>;
  onSaveGlobalSettings: (s: GlobalSettings) => void;
  onFetchImageModels: () => void;
  imagePrompt: string;
  setImagePrompt: (v: string) => void;
  aspectRatio: '1:1' | '16:9' | '9:16' | '4:3' | '3:4';
  setAspectRatio: (r: '1:1' | '16:9' | '9:16' | '4:3' | '3:4') => void;
  mediaSteps: number;
  mediaGuidance: number;
  setMediaSeed: (v: string) => void;
  mediaSeed: string;
  mediaJob: MediaJobStatus;
  setMediaJob: (j: MediaJobStatus) => void;
  gallery: GalleryItem[];
  selectedGalleryItem: GalleryItem | null;
  setSelectedGalleryItem: (item: GalleryItem | null) => void;
  showAdvancedMedia: boolean;
  setShowAdvancedMedia: (v: boolean) => void;
  loadingGallery: boolean;
  inputImage: string | null;
  inputImageName: string | null;
  inputImageDenoise: number;
  setInputImageDenoise: (v: number) => void;
  maskImage: string | null;
  maskImageName: string | null;
  maskInputRef: React.RefObject<HTMLInputElement | null>;
  onMaskUpload: (e: React.ChangeEvent<HTMLInputElement>) => void;
  onClearMaskImage: () => void;
  isEnhancingPrompt: boolean;
  copiedError: boolean;
  setCopiedError: (v: boolean) => void;
  loras: Array<{ id: string; name: string; filename: string; size_mb: number }>;
  selectedLora: string;
  setSelectedLora: (v: string) => void;
  loraScale: number;
  setLoraScale: (v: number) => void;
  fileInputRef: React.RefObject<HTMLInputElement | null>;
  copiedId: string | null;
  onCopy: (text: string, id: string) => void;
  onFetchGallery: () => void;
  onImageUpload: (e: React.ChangeEvent<HTMLInputElement>) => void;
  onClearInputImage: () => void;
  onApplyImageAsReference: (item: GalleryItem) => void;
  onEnhancePrompt: () => void;
  onGenerateImage: () => void;
  onCancelMedia: () => void;
  onViewActiveJob?: () => void;
  busyNotice?: MediaBusyNotice | null;
  onDismissBusyNotice?: () => void;
  requestError?: string | null;
  onDismissRequestError?: () => void;
  onDeleteGalleryItem: (imgId: string, e: React.MouseEvent) => void;
}

export function MediaStudioView(props: MediaStudioViewProps) {
  const {
    getApi,
    serverGpuName,
    serverGpuVram,
    imageModels,
    selectedImageModel,
    setSelectedImageModel,
    setMediaSteps,
    setMediaGuidance,
    settings,
    setSettings,
    onSaveGlobalSettings,
    onFetchImageModels,
    imagePrompt,
    setImagePrompt,
    aspectRatio,
    setAspectRatio,
    mediaSteps,
    mediaGuidance,
    mediaSeed,
    setMediaSeed,
    mediaJob,
    setMediaJob,
    gallery,
    selectedGalleryItem,
    setSelectedGalleryItem,
    showAdvancedMedia,
    setShowAdvancedMedia,
    loadingGallery,
    inputImage,
    inputImageName,
    inputImageDenoise,
    setInputImageDenoise,
    maskImage,
    maskImageName,
    maskInputRef,
    onMaskUpload,
    onClearMaskImage,
    isEnhancingPrompt,
    copiedError,
    setCopiedError,
    loras,
    selectedLora,
    setSelectedLora,
    loraScale,
    setLoraScale,
    fileInputRef,
    copiedId,
    onCopy,
    onFetchGallery,
    onImageUpload,
    onClearInputImage,
    onApplyImageAsReference,
    onEnhancePrompt,
    onGenerateImage,
    onCancelMedia,
    onViewActiveJob,
    busyNotice,
    onDismissBusyNotice,
    requestError,
    onDismissRequestError,
    onDeleteGalleryItem,
  } = props;

  const { t } = useI18n();
  // --- Galleria: ricerca + modalità confronto ---
  const [galleryQuery, setGalleryQuery] = useState('');
  const [compareMode, setCompareMode] = useState(false);
  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [showCompare, setShowCompare] = useState(false);

  const filteredGallery = gallery.filter(g => {
    const q = galleryQuery.trim().toLowerCase();
    if (!q) return true;
    return g.prompt.toLowerCase().includes(q) || (g.model_name || '').toLowerCase().includes(q);
  });
  const compareItems = compareIds
    .map(id => gallery.find(g => g.id === id))
    .filter((g): g is GalleryItem => Boolean(g));

  const toggleCompare = (id: string) => {
    setCompareIds(prev =>
      prev.includes(id) ? prev.filter(x => x !== id) : prev.length >= 2 ? [prev[1], id] : [...prev, id],
    );
  };

  const compareRows = (a: GalleryItem, b: GalleryItem) => [
    { label: t('paramModel'), a: a.model_name || '—', b: b.model_name || '—', changed: (a.model_name || '') !== (b.model_name || '') },
    { label: t('paramSteps'), a: String(a.steps), b: String(b.steps), changed: a.steps !== b.steps },
    { label: t('paramCfg'), a: String(a.guidance), b: String(b.guidance), changed: a.guidance !== b.guidance },
    { label: t('paramSeed'), a: String(a.seed ?? '—'), b: String(b.seed ?? '—'), changed: a.seed !== b.seed },
    { label: t('paramSize'), a: `${a.width}×${a.height}`, b: `${b.width}×${b.height}`, changed: a.width !== b.width || a.height !== b.height },
    { label: t('paramPrompt'), a: a.prompt, b: b.prompt, changed: a.prompt !== b.prompt },
  ];

  return (
    <div className="flex-1 p-4 sm:p-6 safe-bottom-padding overflow-y-auto max-w-5xl mx-auto w-full space-y-6">
      {/* CARD 1: SELETTORE MODELLO DI IMMAGINE */}
      <div className="rounded-2xl border border-[#ECE9E2] bg-white p-5 space-y-4 shadow-lg backdrop-blur-sm">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-[#ECE9E2] pb-3">
          <div>
            <h3 className="text-base font-semibold text-zinc-900 flex items-center gap-2">
              <Wand2 className="h-5 w-5 text-blue-700" />
              Studio Generazione Immagini & Arte Locale
            </h3>
            <p className="text-xs text-zinc-600 mt-0.5">
              Genera foto, illustrazioni e concept art con accelerazione nativa su {serverGpuName} ({serverGpuVram}).
            </p>
          </div>
          <div className="flex items-center gap-2">
            <span className="px-2.5 py-1 rounded-full text-[11px] font-semibold bg-emerald-500/10 text-emerald-700 border border-emerald-500/30 flex items-center gap-1.5">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-600 animate-pulse"></span>
              GPU Arbiter Attivo
            </span>
          </div>
        </div>

        {/* SELEZIONE MODELLO */}
        <div className="space-y-2">
          <label className="text-xs font-semibold text-zinc-700 uppercase tracking-wider flex items-center justify-between">
            <span>Scegli il Modello di Generazione:</span>
            <span className="text-[11px] font-normal text-blue-700">{serverGpuName} ({serverGpuVram})</span>
          </label>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
            {imageModels.map(m => {
              const isSelected = selectedImageModel === m.id;
              return (
                <div
                  key={m.id}
                  onClick={() => {
                    setSelectedImageModel(m.id);
                    setMediaSteps(m.default_steps);
                    setMediaGuidance(m.default_guidance);
                  }}
                  className={`relative rounded-xl p-3.5 border cursor-pointer transition-all duration-200 flex flex-col justify-between ${
                    isSelected
                      ? 'bg-blue-50/80 border-blue-600 ring-1 ring-blue-600/35 shadow-md'
                      : 'bg-[#FBFAF7] border-[#ECE9E2] hover:border-[#ECE9E2] hover:bg-white'
                  }`}
                >
                  <div className="space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-sm text-zinc-900">{m.name}</span>
                      {isSelected && <span className="h-2 w-2 rounded-full bg-blue-600"></span>}
                    </div>
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <span className="inline-block px-2 py-0.5 rounded text-[10px] font-medium bg-blue-600/10 text-blue-700 border border-blue-600/30">
                        {m.badge}
                      </span>
                      {m.is_cached ? (
                        <span className="inline-block px-2 py-0.5 rounded text-[10px] font-semibold bg-emerald-500/20 text-emerald-700 border border-emerald-500/40">
                          ⚡ Pronto Offline (0s attesa)
                        </span>
                      ) : m.cached_gb && m.cached_gb > 0 ? (
                        <span className="inline-block px-2 py-0.5 rounded text-[10px] font-semibold bg-cyan-500/20 text-sky-700 border border-cyan-500/40">
                          💾 {m.cached_gb} GB già su PC (mancano ~{((m.total_gb || 23.2) - m.cached_gb).toFixed(1)} GB)
                        </span>
                      ) : (
                        <span className="inline-block px-2 py-0.5 rounded text-[10px] font-medium bg-amber-500/15 text-amber-700 border border-amber-500/30">
                          🌐 Download Richiesto
                        </span>
                      )}
                    </div>
                    <p className="text-[11px] text-zinc-600 line-clamp-3 leading-relaxed">{m.description}</p>
                  </div>

                  <div className="mt-3 pt-2 border-t border-[#ECE9E2] flex items-center justify-between text-[10px] text-zinc-500 font-medium">
                    <span>VRAM: ~{Math.round(m.vram_mb / 1024)} GB • {m.default_steps} Passi</span>
                    <button
                      type="button"
                      onClick={e => {
                        e.stopPropagation();
                        const newS = { ...settings, default_image_model: m.id };
                        setSettings(newS);
                        setSelectedImageModel(m.id);
                        onSaveGlobalSettings(newS);
                      }}
                      className={`px-2 py-0.5 rounded text-[10px] font-semibold transition-colors cursor-pointer ${
                        (settings.default_image_model || selectedImageModel) === m.id
                          ? 'bg-amber-500/20 text-amber-700 border border-amber-500/40'
                          : 'bg-[#F3F1EA] hover:bg-[#ECE9E2] text-zinc-600 hover:text-zinc-800 border border-[#ECE9E2]'
                      }`}
                      title="Imposta questo modello come predefinito per tutte le future sessioni"
                    >
                      {(settings.default_image_model || selectedImageModel) === m.id ? '⭐ Predefinito' : 'Imposta Predefinito'}
                    </button>
                  </div>
                </div>
              );
            })}
          </div>

          <div className="pt-2">
            <ModelDiscoverBar
              kind="image"
              getApi={getApi}
              hwLabel={serverGpuName}
              onImageModelSelected={(repoId, isTurbo) => {
                onFetchImageModels();
                setSelectedImageModel(repoId);
                setMediaSteps(isTurbo ? 4 : 24);
                setMediaGuidance(isTurbo ? 0.0 : 5.5);
              }}
            />
          </div>
        </div>

        {/* CARD 2: PROMPT & ASPECT RATIO & IMAGE-TO-IMAGE */}
        <div className="space-y-4 pt-2">
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <label className="text-xs font-semibold text-zinc-700 flex items-center gap-1.5">
                <ImageIcon className="h-4 w-4 text-blue-700" />
                <span>Foto di Partenza (Image Editing / Variazione):</span>
              </label>
              <span className="text-[10px] text-zinc-500 font-medium">Opzionale (Qwen Multimodale)</span>
            </div>

            {!inputImage ? (
              <div
                onClick={() => fileInputRef.current?.click()}
                className="border-2 border-dashed border-[#ECE9E2] hover:border-blue-600/50 hover:bg-blue-50/80 rounded-xl p-3 flex flex-col sm:flex-row items-center justify-center gap-3 cursor-pointer transition-all text-center sm:text-left group"
              >
                <input ref={fileInputRef} type="file" accept="image/*" className="hidden" onChange={onImageUpload} />
                <div className="h-8 w-8 rounded-full bg-[#F3F1EA] group-hover:bg-blue-600/10 text-zinc-600 group-hover:text-blue-700 flex items-center justify-center transition-colors shrink-0">
                  <Upload className="h-4 w-4" />
                </div>
                <div>
                  <div className="text-xs font-medium text-zinc-800 group-hover:text-blue-700">
                    Carica una foto dal dispositivo per modificarla con un prompt
                  </div>
                  <div className="text-[10px] text-zinc-500">
                    Oppure clicca &quot;Modifica&quot; su qualsiasi immagine nella galleria locale sotto
                  </div>
                </div>
              </div>
            ) : (
              <div className="p-3 rounded-xl bg-blue-50/80 border border-blue-600/40 space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-3 min-w-0">
                    <img src={inputImage} alt="Reference" className="h-14 w-14 object-cover rounded-lg border border-blue-600/40 shadow-sm shrink-0" />
                    <div className="space-y-0.5 min-w-0">
                      <div className="flex items-center gap-1.5 flex-wrap">
                        <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-blue-600/12 text-blue-700 border border-blue-600/40">
                          Foto Base Attiva
                        </span>
                        <span className="text-xs font-medium text-zinc-800 truncate">{inputImageName || 'Foto selezionata'}</span>
                      </div>
                      <p className="text-[11px] text-zinc-600 leading-snug">
                        Il modello Qwen3-VL 8B analizzerà questa immagine per applicare le modifiche richieste nel prompt.
                      </p>
                    </div>
                  </div>

                  <button
                    type="button"
                    onClick={onClearInputImage}
                    className="p-1.5 rounded-lg text-zinc-600 hover:text-red-700 hover:bg-[#F3F1EA] transition-colors shrink-0"
                    title="Rimuovi foto di partenza"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>

                <div className="pt-2 border-t border-blue-600/20 space-y-1">
                  <div className="flex justify-between text-xs">
                    <span className="text-zinc-700 font-medium">Intensità Modifica (Denoise):</span>
                    <span className="font-semibold text-blue-700">
                      {Math.round(inputImageDenoise * 100)}%{' '}
                      {inputImageDenoise >= 0.95
                        ? '(Sfondo & Scena nuova col soggetto)'
                        : inputImageDenoise <= 0.5
                          ? '(Ritocchi minimi alla foto)'
                          : '(Trasformazione parziale)'}
                    </span>
                  </div>
                  <input
                    type="range"
                    min="0.2"
                    max="1.0"
                    step="0.05"
                    value={inputImageDenoise}
                    onChange={e => setInputImageDenoise(parseFloat(e.target.value))}
                    className="w-full accent-purple-500 h-1.5 bg-[#F3F1EA] rounded-lg cursor-pointer"
                  />
                  <p className="text-[10px] text-zinc-600">
                    {inputImageDenoise >= 0.9
                      ? '💡 Ideale per cambiare completamente ambiente (es. dal divano alla spiaggia) preservando il soggetto.'
                      : '💡 Ideale per piccole modifiche preservando la stanza e la composizione originaria.'}
                  </p>
                </div>
              </div>
            )}

            {/* Fase 5.3: maschera inpainting — solo con foto di partenza */}
            {inputImage && (
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <label className="text-xs font-semibold text-zinc-700 flex items-center gap-1.5">
                    <ImageIcon className="h-4 w-4 text-purple-700" />
                    <span>Maschera Inpainting:</span>
                  </label>
                  <span className="text-[10px] text-zinc-500 font-medium">Bianco = zona da rigenerare</span>
                </div>
                {!maskImage ? (
                  <div
                    onClick={() => maskInputRef.current?.click()}
                    className="border-2 border-dashed border-[#ECE9E2] hover:border-purple-600/50 hover:bg-purple-50/80 rounded-xl p-2.5 flex items-center justify-center gap-2 cursor-pointer transition-all group"
                  >
                    <input ref={maskInputRef} type="file" accept="image/*" className="hidden" onChange={onMaskUpload} />
                    <Upload className="h-3.5 w-3.5 text-zinc-600 group-hover:text-purple-700" />
                    <span className="text-[11px] text-zinc-700 group-hover:text-purple-700">
                      Carica una maschera (bianco = rigenera, nero = mantieni)
                    </span>
                  </div>
                ) : (
                  <div className="p-2 rounded-xl bg-purple-50/80 border border-purple-600/40 flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 min-w-0">
                      <img src={maskImage} alt="Maschera" className="h-10 w-10 object-cover rounded-lg border border-purple-600/40 shrink-0" />
                      <span className="text-xs font-medium text-zinc-800 truncate">{maskImageName || 'Maschera attiva'}</span>
                    </div>
                    <button
                      type="button"
                      onClick={onClearMaskImage}
                      className="p-1.5 rounded-lg text-zinc-600 hover:text-red-700 hover:bg-[#F3F1EA] transition-colors shrink-0"
                      title="Rimuovi maschera"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  </div>
                )}
              </div>
            )}
          </div>

          <div className="space-y-2">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <label className="text-xs font-semibold text-zinc-700">Prompt Descrittivo:</label>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={onEnhancePrompt}
                  disabled={!imagePrompt.trim() || isEnhancingPrompt}
                  className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-blue-600/10 hover:bg-blue-600/20 border border-blue-600/30 text-blue-700 hover:text-blue-900 hover:border-blue-600/50 text-[11px] font-semibold transition-all shadow-sm active:scale-95 disabled:opacity-40 disabled:cursor-not-allowed"
                  title="Espandi e arricchisci questo prompt con il modello LLM locale"
                >
                  <Sparkles className={`h-3 w-3 text-blue-700 ${isEnhancingPrompt ? 'animate-spin' : ''}`} />
                  <span>{isEnhancingPrompt ? 'Miglioramento...' : '✨ Migliora con AI'}</span>
                </button>
                <span className="text-zinc-600">•</span>
                <button
                  type="button"
                  onClick={() =>
                    setImagePrompt(
                      inputImage
                        ? 'Aggiungi occhiali da sole vintage e trasforma lo sfondo in una spiaggia al tramonto con luci dorate'
                        : 'Primo piano cinematografico di un gatto samurai con armatura cyberpunk luminescente sotto la pioggia di Neo-Tokyo, illuminazione volumetrica al neon, 8k raytracing',
                    )
                  }
                  className="text-[10px] text-blue-700 hover:text-blue-700 underline"
                >
                  {inputImage ? 'Modifica Es. 1' : 'Esempio 1'}
                </button>
                <span className="text-zinc-600">•</span>
                <button
                  type="button"
                  onClick={() =>
                    setImagePrompt(
                      inputImage
                        ? 'Trasforma lo stile in un dipinto a olio impressionista ad alto contrasto con pennellate visibili'
                        : 'Ritratto fotorealistico in stile National Geographic di una ragazza che legge un libro antico in una biblioteca gotica con raggi di sole polverosi, bokeh, 35mm f/1.4',
                    )
                  }
                  className="text-[10px] text-blue-700 hover:text-blue-700 underline"
                >
                  {inputImage ? 'Modifica Es. 2' : 'Esempio 2'}
                </button>
              </div>
            </div>
            <textarea
              value={imagePrompt}
              onChange={e => setImagePrompt(e.target.value)}
              placeholder={
                inputImage
                  ? 'Descrivi le modifiche da applicare alla foto... es: Cambia il colore del vestito in verde smeraldo, aggiungi illuminazione soffusa da candele...'
                  : 'Descrivi nei dettagli cosa vuoi creare... es: Paesaggio montano al tramonto con lago cristallino che riflette le cime innevate, atmosfera mistica...'
              }
              rows={3}
              className="w-full bg-[#FBFAF7] border border-[#ECE9E2] rounded-xl p-3 text-sm text-zinc-900 placeholder-zinc-400 focus:outline-none focus:border-blue-600 focus:ring-1 focus:ring-purple-500/40"
            />
          </div>

          <div className="space-y-2">
            <label className="text-xs font-semibold text-zinc-700">Formato & Proporzioni:</label>
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
              {[
                { id: '1:1', label: '1:1 Quadrato', desc: '1024x1024 (Post / Avatar)' },
                { id: '16:9', label: '16:9 Orizzontale', desc: '1280x720 (Desktop / Cinema)' },
                { id: '9:16', label: '9:16 Verticale', desc: '720x1280 (Stories / Mobile)' },
                { id: '4:3', label: '4:3 Classico', desc: '1152x864 (Fotografia)' },
                { id: '3:4', label: '3:4 Ritratto', desc: '864x1152 (Poster)' },
              ].map(ar => (
                <button
                  key={ar.id}
                  type="button"
                  onClick={() => setAspectRatio(ar.id as any)}
                  className={`p-2.5 rounded-xl border text-left transition-all ${
                    aspectRatio === ar.id
                      ? 'bg-blue-50/80 border-blue-600 text-blue-700 ring-1 ring-purple-500/40'
                      : 'bg-[#FBFAF7] border-[#ECE9E2] text-zinc-600 hover:bg-white hover:text-zinc-800'
                  }`}
                >
                  <div className="font-semibold text-xs text-zinc-800">{ar.label}</div>
                  <div className="text-[10px] text-zinc-500 mt-0.5">{ar.desc}</div>
                </button>
              ))}
            </div>
          </div>

          <div>
            <button
              type="button"
              onClick={() => setShowAdvancedMedia(!showAdvancedMedia)}
              className="flex items-center gap-1.5 text-xs text-zinc-600 hover:text-zinc-800 font-medium py-1"
            >
              <SlidersHorizontal className="h-3.5 w-3.5 text-blue-700" />
              <span>Parametri Avanzati (Passi, Guidance, Seed)</span>
              <ChevronDown className={`h-3.5 w-3.5 transition-transform ${showAdvancedMedia ? 'rotate-180' : ''}`} />
            </button>

            {showAdvancedMedia && (
              <div className="mt-2.5 p-3.5 rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] grid grid-cols-1 sm:grid-cols-3 gap-4">
                <div className="space-y-1">
                  <div className="flex justify-between text-xs text-zinc-700">
                    <span>Passi (Steps):</span>
                    <span className="font-semibold text-blue-700">{mediaSteps}</span>
                  </div>
                  <input
                    type="range"
                    min="4"
                    max="60"
                    step="1"
                    value={mediaSteps}
                    onChange={e => setMediaSteps(parseInt(e.target.value))}
                    className="w-full accent-purple-500 h-1.5 bg-[#F3F1EA] rounded-lg cursor-pointer"
                  />
                </div>

                <div className="space-y-1">
                  <div className="flex justify-between text-xs text-zinc-700">
                    <span>Guidance Scale:</span>
                    <span className="font-semibold text-blue-700">{mediaGuidance.toFixed(1)}</span>
                  </div>
                  <input
                    type="range"
                    min="0"
                    max="10"
                    step="0.5"
                    value={mediaGuidance}
                    onChange={e => setMediaGuidance(parseFloat(e.target.value))}
                    className="w-full accent-purple-500 h-1.5 bg-[#F3F1EA] rounded-lg cursor-pointer"
                  />
                </div>

                <div className="space-y-1">
                  <div className="flex justify-between text-xs text-zinc-700">
                    <span>Seed (Casuale se vuoto):</span>
                  </div>
                  <input
                    type="text"
                    placeholder="es: 42 o lascia vuoto"
                    value={mediaSeed}
                    onChange={e => setMediaSeed(e.target.value)}
                    className="w-full bg-white border border-[#ECE9E2] rounded-lg px-2.5 py-1 text-xs text-zinc-800 placeholder-zinc-400 focus:outline-none focus:border-blue-600"
                  />
                </div>

                <div className="sm:col-span-3 pt-2 border-t border-[#ECE9E2] grid grid-cols-1 sm:grid-cols-3 gap-3 items-end">
                  <div className="sm:col-span-2 space-y-1">
                    <label className="text-xs text-zinc-700 block">LoRA Opzionale ({loras.length} trovate in loras/):</label>
                    <select
                      value={selectedLora}
                      onChange={e => setSelectedLora(e.target.value)}
                      className="w-full bg-white border border-[#ECE9E2] rounded-lg px-2.5 py-1.5 text-xs text-zinc-800 focus:outline-none focus:border-blue-600"
                    >
                      <option value="">Nessuna LoRA</option>
                      {loras.map(l => (
                        <option key={l.id} value={l.id}>
                          {l.name} ({l.size_mb} MB)
                        </option>
                      ))}
                    </select>
                  </div>
                  <div className="space-y-1">
                    <div className="flex justify-between text-xs text-zinc-700">
                      <span>Peso LoRA:</span>
                      <span className="font-semibold text-blue-700">{loraScale.toFixed(2)}</span>
                    </div>
                    <input
                      type="range"
                      min="0.1"
                      max="1.5"
                      step="0.05"
                      disabled={!selectedLora}
                      value={loraScale}
                      onChange={e => setLoraScale(parseFloat(e.target.value))}
                      className="w-full accent-purple-500 h-1.5 bg-[#F3F1EA] rounded-lg cursor-pointer disabled:opacity-40"
                    />
                  </div>
                </div>
              </div>
            )}
          </div>

          <div className="p-3 rounded-xl bg-[#FBFAF7] border border-[#ECE9E2] text-xs text-zinc-600 flex items-start gap-2.5">
            <Cpu className="h-4 w-4 text-blue-700 shrink-0 mt-0.5" />
            <div className="text-[11px] leading-relaxed">
              <span className="font-semibold text-zinc-800">Scambio Intelligente di Memoria: </span>
              Dato che i modelli LLM occupano gran parte della VRAM della GPU, durante la generazione di immagini il motore esegue lo swap dinamico della VRAM per caricare il modello di diffusione (Qwen-Image / FLUX) e restituire la chat al termine, preservando l&apos;integrità del sistema.
            </div>
          </div>

          <div className="pt-2">
            <button
              onClick={onGenerateImage}
              disabled={!imagePrompt.trim() || isMediaJobBusyUi(mediaJob.status)}
              className={`w-full py-3 px-4 rounded-xl font-medium text-sm flex items-center justify-center gap-2 shadow-lg transition-all ${
                !imagePrompt.trim() || isMediaJobBusyUi(mediaJob.status)
                  ? 'bg-[#F3F1EA] text-zinc-500 cursor-not-allowed border border-[#ECE9E2]'
                  : 'bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white active:scale-[0.99] border border-purple-400/30'
              }`}
            >
              <Wand2 className="h-4 w-4" />
              <span>
                {mediaJob.status === 'submitting'
                  ? t('mediaSubmitting')
                  : mediaJob.status === 'cancelling'
                    ? t('mediaCancelling')
                    : isMediaJobGpuActive(mediaJob.status)
                      ? 'Generazione / Download in corso sulla GPU...'
                      : inputImage
                        ? `Modifica Foto con ${imageModels.find(m => m.id === selectedImageModel)?.name || 'Qwen-Image 2.1'}`
                        : `Genera Immagine con ${imageModels.find(m => m.id === selectedImageModel)?.name || 'Modello'}`}
              </span>
            </button>
          </div>
        </div>
      </div>

      {/* BANNER MOTORE OCCUPATO (200 negativo / 409) CON "VEDI LAVORO ATTIVO" */}
      {busyNotice && (
        <div className="rounded-2xl border border-amber-500/40 bg-amber-50/90 p-4 text-xs text-amber-900 flex flex-col sm:flex-row sm:items-center justify-between gap-3 shadow-sm">
          <div className="space-y-1">
            <div className="font-semibold text-amber-800">{t('mediaBusyTitle')}</div>
            <p className="text-amber-800/90">{busyNotice.message}</p>
          </div>
          <div className="flex items-center gap-2 shrink-0">
            {onViewActiveJob && (
              <button
                type="button"
                onClick={onViewActiveJob}
                className="px-3 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-[11px] font-semibold transition-colors cursor-pointer"
              >
                {t('mediaViewActiveJob')}
              </button>
            )}
            {onDismissBusyNotice && (
              <button
                type="button"
                onClick={onDismissBusyNotice}
                className="px-2.5 py-1.5 rounded-lg bg-white hover:bg-amber-100 border border-amber-300 text-amber-800 text-[11px] font-medium transition-colors cursor-pointer"
              >
                Chiudi
              </button>
            )}
          </div>
        </div>
      )}

      {/* BANNER ERRORE RICHIESTA / RETE ASSENTE (prompt e parametri conservati) */}
      {requestError && (
        <div className="rounded-2xl border border-red-500/40 bg-red-50/85 p-4 text-xs text-red-800 flex items-start justify-between gap-3 shadow-sm">
          <div className="space-y-0.5">
            <div className="font-semibold text-red-700">Richiesta non confermata</div>
            <p>{requestError}</p>
          </div>
          {onDismissRequestError && (
            <button
              type="button"
              onClick={onDismissRequestError}
              className="px-2.5 py-1 rounded-lg bg-white hover:bg-red-100 border border-red-300 text-red-700 text-[11px] font-medium shrink-0 cursor-pointer"
            >
              Chiudi
            </button>
          )}
        </div>
      )}

      {/* BANNER STATI TRANSITORI NON ANCORA CONFERMATI: INVIO / ANNULLAMENTO RICHIESTO */}
      {(mediaJob.status === 'submitting' || mediaJob.status === 'cancelling') && (
        <div className="rounded-2xl border border-indigo-400/40 bg-indigo-50/80 p-4 flex items-center gap-3 text-xs text-indigo-800 shadow-sm">
          <RefreshCw className="h-4 w-4 text-indigo-700 animate-spin shrink-0" />
          <span className="font-semibold">
            {mediaJob.message || (mediaJob.status === 'submitting' ? t('mediaSubmitting') : t('mediaCancelling'))}
          </span>
        </div>
      )}

      {/* BANNER ANNULLATO / SCADUTO */}
      {(mediaJob.status === 'cancelled' || mediaJob.status === 'timed_out') && (
        <div className="rounded-2xl border border-zinc-300 bg-[#F3F1EA] p-4 flex items-center justify-between gap-3 text-xs text-zinc-700 shadow-sm">
          <span className="font-medium">
            {mediaJob.message || (mediaJob.status === 'timed_out' ? t('mediaTimedOut') : t('mediaCancelled'))}
          </span>
          <button
            type="button"
            onClick={() => setMediaJob({ status: 'idle', progress_pct: 0, message: '' })}
            className="px-2.5 py-1 rounded-lg bg-white hover:bg-zinc-100 border border-zinc-300 text-zinc-700 text-[11px] font-medium cursor-pointer"
          >
            Chiudi
          </button>
        </div>
      )}

      {/* CARD 3: BANNER STATO LIVE & PROGRESS BAR CON ANNULLA */}
      {isMediaJobGpuActive(mediaJob.status) && (
        <div className="rounded-2xl border border-blue-600/40 bg-blue-50/80 p-5 space-y-3.5 shadow-md">
          <div className="flex items-center justify-between text-xs">
            <div className="flex items-center gap-2">
              <RefreshCw className="h-4 w-4 text-blue-700 animate-spin" />
              <span className="font-semibold text-blue-700">{mediaJob.message || 'Elaborazione in corso...'}</span>
              {mediaJob.status === 'swapping_vram' && (
                <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-500/20 text-amber-700 border border-amber-500/40">
                  🔄 Switch Modello
                </span>
              )}
              {mediaJob.status === 'downloading' && (
                <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-cyan-500/20 text-sky-700 border border-cyan-500/40">
                  📥 Download Pesi
                </span>
              )}
              {mediaJob.status === 'loading_model' && (
                <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-blue-600/12 text-blue-700 border border-blue-600/40">
                  ⚙️ Allocazione VRAM
                </span>
              )}
              {mediaJob.status === 'generating' && (
                <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-500/20 text-emerald-700 border border-emerald-500/40">
                  ✨ Campionamento
                </span>
              )}
            </div>
            <div className="flex items-center gap-3">
              <span className="font-bold text-blue-700 text-sm">{mediaJob.progress_pct}%</span>
              <button
                onClick={onCancelMedia}
                className="px-2.5 py-1 rounded-lg bg-red-50/80 hover:bg-red-50/80 border border-red-500/50 text-red-700 text-[11px] font-medium transition-colors"
              >
                Annulla
              </button>
            </div>
          </div>

          <div className="w-full bg-white rounded-full h-2.5 overflow-hidden border border-blue-200">
            <div
              className="bg-gradient-to-r from-purple-500 to-indigo-500 h-2.5 rounded-full transition-all duration-300"
              style={{ width: `${mediaJob.progress_pct}%` }}
            />
          </div>

          {mediaJob.download_info && (
            <div className="flex items-center justify-between text-[11px] text-sky-700 bg-sky-50/80 border border-cyan-800/40 px-3 py-1.5 rounded-lg">
              <span>
                Avanzamento download: <strong>{mediaJob.download_info.downloaded_gb} GB</strong> di{' '}
                <strong>{mediaJob.download_info.total_gb} GB</strong>
              </span>
              <span>{mediaJob.download_info.pct}% scaricato</span>
            </div>
          )}

          {mediaJob.step_info && (
            <div className="flex items-center justify-between text-[11px] text-emerald-700 bg-emerald-50/80 border border-emerald-800/40 px-3 py-1.5 rounded-lg">
              <span>
                Passo di denoising: <strong>{mediaJob.step_info.current_step}</strong> /{' '}
                <strong>{mediaJob.step_info.total_steps}</strong>
              </span>
              {mediaJob.step_info.eta_seconds !== null && mediaJob.step_info.eta_seconds !== undefined && (
                <span>Tempo stimato: ~{mediaJob.step_info.eta_seconds.toFixed(1)}s</span>
              )}
            </div>
          )}

          {mediaJob.logs && mediaJob.logs.length > 0 && (
            <div className="rounded-xl border border-[#ECE9E2] bg-[#FBFAF7] p-3 space-y-2 text-[11px] font-mono shadow-inner">
              <div className="flex items-center justify-between text-zinc-600 border-b border-[#ECE9E2] pb-1.5">
                <span className="flex items-center gap-1.5 font-semibold text-zinc-800">
                  <Terminal className="h-3.5 w-3.5 text-blue-700" />
                  Log Motore & Eventi Switch GPU
                </span>
                <span className="text-[10px] text-zinc-500">{mediaJob.logs.length} eventi</span>
              </div>
              <div className="max-h-32 overflow-y-auto space-y-1 pr-1 custom-scrollbar">
                {mediaJob.logs.map((logLine, idx) => (
                  <div key={idx} className="leading-tight text-zinc-600">
                    {logLine.includes('❌') ? (
                      <span className="text-red-700">{logLine}</span>
                    ) : logLine.includes('✅') || logLine.includes('🎉') ? (
                      <span className="text-emerald-700">{logLine}</span>
                    ) : logLine.includes('🔄') ? (
                      <span className="text-amber-700 font-semibold">{logLine}</span>
                    ) : logLine.includes('📥') ? (
                      <span className="text-sky-700">{logLine}</span>
                    ) : (
                      <span>{logLine}</span>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {mediaJob.status === 'downloading' && (
            <p className="text-[11px] text-zinc-600 leading-normal">
              💡 <span className="text-zinc-700 font-medium">Suggerimento:</span> Se il download dei pesi richiede troppo tempo sulla tua connessione, puoi cliccare <span className="text-red-700 font-medium">Annulla</span> e scegliere un modello già segnato con <span className="text-emerald-700 font-medium">⚡ Pronto in locale</span> oppure un modello leggero come <span className="text-blue-700 font-medium">SDXL Turbo / Realistic Vision</span>.
            </p>
          )}
        </div>
      )}

      {mediaJob.status === 'error' && (
        <div className="rounded-2xl border border-red-500/40 bg-red-50/80 p-4 text-xs text-red-700 space-y-3 shadow-lg select-text">
          <div className="flex items-center justify-between border-b border-red-500/20 pb-2">
            <div className="flex items-center gap-2 font-semibold text-red-700">
              <span className="text-sm">⚠️</span>
              <span>Dettagli Errore Generazione</span>
            </div>
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={async () => {
                  const errText = mediaJob.error || mediaJob.message || 'Errore sconosciuto';
                  const ok = await copyTextUniversal(errText);
                  if (ok) {
                    setCopiedError(true);
                    setTimeout(() => setCopiedError(false), 2500);
                  }
                }}
                className="flex items-center gap-1 px-2.5 py-1 rounded-lg bg-red-600/10 hover:bg-red-600/20 text-red-700 text-[11px] font-medium border border-red-300 transition-colors active:scale-95 cursor-pointer"
                title="Copia l'intero errore negli appunti per incollarlo in chat"
              >
                {copiedError ? <Check className="h-3.5 w-3.5 text-emerald-700" /> : <Copy className="h-3.5 w-3.5" />}
                <span>{copiedError ? 'Copiato!' : 'Copia Errore'}</span>
              </button>
              <button
                type="button"
                onClick={() => setMediaJob({ status: 'idle', progress_pct: 0, message: '' })}
                className="px-2.5 py-1 rounded-lg bg-[#F3F1EA] hover:bg-[#ECE9E2] text-zinc-700 text-[11px] font-medium transition-colors cursor-pointer"
              >
                Chiudi
              </button>
            </div>
          </div>
          <div className="max-h-52 overflow-y-auto p-3 rounded-xl bg-red-50 border border-red-300 font-mono text-[11px] text-red-800 whitespace-pre-wrap break-all select-all leading-relaxed">
            {mediaJob.error || mediaJob.message || "Errore durante la generazione dell'immagine."}
          </div>
          <p className="text-[10px] text-zinc-600">
            💡 <em>Puoi cliccare su <strong>&quot;Copia Errore&quot;</strong> o selezionare direttamente il testo qui sopra per fare copia e incolla senza dover inviare screenshot.</em>
          </p>
        </div>
      )}

      {/* CARD 4: GALLERIA IMMAGINI GENERATE */}
      <div className="rounded-2xl border border-[#ECE9E2] bg-white p-5 space-y-4 shadow-md">
        <div className="flex items-center justify-between border-b border-[#ECE9E2] pb-3">
          <div className="flex items-center gap-2">
            <Layers className="h-5 w-5 text-blue-700" />
            <h3 className="text-base font-semibold text-zinc-900">{t('gallery')}</h3>
            <span className="text-xs text-zinc-600 bg-[#F3F1EA] px-2 py-0.5 rounded-full">{gallery.length} {t('creations')}</span>
          </div>
          <div className="flex items-center gap-2">
            <div className="relative">
              <Search className="absolute left-2 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-zinc-500" />
              <input
                value={galleryQuery}
                onChange={e => setGalleryQuery(e.target.value)}
                placeholder={t('searchGallery')}
                className="pl-7 pr-2 py-1.5 rounded-lg border border-[#ECE9E2] bg-[#FBFAF7] text-xs text-zinc-800 placeholder:text-zinc-500 focus:outline-none focus:border-blue-600/60 w-36 sm:w-52"
              />
            </div>
            <button
              onClick={() => { setCompareMode(v => !v); setCompareIds([]); setShowCompare(false); }}
              className={`p-1.5 rounded-lg transition-colors ${compareMode ? 'bg-blue-600 text-white' : 'text-zinc-600 hover:text-zinc-800 hover:bg-[#F3F1EA]'}`}
              title={t('compareToggle')}
            >
              <Columns2 className="h-4 w-4" />
            </button>
            {compareItems.length === 2 && (
              <button
                onClick={() => setShowCompare(true)}
                className="px-2.5 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-medium shadow-md"
              >
                {t('compareBtn')}
              </button>
            )}
            <button
              onClick={onFetchGallery}
              disabled={loadingGallery}
              className="p-1.5 rounded-lg text-zinc-600 hover:text-zinc-800 hover:bg-[#F3F1EA] transition-colors"
              title={t('refreshGallery')}
            >
              <RefreshCw className={`h-4 w-4 ${loadingGallery ? 'animate-spin' : ''}`} />
            </button>
          </div>
        </div>

        {gallery.length === 0 ? (
          <div className="py-12 text-center space-y-2">
            <div className="flex justify-center">
              <ImageIcon className="h-10 w-10 text-zinc-600" />
            </div>
            <p className="text-xs text-zinc-600">{t('noImages')}</p>
            <p className="text-[11px] text-zinc-500">
              Scrivi un prompt sopra e sperimenta con Qwen-Image 2.1 o FLUX per iniziare la tua collezione.
            </p>
          </div>
        ) : filteredGallery.length === 0 ? (
          <div className="py-10 text-center">
            <p className="text-xs text-zinc-600">{t('noSearchResults')}</p>
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-4">
            {compareMode && (
              <div className="sm:col-span-full text-[11px] text-blue-700 bg-blue-600/10 border border-blue-600/30 rounded-lg px-3 py-2">
                {t('compareHint')}
              </div>
            )}
            {filteredGallery.map(item => {
              const isSel = compareIds.includes(item.id);
              return (
              <div
                key={item.id}
                onClick={() => (compareMode ? toggleCompare(item.id) : setSelectedGalleryItem(item))}
                className={`group relative rounded-xl overflow-hidden border bg-[#FBFAF7] hover:border-blue-600/50 cursor-pointer transition-all duration-200 shadow-md flex flex-col ${isSel ? 'border-blue-600 ring-2 ring-blue-600' : 'border-[#ECE9E2]'}`}
              >
                <div className="aspect-square w-full bg-white overflow-hidden relative">
                  {compareMode && isSel && (
                    <span className="absolute top-2 left-2 z-10 h-6 w-6 rounded-full bg-blue-600 text-white text-xs font-bold flex items-center justify-center shadow-md">
                      {compareIds.indexOf(item.id) + 1}
                    </span>
                  )}
                  <img
                    src={withApiToken(getApi(item.url))}
                    alt={item.prompt}
                    loading="lazy"
                    className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
                  />
                  <div className="absolute inset-0 bg-gradient-to-t from-black/80 via-transparent to-transparent opacity-0 group-hover:opacity-100 transition-opacity flex items-end justify-between p-3">
                    <button
                      onClick={e => {
                        e.stopPropagation();
                        onApplyImageAsReference(item);
                      }}
                      className="text-[10px] text-zinc-900 bg-[#2563EB]/90 hover:bg-blue-700 px-2.5 py-1 rounded-lg backdrop-blur-xs flex items-center gap-1 transition-colors shadow-md"
                      title="Usa come foto di partenza per modificarla"
                    >
                      <Wand2 className="h-3 w-3" /> Modifica
                    </button>
                    <a
                      href={withApiToken(getApi(item.url))}
                      download={item.filename}
                      onClick={e => e.stopPropagation()}
                      className="p-1.5 rounded-lg bg-[#F3F1EA] text-zinc-900 hover:bg-[#2563EB] transition-colors"
                      title="Scarica HD"
                    >
                      <Download className="h-3.5 w-3.5" />
                    </a>
                  </div>
                </div>

                <div className="p-3 space-y-1.5 flex-1 flex flex-col justify-between">
                  <div className="space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="px-1.5 py-0.5 rounded text-[9px] font-semibold bg-blue-600/10 text-blue-700 border border-blue-600/30">
                        {item.model_name || 'Diffuser'}
                      </span>
                      <span className="text-[10px] text-zinc-500">
                        {item.width}x{item.height}
                      </span>
                    </div>
                    <p className="text-xs text-zinc-700 line-clamp-2 leading-relaxed" title={item.prompt}>
                      {item.prompt}
                    </p>
                  </div>

                  <div className="flex items-center justify-between pt-2 border-t border-[#ECE9E2] text-[10px] text-zinc-500">
                    <span>{new Date(item.created_at).toLocaleDateString()}</span>
                    <button
                      onClick={e => onDeleteGalleryItem(item.id, e)}
                      className="text-zinc-500 hover:text-red-700 p-1 rounded hover:bg-[#F3F1EA] transition-colors"
                      title="Elimina immagine"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              </div>
            );
            })}
          </div>
        )}
      </div>

      {/* LIGHTBOX MODALE A SCHERMO INTERO */}
      {selectedGalleryItem && (
        <div
          className="fixed inset-0 z-50 bg-black/90 backdrop-blur-md flex items-center justify-center p-4 sm:p-6"
          onClick={() => setSelectedGalleryItem(null)}
        >
          <div
            className="relative max-w-4xl w-full bg-[#FBFAF7] border border-[#ECE9E2] rounded-2xl overflow-hidden shadow-2xl flex flex-col max-h-[90dvh]"
            onClick={e => e.stopPropagation()}
          >
            <div className="p-4 border-b border-[#ECE9E2] flex items-center justify-between">
              <div className="flex items-center gap-2">
                <span className="px-2 py-0.5 rounded text-xs font-semibold bg-blue-600/10 text-blue-700 border border-blue-600/30">
                  {selectedGalleryItem.model_name}
                </span>
                <span className="text-xs text-zinc-600">
                  {selectedGalleryItem.width} × {selectedGalleryItem.height} px
                </span>
              </div>
              <button
                onClick={() => setSelectedGalleryItem(null)}
                className="p-1 rounded-lg text-zinc-600 hover:text-zinc-900 hover:bg-[#F3F1EA]"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="flex-1 overflow-auto flex items-center justify-center p-4 bg-black/50">
              <img
                src={withApiToken(getApi(selectedGalleryItem.url))}
                alt={selectedGalleryItem.prompt}
                className="max-h-[60dvh] max-w-full rounded-lg object-contain shadow-2xl"
              />
            </div>

            <div className="p-4 border-t border-[#ECE9E2] bg-white space-y-3">
              <div className="space-y-1">
                <span className="text-[11px] font-semibold uppercase text-zinc-500">Prompt:</span>
                <p className="text-xs text-zinc-800 leading-relaxed max-h-20 overflow-y-auto">{selectedGalleryItem.prompt}</p>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-[#ECE9E2] text-xs">
                <div className="flex items-center gap-3 text-[11px] text-zinc-600">
                  <span>Passi: <strong className="text-zinc-800">{selectedGalleryItem.steps}</strong></span>
                  <span>CFG: <strong className="text-zinc-800">{selectedGalleryItem.guidance}</strong></span>
                  {selectedGalleryItem.seed && (
                    <span>Seed: <strong className="text-zinc-800">{selectedGalleryItem.seed}</strong></span>
                  )}
                </div>

                <div className="flex items-center gap-2">
                  <button
                    onClick={() => onApplyImageAsReference(selectedGalleryItem)}
                    className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-xs text-white font-medium flex items-center gap-1.5 transition-colors shadow-md"
                    title="Usa questa foto come base per modificarla"
                  >
                    <Wand2 className="h-3.5 w-3.5" />
                    Modifica Foto
                  </button>
                  <button
                    onClick={() => onCopy(selectedGalleryItem.prompt, 'modal-prompt')}
                    className="px-3 py-1.5 rounded-lg bg-[#F3F1EA] hover:bg-[#ECE9E2] text-xs text-zinc-800 flex items-center gap-1.5 transition-colors"
                  >
                    {copiedId === 'modal-prompt' ? <Check className="h-3.5 w-3.5 text-emerald-700" /> : <Copy className="h-3.5 w-3.5" />}
                    Copia Prompt
                  </button>
                  <a
                    href={withApiToken(getApi(selectedGalleryItem.url))}
                    download={selectedGalleryItem.filename}
                    className="px-3 py-1.5 rounded-lg bg-[#2563EB] hover:bg-blue-700 text-xs text-white font-medium flex items-center gap-1.5 transition-colors shadow-md"
                  >
                    <Download className="h-3.5 w-3.5" />
                    Scarica HD
                  </a>
                </div>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* MODALE CONFRONTO 2 IMMAGINI */}
      {showCompare && compareItems.length === 2 && (
        <div
          className="fixed inset-0 z-50 bg-black/90 backdrop-blur-md flex items-center justify-center p-4"
          onClick={() => setShowCompare(false)}
        >
          <div
            className="relative max-w-5xl w-full bg-[#FBFAF7] border border-[#ECE9E2] rounded-2xl overflow-hidden shadow-2xl flex flex-col max-h-[92dvh]"
            onClick={e => e.stopPropagation()}
          >
            <div className="p-4 border-b border-[#ECE9E2] flex items-center justify-between bg-white">
              <div className="flex items-center gap-2">
                <Columns2 className="h-5 w-5 text-blue-700" />
                <h3 className="text-base font-semibold text-zinc-900">{t('compareTitle')}</h3>
              </div>
              <button
                onClick={() => setShowCompare(false)}
                className="p-1 rounded-lg text-zinc-600 hover:text-zinc-900 hover:bg-[#F3F1EA]"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="flex-1 overflow-auto p-4 space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                {compareItems.map(it => (
                  <div key={it.id} className="space-y-2">
                    <div className="rounded-xl overflow-hidden border border-[#ECE9E2] bg-black/60">
                      <img
                        src={withApiToken(getApi(it.url))}
                        alt={it.prompt}
                        className="w-full max-h-[38dvh] object-contain"
                      />
                    </div>
                    <div className="flex items-center justify-between text-[11px] text-zinc-600">
                      <span className="px-1.5 py-0.5 rounded bg-blue-600/10 text-blue-700 border border-blue-600/30 font-semibold">
                        {it.model_name || 'Diffuser'}
                      </span>
                      <span>{new Date(it.created_at).toLocaleString()}</span>
                    </div>
                  </div>
                ))}
              </div>

              <div className="rounded-xl border border-[#ECE9E2] bg-white divide-y divide-[#ECE9E2] overflow-hidden">
                {compareRows(compareItems[0], compareItems[1]).map(row => (
                  <div
                    key={row.label}
                    className={`grid grid-cols-[90px_1fr_1fr] gap-2 px-3 py-2 text-[11px] ${row.changed ? 'bg-amber-500/10' : ''}`}
                  >
                    <span className="font-semibold text-zinc-600 uppercase text-[10px] pt-0.5">{row.label}</span>
                    <span className="text-zinc-800 break-words whitespace-pre-wrap">{row.a}</span>
                    <span className={`break-words whitespace-pre-wrap ${row.changed ? 'text-amber-800 font-medium' : 'text-zinc-800'}`}>
                      {row.b}
                    </span>
                  </div>
                ))}
              </div>
              <p className="text-[10px] text-zinc-500">{t('diffLegend')}</p>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
