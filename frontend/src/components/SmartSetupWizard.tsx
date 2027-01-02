import { useEffect, useState } from 'react';
import { AlertTriangle, Check, CheckCircle2, Cpu, Image as ImageIcon, Mic, MessageSquare, Sparkles, User, X, XCircle } from 'lucide-react';
import { useI18n } from '../lib/i18n';
import { getDisplayName, setDisplayName } from '../lib/theme';

interface OnboardingCheckItem {
  id: string;
  status: 'ok' | 'warn' | 'missing';
  title_it: string;
  title_en: string;
  detail_it: string;
  detail_en: string;
  action_it: string;
  action_en: string;
}

export type SetupProfile = 'text' | 'text_images' | 'text_voice' | 'full';

const SMART_SETUP_DONE_KEY = 'omnilocal_smart_setup_done';

export function hasCompletedSmartSetup(): boolean {
  try {
    return localStorage.getItem(SMART_SETUP_DONE_KEY) === '1';
  } catch {
    return true;
  }
}

export function markSmartSetupDone(): void {
  try {
    localStorage.setItem(SMART_SETUP_DONE_KEY, '1');
  } catch {
    /* ignore */
  }
}

interface Props {
  open: boolean;
  onClose: () => void;
  getApi: (path: string) => string;
  onDone?: (profile: SetupProfile) => void;
}

interface Recommendation {
  profile: SetupProfile;
  llm: string;
  llmSize: string;
  vision?: string;
  voice?: string;
  noteIt: string;
  noteEn: string;
}

function buildRecommendation(vramGb: number, profile: SetupProfile): Recommendation {
  const tier =
    vramGb >= 24 ? 'high' : vramGb >= 10 ? 'mid' : vramGb >= 6 ? 'entry' : 'cpu';

  const llmMap = {
    high: { name: 'Qwen 4 35B-A3B (IQ4_XS)', size: '~21 GB' },
    mid: { name: 'Qwen 2.5 14B Instruct (Q4_K_M)', size: '~9 GB' },
    entry: { name: 'Qwen 2.5 7B Instruct (Q4_K_M)', size: '~4.7 GB' },
    cpu: { name: 'Qwen 2.5 3B Instruct (Q4_K_M)', size: '~2.1 GB' },
  }[tier];

  return {
    profile,
    llm: llmMap.name,
    llmSize: llmMap.size,
    vision: profile === 'text_images' || profile === 'full' ? (vramGb >= 12 ? 'FLUX.2-dev-4bit / mmproj' : 'SDXL Turbo / Lightning') : undefined,
    voice: profile === 'text_voice' || profile === 'full' ? 'Whisper + Edge / Qwen3-TTS' : undefined,
    noteIt:
      tier === 'high'
        ? `Ottimo hardware (${vramGb.toFixed(0)} GB VRAM): puoi far girare fluidamente modelli grandi e multimodali.`
        : tier === 'mid'
          ? `Hardware bilanciato (${vramGb.toFixed(0)} GB VRAM): ottimo compromesso tra qualità e velocità.`
          : tier === 'entry'
            ? `VRAM contenuta (${vramGb.toFixed(0)} GB): consigliamo un modello 7B leggero e veloce.`
            : 'Modalità CPU / GPU leggera: consigliamo un modello 3B rapido o un server API locale.',
    noteEn:
      tier === 'high'
        ? `Great hardware (${vramGb.toFixed(0)} GB VRAM): you can comfortably run large & multimodal models.`
        : tier === 'mid'
          ? `Balanced hardware (${vramGb.toFixed(0)} GB VRAM): ideal mix of quality and speed.`
          : tier === 'entry'
            ? `Entry VRAM (${vramGb.toFixed(0)} GB): a fast 7B quantized model is recommended.`
            : 'CPU / light GPU mode: a fast 3B model or a local/remote API server is recommended.',
  };
}

export function SmartSetupWizard({ open, onClose, getApi, onDone }: Props) {
  const { L } = useI18n();
  const [step, setStep] = useState<1 | 2>(1);
  const [profile, setProfile] = useState<SetupProfile>('text');
  const [gpuName, setGpuName] = useState('');
  const [vramGb, setVramGb] = useState(0);
  const [detectedEngines, setDetectedEngines] = useState<string[]>([]);
  const [onboardingChecks, setOnboardingChecks] = useState<OnboardingCheckItem[]>([]);
  const [scanning, setScanning] = useState(false);
  const [nameDraft, setNameDraft] = useState<string>(() => getDisplayName());

  useEffect(() => {
    if (!open) return;
    setStep(1);
    setNameDraft(getDisplayName());
    setScanning(true);
    const run = async () => {
      try {
        const [stRes, prRes, diagRes] = await Promise.all([
          fetch(getApi('/api/status')),
          fetch(getApi('/api/providers/status')),
          fetch(getApi('/api/system/onboarding-check')),
        ]);
        if (stRes.ok) {
          const st = await stRes.json();
          const g = st?.gpu || {};
          if (g.name) setGpuName(String(g.name));
          if (g.memory_total_mb) setVramGb(Number(g.memory_total_mb) / 1024);
        }
        if (prRes.ok) {
          const pr = await prRes.json();
          const engines: string[] = [];
          for (const e of pr?.local_engines || []) {
            if (e?.online && e?.name) engines.push(String(e.name));
          }
          setDetectedEngines(engines);
        }
        if (diagRes.ok) {
          const diag = await diagRes.json();
          if (Array.isArray(diag?.checks)) {
            setOnboardingChecks(diag.checks);
          }
        }
      } catch {
        /* offline */
      } finally {
        setScanning(false);
      }
    };
    void run();
  }, [open, getApi]);

  if (!open) return null;

  const profiles: Array<{ id: SetupProfile; titleIt: string; titleEn: string; descIt: string; descEn: string; Icon: any }> = [
    {
      id: 'text',
      titleIt: 'Solo testo',
      titleEn: 'Text only',
      descIt: 'Chat, coding, agenti e ricerca — il più veloce e leggero.',
      descEn: 'Chat, coding, agents & search — fastest and lightest.',
      Icon: MessageSquare,
    },
    {
      id: 'text_images',
      titleIt: 'Testo + Immagini',
      titleEn: 'Text + Images',
      descIt: 'Chat + generazione immagini / visione su foto e screenshot.',
      descEn: 'Chat + image generation / vision on photos & screenshots.',
      Icon: ImageIcon,
    },
    {
      id: 'text_voice',
      titleIt: 'Testo + Voce',
      titleEn: 'Text + Voice',
      descIt: 'Chat + dettatura vocale (Whisper) e risposte lette ad alta voce.',
      descEn: 'Chat + voice input (Whisper) and spoken replies.',
      Icon: Mic,
    },
    {
      id: 'full',
      titleIt: 'Tutto (Testo + Voce + Immagini)',
      titleEn: 'Full (Text + Voice + Images)',
      descIt: 'Esperienza multimodale completa sul tuo PC.',
      descEn: 'Complete multimodal experience on your PC.',
      Icon: Sparkles,
    },
  ];

  const rec = buildRecommendation(vramGb, profile);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-sm p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="smart-setup-title"
    >
      <div className="w-full max-w-xl rounded-2xl border border-[#E7E3DA] bg-white shadow-2xl overflow-hidden">
        <div className="flex items-center justify-between px-5 py-4 border-b border-[#ECE9E2]">
          <div>
            <h2 id="smart-setup-title" className="text-base font-semibold text-zinc-900">
              {step === 1
                ? L('Cosa vuoi fare con Omniko?', 'What do you want Omniko to do?')
                : L('Configurazione consigliata', 'Recommended setup')}
            </h2>
            <p className="text-xs text-zinc-500 mt-0.5">
              {L(
                `Passo ${step} di 2 · Semplice e senza configurazioni complesse`,
                `Step ${step} of 2 · Simple, zero jargon`,
              )}
            </p>
          </div>
          <button
            type="button"
            onClick={() => {
              markSmartSetupDone();
              onClose();
            }}
            className="p-1.5 rounded-lg text-zinc-500 hover:bg-[#F3F1EA] cursor-pointer"
            aria-label={L('Chiudi', 'Close')}
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="p-5 space-y-4">
          {step === 1 ? (
            <div className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {profiles.map(({ id, titleIt, titleEn, descIt, descEn, Icon }) => {
                  const active = profile === id;
                  return (
                    <button
                      key={id}
                      type="button"
                      onClick={() => setProfile(id)}
                      className={`text-left rounded-xl border p-4 transition-all cursor-pointer ${
                        active
                          ? 'ol-nav-active border-[var(--ol-accent)] ring-1 ring-[var(--ol-accent)]/30'
                          : 'border-[#ECE9E2] bg-[#FBFAF7] hover:border-[var(--ol-border-soft)]'
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <Icon className={`h-4 w-4 ${active ? 'text-[var(--ol-accent)]' : 'text-zinc-600'}`} />
                        {active && <Check className="h-4 w-4 text-[var(--ol-accent)]" />}
                      </div>
                      <div className="mt-2 text-sm font-semibold text-zinc-900">{L(titleIt, titleEn)}</div>
                      <div className="mt-0.5 text-[11px] text-zinc-500 leading-relaxed">{L(descIt, descEn)}</div>
                    </button>
                  );
                })}
              </div>
              <label className="block space-y-1.5 text-xs pt-1">
                <span className="font-medium text-zinc-700 inline-flex items-center gap-1.5">
                  <User className="h-3.5 w-3.5 text-[var(--ol-accent)]" />
                  {L('Come vuoi essere salutato in Home? (opzionale)', 'How should Home greet you? (optional)')}
                </span>
                <input
                  type="text"
                  value={nameDraft}
                  onChange={e => setNameDraft(e.target.value)}
                  placeholder={L('es. Matteo', 'e.g. Matteo')}
                  className="w-full rounded-xl border border-[#ECE9E2] bg-[#FBFAF7] px-3 py-2 text-xs text-zinc-900 outline-none focus:border-[var(--ol-accent)]"
                />
              </label>
            </div>
          ) : (
            <div className="space-y-3">
              <div className="rounded-xl border border-[#ECE9E2] bg-[#FBFAF7] p-3.5 text-xs space-y-1">
                <div className="flex items-center gap-1.5 font-semibold text-zinc-900">
                  <Cpu className="h-4 w-4 text-emerald-600" />
                  {scanning
                    ? L('Scansione hardware in corso...', 'Scanning hardware...')
                    : gpuName
                      ? `${gpuName} · ${vramGb.toFixed(0)} GB VRAM`
                      : L('CPU / GPU non rilevata', 'CPU / GPU not detected')}
                </div>
                <p className="text-zinc-600">{L(rec.noteIt, rec.noteEn)}</p>
                {detectedEngines.length > 0 && (
                  <p className="text-emerald-700 font-medium pt-1">
                    {L('Motori già attivi trovati:', 'Detected local engines:')}{' '}
                    {detectedEngines.join(', ')}
                  </p>
                )}
              </div>

              <div className="rounded-xl border border-[#ECE9E2] bg-white p-3.5 space-y-2 text-xs">
                <div className="font-semibold text-zinc-900">
                  {L('Modelli consigliati per te', 'Recommended models for you')}
                </div>
                <div className="flex items-center justify-between py-1 border-b border-[#F3F1EA]">
                  <span className="text-zinc-600">{L('Modello chat (LLM)', 'Chat model (LLM)')}</span>
                  <span className="font-semibold text-zinc-900">{rec.llm} <span className="text-zinc-400 font-normal">({rec.llmSize})</span></span>
                </div>
                {rec.vision && (
                  <div className="flex items-center justify-between py-1 border-b border-[#F3F1EA]">
                    <span className="text-zinc-600">{L('Immagini / Vision', 'Images / Vision')}</span>
                    <span className="font-semibold text-zinc-900">{rec.vision}</span>
                  </div>
                )}
                {rec.voice && (
                  <div className="flex items-center justify-between py-1">
                    <span className="text-zinc-600">{L('Voce & Audio', 'Voice & Audio')}</span>
                    <span className="font-semibold text-zinc-900">{rec.voice}</span>
                  </div>
                )}
              </div>

              {onboardingChecks.length > 0 && (
                <div className="rounded-xl border border-[#ECE9E2] bg-[#FBFAF7] p-3.5 space-y-2 text-xs">
                  <div className="font-semibold text-zinc-900">
                    {L('Diagnostica di sistema', 'System readiness checks')}
                  </div>
                  <div className="space-y-1.5">
                    {onboardingChecks.map(item => (
                      <div key={item.id} className="flex items-start gap-2 rounded-lg bg-white border border-[#ECE9E2] px-2.5 py-2">
                        {item.status === 'ok' ? (
                          <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600 shrink-0 mt-0.5" />
                        ) : item.status === 'warn' ? (
                          <AlertTriangle className="h-3.5 w-3.5 text-amber-600 shrink-0 mt-0.5" />
                        ) : (
                          <XCircle className="h-3.5 w-3.5 text-rose-600 shrink-0 mt-0.5" />
                        )}
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-zinc-900">{L(item.title_it, item.title_en)}</span>
                            <span className="text-[10px] text-zinc-500 truncate">{L(item.action_it, item.action_en)}</span>
                          </div>
                          <div className="text-[11px] text-zinc-600">{L(item.detail_it, item.detail_en)}</div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>

        <div className="flex items-center justify-between px-5 py-3.5 border-t border-[#ECE9E2] bg-[#FBFAF7]">
          {step === 2 ? (
            <button type="button" onClick={() => setStep(1)} className="px-3 py-1.5 rounded-xl text-xs font-medium text-zinc-600 hover:bg-[#ECE9E2] cursor-pointer">
              {L('Indietro', 'Back')}
            </button>
          ) : (
            <span />
          )}
          {step === 1 ? (
            <button type="button" onClick={() => setStep(2)} className="px-4 py-1.5 rounded-xl bg-zinc-900 text-white text-xs font-semibold hover:bg-zinc-700 cursor-pointer">
              {L('Scansiona & Continua →', 'Scan & Continue →')}
            </button>
          ) : (
            <button
              type="button"
              onClick={() => {
                try {
                  localStorage.setItem('omnilocal_setup_profile', profile);
                } catch {}
                setDisplayName(nameDraft);
                markSmartSetupDone();
                onDone?.(profile);
                onClose();
              }}
              className="px-4 py-1.5 rounded-xl ol-btn-primary text-xs font-semibold cursor-pointer"
            >
              {L('Applica & Inizia', 'Apply & Start')}
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
