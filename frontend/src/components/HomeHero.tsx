import { useEffect, useRef, useState } from 'react';
import { Image as ImageIcon, Moon, Palette, RotateCcw, SlidersHorizontal, Sun, Upload, X } from 'lucide-react';
import { useI18n } from '../lib/i18n';
import { imageFileToResizedDataUrl } from '../lib/imageResize';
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
  type Theme,
  type ThemeAccentId,
} from '../lib/theme';

interface HomeHeroProps {
  onOpenAppearanceSettings?: () => void;
  onConfigChange?: (cfg: HomeAppearanceConfig) => void;
}

const HERO_PRESETS: Array<{ id: HomeHeroMode; labelIt: string; labelEn: string }> = [
  { id: 'alpine', labelIt: 'Creste alpine', labelEn: 'Alpine ridges' },
  { id: 'sunset_lake', labelIt: 'Tramonto lago', labelEn: 'Lake sunset' },
  { id: 'starry_night', labelIt: 'Notte stellata', labelEn: 'Starry night' },
  { id: 'custom_image', labelIt: 'Foto personale', labelEn: 'Custom photo' },
  { id: 'none', labelIt: 'Solo testo', labelEn: 'Minimal' },
];

function drawProceduralHero(
  cv: HTMLCanvasElement,
  mode: HomeHeroMode,
  night: boolean,
  accent: ThemeAccentId,
) {
  const cssW = Math.max(320, cv.clientWidth || 800);
  const cssH = Math.max(120, cv.clientHeight || 190);
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  cv.width = Math.round(cssW * dpr);
  cv.height = Math.round(cssH * dpr);
  const W = cv.width;
  const H = cv.height;
  const c = cv.getContext('2d');
  if (!c) return;

  let n = mode === 'sunset_lake' ? 7 : mode === 'starry_night' ? 19 : 1;
  const rnd = () => ((n = (n * 16807) % 2147483647) / 2147483647);

  if (mode === 'starry_night') {
    const grad = c.createLinearGradient(0, 0, 0, H);
    grad.addColorStop(0, night ? '#0c1522' : '#1b2c3d');
    grad.addColorStop(0.65, night ? '#17363a' : '#2f5a57');
    grad.addColorStop(1, night ? '#111d1c' : '#5f8b7d');
    c.fillStyle = grad;
    c.fillRect(0, 0, W, H);

    const aur = c.createRadialGradient(W * 0.52, H * 0.32, H * 0.1, W * 0.52, H * 0.4, W * 0.42);
    aur.addColorStop(0, accent === 'lavender' ? 'rgba(196,181,253,0.38)' : 'rgba(135,223,196,0.34)');
    aur.addColorStop(1, 'rgba(0,0,0,0)');
    c.fillStyle = aur;
    c.fillRect(0, 0, W, H);

    for (let i = 0; i < 140; i++) {
      const sx = rnd() * W;
      const sy = rnd() * H * 0.55;
      const r = (rnd() * 1.5 + 0.5) * dpr;
      c.fillStyle = `rgba(255,255,245,${(0.35 + rnd() * 0.6).toFixed(2)})`;
      c.beginPath();
      c.arc(sx, sy, r, 0, Math.PI * 2);
      c.fill();
    }

    const layers = ['#223845', '#172b33', '#0e1d22'];
    layers.forEach((col, l) => {
      c.fillStyle = col;
      let y = 0;
      for (let x = 0; x < W; x++) {
        y = y * 0.94 + rnd() * 4 - 2;
        const h = H * (0.52 + l * 0.12) + H * 0.09 * Math.sin((x / W) * 10 + l * 2.1) + H * 0.03 * Math.sin((x / W) * 30 + l) + y;
        c.fillRect(x, h, 1.5, H - h);
      }
    });
    return;
  }

  if (mode === 'sunset_lake') {
    const horizon = Math.round(H * 0.7);
    const grad = c.createLinearGradient(0, 0, 0, horizon);
    grad.addColorStop(0, night ? '#121b24' : '#fbfbf8');
    grad.addColorStop(0.55, night ? '#2e3c4e' : '#f4d9be');
    grad.addColorStop(1, night ? '#4c4749' : '#e8b387');
    c.fillStyle = grad;
    c.fillRect(0, 0, W, horizon);

    const sunR = Math.min(W, H) * 0.16;
    c.fillStyle = night ? '#d99866' : '#eead71';
    c.beginPath();
    c.arc(W * 0.5, horizon * 0.78, sunR, 0, Math.PI * 2);
    c.fill();

    const mtns = night ? ['#2d414b', '#1d2f36'] : ['#8ca4a8', '#527074'];
    mtns.forEach((col, l) => {
      c.fillStyle = col;
      let y = 0;
      for (let x = 0; x < W; x++) {
        y = y * 0.95 + rnd() * 3.5 - 1.75;
        const h = horizon * (0.64 + l * 0.13) + horizon * 0.12 * Math.sin((x / W) * 9 + l * 1.9) + y;
        c.fillRect(x, h, 1.5, horizon - h);
      }
    });

    const water = c.createLinearGradient(0, horizon - 4, 0, H);
    water.addColorStop(0, night ? '#263940' : '#c9d7d4');
    water.addColorStop(1, night ? '#111d1c' : '#85a6a1');
    c.fillStyle = water;
    c.fillRect(0, horizon - 4, W, H - horizon + 4);

    c.fillStyle = night ? 'rgba(217,152,102,0.28)' : 'rgba(255,222,179,0.5)';
    for (let r = 0; r < 14; r++) {
      const ry = horizon + (r + 0.5) * ((H - horizon) / 14);
      const rw = Math.max(24, sunR * 2.1 - r * (sunR * 0.11) + rnd() * 18);
      c.fillRect(W * 0.5 - rw / 2, ry, rw, 2 * dpr);
    }
    return;
  }

  // Default 'alpine' — proporzionato a qualunque larghezza (desktop e mobile senza ovalizzazione del sole)
  const gradient = c.createLinearGradient(0, 0, 0, H * 0.92);
  gradient.addColorStop(0, night ? '#111d1c' : '#fbfbf8');
  gradient.addColorStop(1, night ? '#38534a' : '#f3e4ca');
  c.fillStyle = gradient;
  c.fillRect(0, 0, W, H);

  const sunR = Math.min(W, H) * 0.165;
  c.fillStyle = '#e6a56d';
  c.beginPath();
  c.arc(W * 0.58, H * 0.31, sunR, 0, Math.PI * 2);
  c.fill();

  const ridgePalettes: Record<ThemeAccentId, string[]> = {
    forest: ['#b1c8b9', '#87ac9c', '#558b7e', '#31665d', '#17463f'],
    ocean: ['#b5c9dc', '#89a8c8', '#557ea8', '#2e5782', '#173759'],
    amber: ['#d6c2ac', '#bc9c7c', '#987250', '#6d4b30', '#472e1b'],
    graphite: ['#c9cbc8', '#9fa3a0', '#737875', '#4b504e', '#282c2b'],
    lavender: ['#cbc1dd', '#a696c4', '#7a68a1', '#51417a', '#312452'],
  };
  const colors = ridgePalettes[accent] || ridgePalettes.forest;

  colors.forEach((color, l) => {
    c.fillStyle = color;
    let y = 0;
    for (let x = 0; x < W; x++) {
      y = y * 0.94 + (rnd() * 6 - 3) * (H / 440);
      const nx = (x / W) * 1600;
      let h = (144 + l * 54 + 54 * Math.sin(nx / 141 + l * 2 + 1) + 18 * Math.sin(nx / 48 + l)) * (H / 440) + y;
      if (l > 1) h += 60 * Math.cos((nx - 800) / 330) * (H / 440);
      c.fillRect(x, h, 1.5, H - h);
      if (l >= 2 && rnd() < 0.18) {
        const a = (rnd() ** 2 * 18 * (l - 1) + 5) * (H / 440);
        c.beginPath();
        c.moveTo(x, h - a);
        c.lineTo(x - a * 0.22, h + 5);
        c.lineTo(x + a * 0.22, h + 5);
        c.fill();
      }
    }
  });

  // Uccelli in volo + grana carta sottile
  c.strokeStyle = night ? '#ebecdd' : '#244f47';
  c.lineWidth = Math.max(1.5, 1.8 * dpr);
  for (const [bxRatio, byRatio] of [
    [0.405, 0.195],
    [0.427, 0.15],
    [0.443, 0.22],
  ]) {
    const bx = W * bxRatio;
    const by = H * byRatio;
    const s = Math.max(0.7, H / 380);
    c.beginPath();
    c.moveTo(bx, by);
    c.quadraticCurveTo(bx + 9 * s, by, bx + 12 * s, by + 7 * s);
    c.quadraticCurveTo(bx + 16 * s, by, bx + 26 * s, by - 3 * s);
    c.stroke();
  }
  const grains = Math.min(20000, Math.round((W * H) / 28));
  for (let j = 0; j < grains; j++) {
    c.fillStyle = rnd() < 0.5 ? '#ffffff1f' : '#16372f12';
    c.fillRect(rnd() * W, rnd() * H, 1.5, 1.5);
  }
}

export function HomeHero({ onOpenAppearanceSettings, onConfigChange }: HomeHeroProps) {
  const { lang } = useI18n();
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [theme, setThemeState] = useState<Theme>(() => getTheme());
  const [accent, setAccentState] = useState<ThemeAccentId>(() => getThemeAccent());
  const [home, setHomeState] = useState<HomeAppearanceConfig>(() => getHomeAppearance());
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);

  useEffect(() => {
    const sync = () => {
      setThemeState(getTheme());
      setAccentState(getThemeAccent());
      const next = getHomeAppearance();
      setHomeState(next);
      onConfigChange?.(next);
    };
    window.addEventListener('omnilocal-appearance-change', sync);
    window.addEventListener('omnilocal-theme-change', sync);
    return () => {
      window.removeEventListener('omnilocal-appearance-change', sync);
      window.removeEventListener('omnilocal-theme-change', sync);
    };
  }, [onConfigChange]);

  useEffect(() => {
    if (home.heroMode === 'none' || home.heroMode === 'custom_image') return;
    const render = () => {
      if (canvasRef.current) {
        drawProceduralHero(canvasRef.current, home.heroMode, theme === 'dark', accent);
      }
    };
    render();
    window.addEventListener('resize', render);
    return () => window.removeEventListener('resize', render);
  }, [home.heroMode, theme, accent]);

  const handleUploadPhoto = async (file: File) => {
    setUploadError(null);
    try {
      const resized = await imageFileToResizedDataUrl(file, 1280, 0.84);
      const updated = setHomeAppearance({
        heroMode: 'custom_image',
        customImageDataUrl: resized.dataUrl,
      });
      setHomeState(updated);
    } catch {
      setUploadError(lang === 'en' ? 'Could not read image.' : 'Impossibile leggere questa immagine.');
    }
  };

  const defaultGreeting = lang === 'en' ? 'Good morning.' : 'Buongiorno.';
  const defaultSub = lang === 'en' ? 'Where shall we start today?' : 'Da dove iniziamo oggi?';

  return (
    <div className="w-full space-y-2 relative">
      {/* Barra discreta per personalizzare tema, colori e foto direttamente dalla Home */}
      <div className="flex justify-end">
        <button
          type="button"
          onClick={() => setDrawerOpen(v => !v)}
          className="inline-flex items-center gap-1.5 rounded-full border border-[#ECE9E2] bg-white hover:bg-[#F3F1EA] px-3 py-1.5 text-[11px] font-medium text-zinc-700 hover:text-zinc-900 transition-colors cursor-pointer"
          aria-expanded={drawerOpen}
          title={lang === 'en' ? 'Customize home theme & photo' : 'Personalizza sfondo, colori e tema'}
        >
          <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
          <span>{lang === 'en' ? 'Customize' : 'Personalizza'}</span>
        </button>
      </div>

      {/* Pannello rapido personalizzazione Home */}
      {drawerOpen && (
        <div className="rounded-2xl border border-[#ECE9E2] bg-white p-4 shadow-lg space-y-3.5 text-left">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2 text-xs font-semibold text-zinc-900">
              <Palette className="h-4 w-4 text-[var(--ol-accent)]" aria-hidden="true" />
              <span>{lang === 'en' ? 'Home & Theme' : 'Personalizza Home e Tema'}</span>
            </div>
            <button
              type="button"
              onClick={() => setDrawerOpen(false)}
              className="p-1 rounded-full text-zinc-500 hover:bg-[#F3F1EA] cursor-pointer"
              aria-label="Chiudi personalizzazione"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {/* Tema Chiaro / Scuro */}
            <div className="space-y-1.5">
              <span className="text-[11px] font-medium text-zinc-500">
                {lang === 'en' ? 'Appearance' : 'Tema'}
              </span>
              <div className="flex gap-1.5">
                <button
                  type="button"
                  onClick={() => setTheme('light')}
                  className={`flex-1 min-h-[38px] inline-flex items-center justify-center gap-1.5 rounded-xl border text-xs font-medium cursor-pointer transition-colors ${
                    theme === 'light' ? 'ol-btn-primary border-transparent' : 'bg-[#FBFAF7] text-zinc-700 border-[#ECE9E2]'
                  }`}
                >
                  <Sun className="h-3.5 w-3.5" /> {lang === 'en' ? 'Light' : 'Chiaro'}
                </button>
                <button
                  type="button"
                  onClick={() => setTheme('dark')}
                  className={`flex-1 min-h-[38px] inline-flex items-center justify-center gap-1.5 rounded-xl border text-xs font-medium cursor-pointer transition-colors ${
                    theme === 'dark' ? 'ol-btn-primary border-transparent' : 'bg-[#FBFAF7] text-zinc-700 border-[#ECE9E2]'
                  }`}
                >
                  <Moon className="h-3.5 w-3.5" /> {lang === 'en' ? 'Dark' : 'Scuro'}
                </button>
              </div>
            </div>

            {/* Palette colori */}
            <div className="space-y-1.5">
              <span className="text-[11px] font-medium text-zinc-500">
                {lang === 'en' ? 'Color palette' : 'Palette colori'}
              </span>
              <div className="flex items-center gap-1.5 flex-wrap">
                {THEME_ACCENTS.map(item => (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setThemeAccent(item.id)}
                    className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-full border text-[11px] font-medium cursor-pointer transition-all ${
                      accent === item.id
                        ? 'ol-nav-active border-[var(--ol-accent)]'
                        : 'bg-[#FBFAF7] border-[#ECE9E2] text-zinc-700 hover:bg-[#F3F1EA]'
                    }`}
                  >
                    <span
                      className="h-3 w-3 rounded-full shrink-0 border border-black/15"
                      style={{ backgroundColor: item.swatch }}
                      aria-hidden="true"
                    />
                    <span>{item.label}</span>
                  </button>
                ))}
              </div>
            </div>
          </div>

          {/* Sfondo / Foto alpina */}
          <div className="space-y-1.5">
            <span className="text-[11px] font-medium text-zinc-500">
              {lang === 'en' ? 'Hero illustration / photo' : 'Illustrazione o foto principale'}
            </span>
            <div className="flex flex-wrap gap-1.5">
              {HERO_PRESETS.filter(p => p.id !== 'custom_image' || Boolean(home.customImageDataUrl)).map(preset => (
                <button
                  key={preset.id}
                  type="button"
                  onClick={() => setHomeAppearance({ heroMode: preset.id })}
                  className={`px-2.5 py-1.5 rounded-full border text-[11px] font-medium cursor-pointer transition-colors ${
                    home.heroMode === preset.id
                      ? 'ol-nav-active border-[var(--ol-accent)]'
                      : 'bg-[#FBFAF7] border-[#ECE9E2] text-zinc-700 hover:bg-[#F3F1EA]'
                  }`}
                >
                  {lang === 'en' ? preset.labelEn : preset.labelIt}
                </button>
              ))}
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-full border border-[#ECE9E2] bg-[#FBFAF7] hover:bg-[#F3F1EA] text-[11px] font-medium text-zinc-800 cursor-pointer"
              >
                <Upload className="h-3 w-3" />
                <span>{lang === 'en' ? 'Choose photo' : 'Carica foto...'}</span>
              </button>
              <input
                ref={fileInputRef}
                type="file"
                accept="image/*"
                className="hidden"
                onChange={e => {
                  const file = e.target.files?.[0];
                  e.target.value = '';
                  if (file) void handleUploadPhoto(file);
                }}
              />
            </div>
            {uploadError && <p className="text-[11px] text-red-600">{uploadError}</p>}
          </div>

          <div className="flex items-center justify-between gap-2 pt-1 border-t border-[#ECE9E2]">
            <button
              type="button"
              onClick={() => {
                setThemeAccent('forest');
                resetHomeAppearance();
              }}
              className="inline-flex items-center gap-1 text-[11px] text-zinc-500 hover:text-zinc-900 cursor-pointer"
            >
              <RotateCcw className="h-3 w-3" /> {lang === 'en' ? 'Reset default' : 'Ripristina predefiniti'}
            </button>
            {onOpenAppearanceSettings && (
              <button
                type="button"
                onClick={() => {
                  setDrawerOpen(false);
                  onOpenAppearanceSettings();
                }}
                className="inline-flex items-center gap-1 text-[11px] font-semibold text-[var(--ol-accent)] hover:underline cursor-pointer"
              >
                <ImageIcon className="h-3 w-3" />
                <span>{lang === 'en' ? 'All appearance settings' : 'Tutte le opzioni Aspetto'}</span>
              </button>
            )}
          </div>
        </div>
      )}

      {/* Visuale Hero: Canvas alpino/preset oppure Foto personalizzata */}
      {home.heroMode !== 'none' && (
        <div className="hidden [@media(min-height:540px)]:block w-full overflow-hidden">
          {home.heroMode === 'custom_image' && home.customImageDataUrl ? (
            <img
              src={home.customImageDataUrl}
              alt={lang === 'en' ? 'Custom home backdrop' : 'Sfondo personalizzato della pagina principale'}
              className="w-full h-[clamp(115px,18vh,205px)] object-cover rounded-2xl ol-hero-mask"
            />
          ) : (
            <canvas
              ref={canvasRef}
              role="img"
              aria-label={
                home.heroMode === 'sunset_lake'
                  ? 'Illustrazione tramonto sul lago'
                  : home.heroMode === 'starry_night'
                    ? 'Illustrazione notte stellata'
                    : 'Illustrazione di creste alpine tra i pini al tramonto'
              }
              className="w-full h-[clamp(115px,18vh,205px)] block ol-hero-mask"
            />
          )}
        </div>
      )}

      {/* Titolo editoriale Georgia serif + sottotitolo */}
      <div className="space-y-1 sm:text-center w-full pt-1">
        <h2 className="ol-display-serif text-[clamp(32px,3.8vw,50px)] leading-[1.12] font-normal text-zinc-900">
          {home.greetingTitle.trim() || defaultGreeting}
        </h2>
        <p className="text-base sm:text-lg text-zinc-500 font-normal">
          {home.greetingSubtitle.trim() || defaultSub}
        </p>
      </div>
    </div>
  );
}
