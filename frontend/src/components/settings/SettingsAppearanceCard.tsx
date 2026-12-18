import { useEffect, useRef, useState } from 'react';
import { Image as ImageIcon, Moon, Palette, RotateCcw, Sun, Trash2, Upload } from 'lucide-react';
import { useI18n } from '../../lib/i18n';
import { imageFileToResizedDataUrl } from '../../lib/imageResize';
import {
  getHomeAppearance,
  getTheme,
  getThemeAccent,
  resetHomeAppearance,
  setHomeAppearance,
  setTheme,
  setThemeAccent,
  THEME_ACCENTS,
  type HomeAppearanceConfig,
  type HomeHeroMode,
  type ThemeAccentId,
} from '../../lib/theme';

const HERO_OPTIONS: Array<{ id: HomeHeroMode; label: string; desc: string }> = [
  { id: 'alpine', label: 'Creste alpine', desc: 'Illustrazione procedurale stile OmniLocal' },
  { id: 'sunset_lake', label: 'Tramonto sul lago', desc: 'Orizzonte caldo riflesso sull’acqua' },
  { id: 'starry_night', label: 'Notte stellata', desc: 'Cielo notturno con aurora morbida' },
  { id: 'custom_image', label: 'Foto personale', desc: 'Immagine scelta dal tuo dispositivo' },
  { id: 'none', label: 'Solo testo', desc: 'Home essenziale senza illustrazione' },
];

/**
 * Sezione "Aspetto" (OL-16 + personalizzazione Home & multi-tema):
 * - Tema chiaro / scuro
 * - 5 palette colori (Foresta, Oceano, Ambra, Grafite, Lavanda)
 * - Illustrazione o foto personalizzata della pagina principale + saluto
 * - Lingua interfaccia IT / EN
 */
export function SettingsAppearanceCard() {
  const { lang, setLang } = useI18n();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [dark, setDark] = useState(() => getTheme() === 'dark');
  const [accent, setAccent] = useState<ThemeAccentId>(() => getThemeAccent());
  const [home, setHome] = useState<HomeAppearanceConfig>(() => getHomeAppearance());
  const [uploadErr, setUploadErr] = useState<string | null>(null);

  useEffect(() => {
    const sync = () => {
      setDark(getTheme() === 'dark');
      setAccent(getThemeAccent());
      setHome(getHomeAppearance());
    };
    window.addEventListener('omnilocal-theme-change', sync);
    window.addEventListener('omnilocal-appearance-change', sync);
    return () => {
      window.removeEventListener('omnilocal-theme-change', sync);
      window.removeEventListener('omnilocal-appearance-change', sync);
    };
  }, []);

  const handlePhotoUpload = async (file: File) => {
    setUploadErr(null);
    try {
      const resized = await imageFileToResizedDataUrl(file, 1280, 0.84);
      setHome(setHomeAppearance({ heroMode: 'custom_image', customImageDataUrl: resized.dataUrl }));
    } catch {
      setUploadErr('Impossibile elaborare l’immagine selezionata.');
    }
  };

  return (
    <div id="sec-aspetto" className="rounded-3xl border border-[#ECE9E2] bg-white p-5 space-y-5 shadow-[0_1px_2px_rgba(16,16,16,0.04)] scroll-mt-6">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#ECE9E2] pb-3">
        <div className="flex items-center gap-2">
          <Palette className="h-4 w-4 text-[var(--ol-accent)]" />
          <h3 className="text-sm font-semibold text-zinc-900">Aspetto, temi e pagina principale</h3>
        </div>
        <span className="text-[10px] font-mono text-zinc-500">Salvato in locale su questo dispositivo</span>
      </div>

      {/* Riga 1: Tema Chiaro/Scuro + Lingua */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        <div className="rounded-2xl bg-[#FBFAF7] border border-[#ECE9E2] p-3.5 space-y-2">
          <div className="text-xs font-semibold text-zinc-900">Modalità tema</div>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => {
                setTheme('light');
                setDark(false);
              }}
              className={`flex-1 min-h-[44px] inline-flex items-center justify-center gap-1.5 rounded-xl border text-xs font-medium cursor-pointer transition-colors ${
                !dark ? 'ol-btn-primary border-transparent' : 'bg-white text-zinc-700 border-[#ECE9E2]'
              }`}
            >
              <Sun className="h-3.5 w-3.5" /> Chiaro
            </button>
            <button
              type="button"
              onClick={() => {
                setTheme('dark');
                setDark(true);
              }}
              className={`flex-1 min-h-[44px] inline-flex items-center justify-center gap-1.5 rounded-xl border text-xs font-medium cursor-pointer transition-colors ${
                dark ? 'ol-btn-primary border-transparent' : 'bg-white text-zinc-700 border-[#ECE9E2]'
              }`}
            >
              <Moon className="h-3.5 w-3.5" /> Scuro
            </button>
          </div>
        </div>

        <div className="rounded-2xl bg-[#FBFAF7] border border-[#ECE9E2] p-3.5 space-y-2">
          <div className="text-xs font-semibold text-zinc-900">Lingua interfaccia</div>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => setLang('it')}
              className={`flex-1 min-h-[44px] inline-flex items-center justify-center rounded-xl border text-xs font-medium cursor-pointer transition-colors ${
                lang === 'it' ? 'ol-btn-primary border-transparent' : 'bg-white text-zinc-700 border-[#ECE9E2]'
              }`}
            >
              Italiano (IT)
            </button>
            <button
              type="button"
              onClick={() => setLang('en')}
              className={`flex-1 min-h-[44px] inline-flex items-center justify-center rounded-xl border text-xs font-medium cursor-pointer transition-colors ${
                lang === 'en' ? 'ol-btn-primary border-transparent' : 'bg-white text-zinc-700 border-[#ECE9E2]'
              }`}
            >
              English (EN)
            </button>
          </div>
        </div>
      </div>

      {/* Riga 2: Palette colori */}
      <div className="rounded-2xl bg-[#FBFAF7] border border-[#ECE9E2] p-3.5 space-y-2.5">
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs font-semibold text-zinc-900">Palette colori</span>
          <span className="text-[11px] text-zinc-500">Si adatta sia al tema chiaro sia allo scuro</span>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
          {THEME_ACCENTS.map(item => {
            const active = accent === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => {
                  setThemeAccent(item.id);
                  setAccent(item.id);
                }}
                className={`min-h-[44px] px-3 py-2 rounded-xl border text-xs font-medium flex items-center gap-2 cursor-pointer transition-all ${
                  active
                    ? 'ol-nav-active border-[var(--ol-accent)] shadow-2xs'
                    : 'bg-white border-[#ECE9E2] text-zinc-800 hover:bg-[#F3F1EA]'
                }`}
              >
                <span
                  className="h-4 w-4 rounded-full shrink-0 border border-black/15"
                  style={{ background: `linear-gradient(135deg, ${item.swatch} 55%, ${item.mintSwatch} 55%)` }}
                  aria-hidden="true"
                />
                <span className="truncate">{item.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* Riga 3: Sfondo e foto della pagina principale */}
      <div className="rounded-2xl bg-[#FBFAF7] border border-[#ECE9E2] p-3.5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <ImageIcon className="h-4 w-4 text-[var(--ol-accent)]" />
            <span className="text-xs font-semibold text-zinc-900">Sfondo pagina principale (Home)</span>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => fileInputRef.current?.click()}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-white hover:bg-[#F3F1EA] border border-[#ECE9E2] text-xs font-medium text-zinc-800 cursor-pointer"
            >
              <Upload className="h-3.5 w-3.5" />
              <span>Carica foto personale</span>
            </button>
            {home.customImageDataUrl && (
              <button
                type="button"
                onClick={() => setHome(setHomeAppearance({ customImageDataUrl: '', heroMode: 'alpine' }))}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-xl bg-white hover:bg-red-50 border border-[#ECE9E2] text-xs font-medium text-red-700 cursor-pointer"
                title="Rimuovi foto personalizzata"
              >
                <Trash2 className="h-3.5 w-3.5" />
                <span>Rimuovi</span>
              </button>
            )}
            <input
              ref={fileInputRef}
              type="file"
              accept="image/*"
              className="hidden"
              onChange={e => {
                const f = e.target.files?.[0];
                e.target.value = '';
                if (f) void handlePhotoUpload(f);
              }}
            />
          </div>
        </div>

        {uploadErr && <p className="text-xs text-red-600">{uploadErr}</p>}

        <div className="grid grid-cols-1 sm:grid-cols-3 lg:grid-cols-5 gap-2">
          {HERO_OPTIONS.map(opt => {
            const disabled = opt.id === 'custom_image' && !home.customImageDataUrl;
            const active = home.heroMode === opt.id;
            return (
              <button
                key={opt.id}
                type="button"
                disabled={disabled}
                onClick={() => setHome(setHomeAppearance({ heroMode: opt.id }))}
                className={`p-2.5 rounded-xl border text-left transition-all cursor-pointer disabled:opacity-45 disabled:cursor-not-allowed ${
                  active
                    ? 'ol-nav-active border-[var(--ol-accent)]'
                    : 'bg-white border-[#ECE9E2] text-zinc-800 hover:bg-[#F3F1EA]'
                }`}
              >
                <div className="text-xs font-semibold truncate">{opt.label}</div>
                <div className="text-[10.5px] opacity-80 leading-snug mt-0.5">{opt.desc}</div>
              </button>
            );
          })}
        </div>

        {home.customImageDataUrl && (
          <div className="rounded-xl overflow-hidden border border-[#ECE9E2] bg-white p-2 flex items-center gap-3">
            <img
              src={home.customImageDataUrl}
              alt="Anteprima foto home"
              className="h-14 w-28 object-cover rounded-lg shrink-0"
            />
            <div className="text-xs text-zinc-600">
              Foto caricata solo in locale (ridimensionata automaticamente nel browser, nessun invio a server esterni).
            </div>
          </div>
        )}

        {/* Titolo, sottotitolo e suggerimenti */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 pt-2 border-t border-[#ECE9E2]">
          <label className="space-y-1 text-xs">
            <span className="font-medium text-zinc-700">Titolo di benvenuto (opzionale)</span>
            <input
              type="text"
              value={home.greetingTitle}
              onChange={e => setHome(setHomeAppearance({ greetingTitle: e.target.value }))}
              placeholder="Es. Buongiorno, Matteo."
              className="w-full rounded-xl bg-white border border-[#ECE9E2] px-3 py-2 text-xs text-zinc-900 outline-none focus:border-[var(--ol-accent)]"
            />
          </label>
          <label className="space-y-1 text-xs">
            <span className="font-medium text-zinc-700">Sottotitolo (opzionale)</span>
            <input
              type="text"
              value={home.greetingSubtitle}
              onChange={e => setHome(setHomeAppearance({ greetingSubtitle: e.target.value }))}
              placeholder="Es. Da dove iniziamo oggi?"
              className="w-full rounded-xl bg-white border border-[#ECE9E2] px-3 py-2 text-xs text-zinc-900 outline-none focus:border-[var(--ol-accent)]"
            />
          </label>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
          <label className="inline-flex items-center gap-2 text-xs text-zinc-700 cursor-pointer">
            <input
              type="checkbox"
              checked={home.showSuggestions}
              onChange={e => setHome(setHomeAppearance({ showSuggestions: e.target.checked }))}
              className="h-4 w-4 accent-[var(--ol-primary)] rounded cursor-pointer"
            />
            <span>Mostra suggerimenti rapidi nella chat vuota</span>
          </label>
          <button
            type="button"
            onClick={() => {
              setThemeAccent('forest');
              setAccent('forest');
              setHome(resetHomeAppearance());
            }}
            className="inline-flex items-center gap-1.5 text-xs font-medium text-zinc-500 hover:text-zinc-900 cursor-pointer"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            <span>Ripristina aspetto predefinito</span>
          </button>
        </div>
      </div>
    </div>
  );
}
