import React from 'react';
import {
  Check,
  ChevronDown,
  Copy,
  Cpu,
  Download,
  Image as ImageIcon,
  Layers,
  RefreshCw,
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
    onDeleteGalleryItem,
  } = props;

  return (
    <div className="flex-1 p-4 sm:p-6 overflow-y-auto max-w-5xl mx-auto w-full space-y-6">
      {/* CARD 1: SELETTORE MODELLO DI IMMAGINE */}
      <div className="rounded-2xl border border-zinc-800 bg-zinc-900/80 p-5 space-y-4 shadow-lg backdrop-blur-sm">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 border-b border-zinc-800/80 pb-3">
          <div>
            <h3 className="text-base font-semibold text-zinc-100 flex items-center gap-2">
              <Wand2 className="h-5 w-5 text-purple-400" />
              Studio Generazione Immagini & Arte Locale
            </h3>
            <p className="text-xs text-zinc-400 mt-0.5">
              Genera foto, illustrazioni e concept art con accelerazione nativa su {serverGpuName} ({serverGpuVram}).
            </p>
          </div>
          <div className="flex items-center gap-2">
            <span className="px-2.5 py-1 rounded-full text-[11px] font-semibold bg-emerald-500/10 text-emerald-400 border border-emerald-500/30 flex items-center gap-1.5">
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-400 animate-pulse"></span>
              GPU Arbiter Attivo
            </span>
          </div>
        </div>

        {/* SELEZIONE MODELLO */}
        <div className="space-y-2">
          <label className="text-xs font-semibold text-zinc-300 uppercase tracking-wider flex items-center justify-between">
            <span>Scegli il Modello di Generazione:</span>
            <span className="text-[11px] font-normal text-purple-400">{serverGpuName} ({serverGpuVram})</span>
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
                      ? 'bg-purple-950/30 border-purple-500 ring-1 ring-purple-500/50 shadow-md'
                      : 'bg-zinc-950/70 border-zinc-800/90 hover:border-zinc-700 hover:bg-zinc-900/60'
                  }`}
                >
                  <div className="space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-sm text-zinc-100">{m.name}</span>
                      {isSelected && <span className="h-2 w-2 rounded-full bg-purple-400"></span>}
                    </div>
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <span className="inline-block px-2 py-0.5 rounded text-[10px] font-medium bg-purple-500/15 text-purple-300 border border-purple-500/30">
                        {m.badge}
                      </span>
                      {m.is_cached ? (
                        <span className="inline-block px-2 py-0.5 rounded text-[10px] font-semibold bg-emerald-500/20 text-emerald-300 border border-emerald-500/40">
                          ⚡ Pronto Offline (0s attesa)
                        </span>
                      ) : m.cached_gb && m.cached_gb > 0 ? (
                        <span className="inline-block px-2 py-0.5 rounded text-[10px] font-semibold bg-cyan-500/20 text-cyan-300 border border-cyan-500/40">
                          💾 {m.cached_gb} GB già su PC (mancano ~{((m.total_gb || 23.2) - m.cached_gb).toFixed(1)} GB)
                        </span>
                      ) : (
                        <span className="inline-block px-2 py-0.5 rounded text-[10px] font-medium bg-amber-500/15 text-amber-300 border border-amber-500/30">
                          🌐 Download Richiesto
                        </span>
                      )}
                    </div>
                    <p className="text-[11px] text-zinc-400 line-clamp-3 leading-relaxed">{m.description}</p>
                  </div>

                  <div className="mt-3 pt-2 border-t border-zinc-800/60 flex items-center justify-between text-[10px] text-zinc-500 font-medium">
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
                          ? 'bg-amber-500/20 text-amber-300 border border-amber-500/40'
                          : 'bg-zinc-800 hover:bg-zinc-700 text-zinc-400 hover:text-zinc-200 border border-zinc-700/60'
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
              <label className="text-xs font-semibold text-zinc-300 flex items-center gap-1.5">
                <ImageIcon className="h-4 w-4 text-purple-400" />
                <span>Foto di Partenza (Image Editing / Variazione):</span>
              </label>
              <span className="text-[10px] text-zinc-500 font-medium">Opzionale (Qwen Multimodale)</span>
            </div>

            {!inputImage ? (
              <div
                onClick={() => fileInputRef.current?.click()}
                className="border-2 border-dashed border-zinc-800 hover:border-purple-500/50 hover:bg-purple-950/10 rounded-xl p-3 flex flex-col sm:flex-row items-center justify-center gap-3 cursor-pointer transition-all text-center sm:text-left group"
              >
                <input ref={fileInputRef} type="file" accept="image/*" className="hidden" onChange={onImageUpload} />
                <div className="h-8 w-8 rounded-full bg-zinc-800 group-hover:bg-purple-600/20 text-zinc-400 group-hover:text-purple-300 flex items-center justify-center transition-colors shrink-0">
                  <Upload className="h-4 w-4" />
                </div>
                <div>
                  <div className="text-xs font-medium text-zinc-200 group-hover:text-purple-200">
                    Carica una foto dal dispositivo per modificarla con un prompt
                  </div>
                  <div className="text-[10px] text-zinc-500">
                    Oppure clicca &quot;Modifica&quot; su qualsiasi immagine nella galleria locale sotto
                  </div>
                </div>
              </div>
            ) : (
              <div className="p-3 rounded-xl bg-purple-950/25 border border-purple-500/40 space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-3 min-w-0">
                    <img src={inputImage} alt="Reference" className="h-14 w-14 object-cover rounded-lg border border-purple-500/40 shadow-sm shrink-0" />
                    <div className="space-y-0.5 min-w-0">
                      <div className="flex items-center gap-1.5 flex-wrap">
                        <span className="px-1.5 py-0.5 rounded text-[9px] font-bold bg-purple-500/20 text-purple-300 border border-purple-500/40">
                          Foto Base Attiva
                        </span>
                        <span className="text-xs font-medium text-zinc-200 truncate">{inputImageName || 'Foto selezionata'}</span>
                      </div>
                      <p className="text-[11px] text-zinc-400 leading-snug">
                        Il modello Qwen3-VL 8B analizzerà questa immagine per applicare le modifiche richieste nel prompt.
                      </p>
                    </div>
                  </div>

                  <button
                    type="button"
                    onClick={onClearInputImage}
                    className="p-1.5 rounded-lg text-zinc-400 hover:text-red-400 hover:bg-zinc-800 transition-colors shrink-0"
                    title="Rimuovi foto di partenza"
                  >
                    <X className="h-4 w-4" />
                  </button>
                </div>

                <div className="pt-2 border-t border-purple-500/20 space-y-1">
                  <div className="flex justify-between text-xs">
                    <span className="text-zinc-300 font-medium">Intensità Modifica (Denoise):</span>
                    <span className="font-semibold text-purple-300">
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
                    className="w-full accent-purple-500 h-1.5 bg-zinc-800 rounded-lg cursor-pointer"
                  />
                  <p className="text-[10px] text-zinc-400">
                    {inputImageDenoise >= 0.9
                      ? '💡 Ideale per cambiare completamente ambiente (es. dal divano alla spiaggia) preservando il soggetto.'
                      : '💡 Ideale per piccole modifiche preservando la stanza e la composizione originaria.'}
                  </p>
                </div>
              </div>
            )}
          </div>

          <div className="space-y-2">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <label className="text-xs font-semibold text-zinc-300">Prompt Descrittivo:</label>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={onEnhancePrompt}
                  disabled={!imagePrompt.trim() || isEnhancingPrompt}
                  className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-gradient-to-r from-purple-900/60 to-indigo-900/60 border border-purple-500/40 text-purple-200 hover:text-white hover:border-purple-400 text-[11px] font-semibold transition-all shadow-sm active:scale-95 disabled:opacity-40 disabled:cursor-not-allowed"
                  title="Espandi e arricchisci questo prompt con Qwen 3.8 LLM locale"
                >
                  <Sparkles className={`h-3 w-3 text-purple-300 ${isEnhancingPrompt ? 'animate-spin' : ''}`} />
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
                  className="text-[10px] text-purple-400 hover:text-purple-300 underline"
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
                  className="text-[10px] text-purple-400 hover:text-purple-300 underline"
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
              className="w-full bg-zinc-950 border border-zinc-800 rounded-xl p-3 text-sm text-zinc-100 placeholder-zinc-500 focus:outline-none focus:border-purple-500 focus:ring-1 focus:ring-purple-500/40"
            />
          </div>

          <div className="space-y-2">
            <label className="text-xs font-semibold text-zinc-300">Formato & Proporzioni:</label>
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
                      ? 'bg-purple-950/40 border-purple-500 text-purple-200 ring-1 ring-purple-500/40'
                      : 'bg-zinc-950/70 border-zinc-800 text-zinc-400 hover:bg-zinc-900 hover:text-zinc-200'
                  }`}
                >
                  <div className="font-semibold text-xs text-zinc-200">{ar.label}</div>
                  <div className="text-[10px] text-zinc-500 mt-0.5">{ar.desc}</div>
                </button>
              ))}
            </div>
          </div>

          <div>
            <button
              type="button"
              onClick={() => setShowAdvancedMedia(!showAdvancedMedia)}
              className="flex items-center gap-1.5 text-xs text-zinc-400 hover:text-zinc-200 font-medium py-1"
            >
              <SlidersHorizontal className="h-3.5 w-3.5 text-purple-400" />
              <span>Parametri Avanzati (Passi, Guidance, Seed)</span>
              <ChevronDown className={`h-3.5 w-3.5 transition-transform ${showAdvancedMedia ? 'rotate-180' : ''}`} />
            </button>

            {showAdvancedMedia && (
              <div className="mt-2.5 p-3.5 rounded-xl bg-zinc-950/90 border border-zinc-800 grid grid-cols-1 sm:grid-cols-3 gap-4">
                <div className="space-y-1">
                  <div className="flex justify-between text-xs text-zinc-300">
                    <span>Passi (Steps):</span>
                    <span className="font-semibold text-purple-400">{mediaSteps}</span>
                  </div>
                  <input
                    type="range"
                    min="4"
                    max="60"
                    step="1"
                    value={mediaSteps}
                    onChange={e => setMediaSteps(parseInt(e.target.value))}
                    className="w-full accent-purple-500 h-1.5 bg-zinc-800 rounded-lg cursor-pointer"
                  />
                </div>

                <div className="space-y-1">
                  <div className="flex justify-between text-xs text-zinc-300">
                    <span>Guidance Scale:</span>
                    <span className="font-semibold text-purple-400">{mediaGuidance.toFixed(1)}</span>
                  </div>
                  <input
                    type="range"
                    min="0"
                    max="10"
                    step="0.5"
                    value={mediaGuidance}
                    onChange={e => setMediaGuidance(parseFloat(e.target.value))}
                    className="w-full accent-purple-500 h-1.5 bg-zinc-800 rounded-lg cursor-pointer"
                  />
                </div>

                <div className="space-y-1">
                  <div className="flex justify-between text-xs text-zinc-300">
                    <span>Seed (Casuale se vuoto):</span>
                  </div>
                  <input
                    type="text"
                    placeholder="es: 42 o lascia vuoto"
                    value={mediaSeed}
                    onChange={e => setMediaSeed(e.target.value)}
                    className="w-full bg-zinc-900 border border-zinc-800 rounded-lg px-2.5 py-1 text-xs text-zinc-200 placeholder-zinc-600 focus:outline-none focus:border-purple-500"
                  />
                </div>

                <div className="sm:col-span-3 pt-2 border-t border-zinc-800/70 grid grid-cols-1 sm:grid-cols-3 gap-3 items-end">
                  <div className="sm:col-span-2 space-y-1">
                    <label className="text-xs text-zinc-300 block">LoRA Opzionale ({loras.length} trovate in loras/):</label>
                    <select
                      value={selectedLora}
                      onChange={e => setSelectedLora(e.target.value)}
                      className="w-full bg-zinc-900 border border-zinc-800 rounded-lg px-2.5 py-1.5 text-xs text-zinc-200 focus:outline-none focus:border-purple-500"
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
                    <div className="flex justify-between text-xs text-zinc-300">
                      <span>Peso LoRA:</span>
                      <span className="font-semibold text-purple-400">{loraScale.toFixed(2)}</span>
                    </div>
                    <input
                      type="range"
                      min="0.1"
                      max="1.5"
                      step="0.05"
                      disabled={!selectedLora}
                      value={loraScale}
                      onChange={e => setLoraScale(parseFloat(e.target.value))}
                      className="w-full accent-purple-500 h-1.5 bg-zinc-800 rounded-lg cursor-pointer disabled:opacity-40"
                    />
                  </div>
                </div>
              </div>
            )}
          </div>

          <div className="p-3 rounded-xl bg-zinc-950/90 border border-zinc-800/80 text-xs text-zinc-400 flex items-start gap-2.5">
            <Cpu className="h-4 w-4 text-purple-400 shrink-0 mt-0.5" />
            <div className="text-[11px] leading-relaxed">
              <span className="font-semibold text-zinc-200">Scambio Intelligente di Memoria: </span>
              Dato che i modelli LLM occupano gran parte della VRAM della GPU, durante la generazione di immagini il motore esegue lo swap dinamico della VRAM per caricare il modello di diffusione (Qwen-Image / FLUX) e restituire la chat al termine, preservando l&apos;integrità del sistema.
            </div>
          </div>

          <div className="pt-2">
            <button
              onClick={onGenerateImage}
              disabled={!imagePrompt.trim() || ['swapping_vram', 'downloading', 'loading_model', 'generating'].includes(mediaJob.status)}
              className={`w-full py-3 px-4 rounded-xl font-medium text-sm flex items-center justify-center gap-2 shadow-lg transition-all ${
                !imagePrompt.trim() || ['swapping_vram', 'downloading', 'loading_model', 'generating'].includes(mediaJob.status)
                  ? 'bg-zinc-800 text-zinc-500 cursor-not-allowed border border-zinc-800'
                  : 'bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-500 hover:to-indigo-500 text-white active:scale-[0.99] border border-purple-400/30'
              }`}
            >
              <Wand2 className="h-4 w-4" />
              <span>
                {['swapping_vram', 'downloading', 'loading_model', 'generating'].includes(mediaJob.status)
                  ? 'Generazione / Download in corso sulla GPU...'
                  : inputImage
                    ? `Modifica Foto con ${imageModels.find(m => m.id === selectedImageModel)?.name || 'Qwen-Image 2.1'}`
                    : `Genera Immagine con ${imageModels.find(m => m.id === selectedImageModel)?.name || 'Modello'}`}
              </span>
            </button>
          </div>
        </div>
      </div>

      {/* CARD 3: BANNER STATO LIVE & PROGRESS BAR CON ANNULLA */}
      {['swapping_vram', 'downloading', 'loading_model', 'generating'].includes(mediaJob.status) && (
        <div className="rounded-2xl border border-purple-500/40 bg-purple-950/30 p-5 space-y-3.5 shadow-md">
          <div className="flex items-center justify-between text-xs">
            <div className="flex items-center gap-2">
              <RefreshCw className="h-4 w-4 text-purple-400 animate-spin" />
              <span className="font-semibold text-purple-200">{mediaJob.message || 'Elaborazione in corso...'}</span>
              {mediaJob.status === 'swapping_vram' && (
                <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-amber-500/20 text-amber-300 border border-amber-500/40">
                  🔄 Switch Modello
                </span>
              )}
              {mediaJob.status === 'downloading' && (
                <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-cyan-500/20 text-cyan-300 border border-cyan-500/40">
                  📥 Download Pesi
                </span>
              )}
              {mediaJob.status === 'loading_model' && (
                <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-purple-500/20 text-purple-300 border border-purple-500/40">
                  ⚙️ Allocazione VRAM
                </span>
              )}
              {mediaJob.status === 'generating' && (
                <span className="px-2 py-0.5 rounded text-[10px] font-bold bg-emerald-500/20 text-emerald-300 border border-emerald-500/40">
                  ✨ Campionamento
                </span>
              )}
            </div>
            <div className="flex items-center gap-3">
              <span className="font-bold text-purple-300 text-sm">{mediaJob.progress_pct}%</span>
              <button
                onClick={onCancelMedia}
                className="px-2.5 py-1 rounded-lg bg-red-950/60 hover:bg-red-900 border border-red-500/50 text-red-200 text-[11px] font-medium transition-colors"
              >
                Annulla
              </button>
            </div>
          </div>

          <div className="w-full bg-zinc-900 rounded-full h-2.5 overflow-hidden border border-purple-900/40">
            <div
              className="bg-gradient-to-r from-purple-500 to-indigo-500 h-2.5 rounded-full transition-all duration-300"
              style={{ width: `${mediaJob.progress_pct}%` }}
            />
          </div>

          {mediaJob.download_info && (
            <div className="flex items-center justify-between text-[11px] text-cyan-300 bg-cyan-950/30 border border-cyan-800/40 px-3 py-1.5 rounded-lg">
              <span>
                Avanzamento download: <strong>{mediaJob.download_info.downloaded_gb} GB</strong> di{' '}
                <strong>{mediaJob.download_info.total_gb} GB</strong>
              </span>
              <span>{mediaJob.download_info.pct}% scaricato</span>
            </div>
          )}

          {mediaJob.step_info && (
            <div className="flex items-center justify-between text-[11px] text-emerald-300 bg-emerald-950/30 border border-emerald-800/40 px-3 py-1.5 rounded-lg">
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
            <div className="rounded-xl border border-zinc-800 bg-zinc-950/90 p-3 space-y-2 text-[11px] font-mono shadow-inner">
              <div className="flex items-center justify-between text-zinc-400 border-b border-zinc-800/60 pb-1.5">
                <span className="flex items-center gap-1.5 font-semibold text-zinc-200">
                  <Terminal className="h-3.5 w-3.5 text-purple-400" />
                  Log Motore & Eventi Switch GPU
                </span>
                <span className="text-[10px] text-zinc-500">{mediaJob.logs.length} eventi</span>
              </div>
              <div className="max-h-32 overflow-y-auto space-y-1 pr-1 custom-scrollbar">
                {mediaJob.logs.map((logLine, idx) => (
                  <div key={idx} className="leading-tight text-zinc-400">
                    {logLine.includes('❌') ? (
                      <span className="text-red-400">{logLine}</span>
                    ) : logLine.includes('✅') || logLine.includes('🎉') ? (
                      <span className="text-emerald-400">{logLine}</span>
                    ) : logLine.includes('🔄') ? (
                      <span className="text-amber-300 font-semibold">{logLine}</span>
                    ) : logLine.includes('📥') ? (
                      <span className="text-cyan-300">{logLine}</span>
                    ) : (
                      <span>{logLine}</span>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}

          {mediaJob.status === 'downloading' && (
            <p className="text-[11px] text-zinc-400 leading-normal">
              💡 <span className="text-zinc-300 font-medium">Suggerimento:</span> Se il download dei pesi richiede troppo tempo sulla tua connessione, puoi cliccare <span className="text-red-300 font-medium">Annulla</span> e scegliere un modello già segnato con <span className="text-emerald-300 font-medium">⚡ Pronto in locale</span> oppure un modello leggero come <span className="text-purple-300 font-medium">SDXL Turbo / Realistic Vision</span>.
            </p>
          )}
        </div>
      )}

      {mediaJob.status === 'error' && (
        <div className="rounded-2xl border border-red-500/40 bg-red-950/30 p-4 text-xs text-red-200 space-y-3 shadow-lg select-text">
          <div className="flex items-center justify-between border-b border-red-500/20 pb-2">
            <div className="flex items-center gap-2 font-semibold text-red-300">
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
                className="flex items-center gap-1 px-2.5 py-1 rounded-lg bg-red-900/60 hover:bg-red-800 text-red-100 text-[11px] font-medium border border-red-500/40 transition-colors active:scale-95 cursor-pointer"
                title="Copia l'intero errore negli appunti per incollarlo in chat"
              >
                {copiedError ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
                <span>{copiedError ? 'Copiato!' : 'Copia Errore'}</span>
              </button>
              <button
                type="button"
                onClick={() => setMediaJob({ status: 'idle', progress_pct: 0, message: '' })}
                className="px-2.5 py-1 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-zinc-300 text-[11px] font-medium transition-colors cursor-pointer"
              >
                Chiudi
              </button>
            </div>
          </div>
          <div className="max-h-52 overflow-y-auto p-3 rounded-xl bg-black/60 border border-red-500/20 font-mono text-[11px] text-red-300 whitespace-pre-wrap break-all select-all leading-relaxed">
            {mediaJob.error || mediaJob.message || "Errore durante la generazione dell'immagine."}
          </div>
          <p className="text-[10px] text-zinc-400">
            💡 <em>Puoi cliccare su <strong>&quot;Copia Errore&quot;</strong> o selezionare direttamente il testo qui sopra per fare copia e incolla senza dover inviare screenshot.</em>
          </p>
        </div>
      )}

      {/* CARD 4: GALLERIA IMMAGINI GENERATE */}
      <div className="rounded-2xl border border-zinc-800 bg-zinc-900/70 p-5 space-y-4 shadow-md">
        <div className="flex items-center justify-between border-b border-zinc-800/80 pb-3">
          <div className="flex items-center gap-2">
            <Layers className="h-5 w-5 text-purple-400" />
            <h3 className="text-base font-semibold text-zinc-100">Galleria Locale</h3>
            <span className="text-xs text-zinc-400 bg-zinc-800 px-2 py-0.5 rounded-full">{gallery.length} creazioni</span>
          </div>
          <button
            onClick={onFetchGallery}
            disabled={loadingGallery}
            className="p-1.5 rounded-lg text-zinc-400 hover:text-zinc-200 hover:bg-zinc-800 transition-colors"
            title="Aggiorna galleria"
          >
            <RefreshCw className={`h-4 w-4 ${loadingGallery ? 'animate-spin' : ''}`} />
          </button>
        </div>

        {gallery.length === 0 ? (
          <div className="py-12 text-center space-y-2">
            <div className="flex justify-center">
              <ImageIcon className="h-10 w-10 text-zinc-600" />
            </div>
            <p className="text-xs text-zinc-400">Nessuna immagine generata ancora.</p>
            <p className="text-[11px] text-zinc-500">
              Scrivi un prompt sopra e sperimenta con Qwen-Image 2.1 o FLUX per iniziare la tua collezione.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-4">
            {gallery.map(item => (
              <div
                key={item.id}
                onClick={() => setSelectedGalleryItem(item)}
                className="group relative rounded-xl overflow-hidden border border-zinc-800 bg-zinc-950 hover:border-purple-500/50 cursor-pointer transition-all duration-200 shadow-md flex flex-col"
              >
                <div className="aspect-square w-full bg-zinc-900 overflow-hidden relative">
                  <img
                    src={getApi(item.url)}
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
                      className="text-[10px] text-zinc-100 bg-purple-600/90 hover:bg-purple-500 px-2.5 py-1 rounded-lg backdrop-blur-xs flex items-center gap-1 transition-colors shadow-md"
                      title="Usa come foto di partenza per modificarla"
                    >
                      <Wand2 className="h-3 w-3" /> Modifica
                    </button>
                    <a
                      href={getApi(item.url)}
                      download={item.filename}
                      onClick={e => e.stopPropagation()}
                      className="p-1.5 rounded-lg bg-zinc-800/90 text-zinc-100 hover:bg-purple-600 transition-colors"
                      title="Scarica HD"
                    >
                      <Download className="h-3.5 w-3.5" />
                    </a>
                  </div>
                </div>

                <div className="p-3 space-y-1.5 flex-1 flex flex-col justify-between">
                  <div className="space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="px-1.5 py-0.5 rounded text-[9px] font-semibold bg-purple-500/15 text-purple-300 border border-purple-500/30">
                        {item.model_name || 'Diffuser'}
                      </span>
                      <span className="text-[10px] text-zinc-500">
                        {item.width}x{item.height}
                      </span>
                    </div>
                    <p className="text-xs text-zinc-300 line-clamp-2 leading-relaxed" title={item.prompt}>
                      {item.prompt}
                    </p>
                  </div>

                  <div className="flex items-center justify-between pt-2 border-t border-zinc-800/60 text-[10px] text-zinc-500">
                    <span>{new Date(item.created_at).toLocaleDateString()}</span>
                    <button
                      onClick={e => onDeleteGalleryItem(item.id, e)}
                      className="text-zinc-500 hover:text-red-400 p-1 rounded hover:bg-zinc-800 transition-colors"
                      title="Elimina immagine"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              </div>
            ))}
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
            className="relative max-w-4xl w-full bg-zinc-950 border border-zinc-800 rounded-2xl overflow-hidden shadow-2xl flex flex-col max-h-[90dvh]"
            onClick={e => e.stopPropagation()}
          >
            <div className="p-4 border-b border-zinc-800 flex items-center justify-between">
              <div className="flex items-center gap-2">
                <span className="px-2 py-0.5 rounded text-xs font-semibold bg-purple-500/15 text-purple-300 border border-purple-500/30">
                  {selectedGalleryItem.model_name}
                </span>
                <span className="text-xs text-zinc-400">
                  {selectedGalleryItem.width} × {selectedGalleryItem.height} px
                </span>
              </div>
              <button
                onClick={() => setSelectedGalleryItem(null)}
                className="p-1 rounded-lg text-zinc-400 hover:text-zinc-100 hover:bg-zinc-800"
              >
                <X className="h-5 w-5" />
              </button>
            </div>

            <div className="flex-1 overflow-auto flex items-center justify-center p-4 bg-black/50">
              <img
                src={getApi(selectedGalleryItem.url)}
                alt={selectedGalleryItem.prompt}
                className="max-h-[60dvh] max-w-full rounded-lg object-contain shadow-2xl"
              />
            </div>

            <div className="p-4 border-t border-zinc-800 bg-zinc-900/80 space-y-3">
              <div className="space-y-1">
                <span className="text-[11px] font-semibold uppercase text-zinc-500">Prompt:</span>
                <p className="text-xs text-zinc-200 leading-relaxed max-h-20 overflow-y-auto">{selectedGalleryItem.prompt}</p>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-zinc-800/60 text-xs">
                <div className="flex items-center gap-3 text-[11px] text-zinc-400">
                  <span>Passi: <strong className="text-zinc-200">{selectedGalleryItem.steps}</strong></span>
                  <span>CFG: <strong className="text-zinc-200">{selectedGalleryItem.guidance}</strong></span>
                  {selectedGalleryItem.seed && (
                    <span>Seed: <strong className="text-zinc-200">{selectedGalleryItem.seed}</strong></span>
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
                    className="px-3 py-1.5 rounded-lg bg-zinc-800 hover:bg-zinc-700 text-xs text-zinc-200 flex items-center gap-1.5 transition-colors"
                  >
                    {copiedId === 'modal-prompt' ? <Check className="h-3.5 w-3.5 text-emerald-400" /> : <Copy className="h-3.5 w-3.5" />}
                    Copia Prompt
                  </button>
                  <a
                    href={getApi(selectedGalleryItem.url)}
                    download={selectedGalleryItem.filename}
                    className="px-3 py-1.5 rounded-lg bg-purple-600 hover:bg-purple-500 text-xs text-white font-medium flex items-center gap-1.5 transition-colors shadow-md"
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
    </div>
  );
}
