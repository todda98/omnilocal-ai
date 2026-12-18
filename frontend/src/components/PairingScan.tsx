import React from 'react';
import jsQR from 'jsqr';
import { Camera, Image as ImageIcon, RefreshCw, X } from 'lucide-react';
import { useI18n } from '../lib/i18n';

export interface PairingPayload {
  url: string;
  token: string;
}

interface PairingScanProps {
  open: boolean;
  onClose: () => void;
  onPaired: (p: PairingPayload) => void;
}

const MAX_SIDE = 1600;

/**
 * Live camera QR pairing scanner (getUserMedia + jsQR) with automatic detection
 * and gallery/photo fallback. Works natively in Capacitor Android WebView and
 * mobile/desktop browsers with zero external uploads.
 */
export function PairingScan({ open, onClose, onPaired }: PairingScanProps) {
  const { L } = useI18n();
  const [status, setStatus] = React.useState<'idle' | 'camera' | 'decoding' | 'error'>('idle');
  const [errMsg, setErrMsg] = React.useState('');
  const [cameraActive, setCameraActive] = React.useState(false);
  const fileRef = React.useRef<HTMLInputElement>(null);
  const videoRef = React.useRef<HTMLVideoElement>(null);
  const streamRef = React.useRef<MediaStream | null>(null);
  const rafRef = React.useRef<number | null>(null);
  const onPairedRef = React.useRef(onPaired);
  onPairedRef.current = onPaired;

  const stopCamera = React.useCallback(() => {
    if (rafRef.current !== null) {
      cancelAnimationFrame(rafRef.current);
      rafRef.current = null;
    }
    if (streamRef.current) {
      streamRef.current.getTracks().forEach(t => {
        try { t.stop(); } catch {}
      });
      streamRef.current = null;
    }
    if (videoRef.current) {
      videoRef.current.srcObject = null;
    }
    setCameraActive(false);
  }, []);

  const decodePayload = React.useCallback(
    (raw: string): PairingPayload | null => {
      let parsed: unknown = null;
      try {
        parsed = JSON.parse(raw);
      } catch {
        parsed = null;
      }
      const p = parsed as { v?: number; url?: unknown; token?: unknown } | null;
      if (!p || p.v !== 1 || typeof p.url !== 'string' || !/^https?:\/\//i.test(p.url)) {
        return null;
      }
      return { url: p.url, token: typeof p.token === 'string' ? p.token : '' };
    },
    [],
  );

  const startLiveCamera = React.useCallback(async () => {
    stopCamera();
    setErrMsg('');
    if (!navigator.mediaDevices?.getUserMedia) {
      setStatus('error');
      setErrMsg(
        L(
          'Fotocamera live non supportata su questo browser: usa "Scegli foto/screenshot" qui sotto.',
          'Live camera is not available in this browser: use "Pick photo / screenshot" below.',
        ),
      );
      return;
    }
    try {
      setStatus('camera');
      const stream = await navigator.mediaDevices.getUserMedia({
        video: {
          facingMode: { ideal: 'environment' },
          width: { ideal: 1280 },
          height: { ideal: 720 },
        },
        audio: false,
      });
      streamRef.current = stream;
      setCameraActive(true);

      const video = videoRef.current;
      if (video) {
        video.srcObject = stream;
        video.setAttribute('playsinline', 'true');
        await video.play().catch(() => {});
      }

      const canvas = document.createElement('canvas');
      const ctx = canvas.getContext('2d', { willReadFrequently: true });
      let lastScanMs = 0;

      const tick = (now: number) => {
        if (!streamRef.current) return;
        const v = videoRef.current;
        if (v && ctx && v.readyState >= 2 && v.videoWidth > 0 && now - lastScanMs > 160) {
          lastScanMs = now;
          const scale = Math.min(1, 720 / Math.max(v.videoWidth, v.videoHeight));
          const cw = Math.max(1, Math.round(v.videoWidth * scale));
          const ch = Math.max(1, Math.round(v.videoHeight * scale));
          if (canvas.width !== cw || canvas.height !== ch) {
            canvas.width = cw;
            canvas.height = ch;
          }
          ctx.drawImage(v, 0, 0, cw, ch);
          const img = ctx.getImageData(0, 0, cw, ch);
          const code = jsQR(img.data, cw, ch, { inversionAttempts: 'dontInvert' });
          if (code?.data) {
            const payload = decodePayload(code.data);
            if (payload) {
              stopCamera();
              onPairedRef.current(payload);
              return;
            }
            setErrMsg(
              L(
                'QR rilevato ma non è un codice di pairing OmniLocal.',
                'QR detected, but it is not a valid OmniLocal pairing code.',
              ),
            );
          }
        }
        rafRef.current = requestAnimationFrame(tick);
      };
      rafRef.current = requestAnimationFrame(tick);
    } catch (e: any) {
      stopCamera();
      setStatus('error');
      const denied = e?.name === 'NotAllowedError' || e?.name === 'PermissionDeniedError';
      setErrMsg(
        denied
          ? L(
              'Permesso fotocamera negato. Concedilo nelle impostazioni Android oppure scegli una foto del QR dalla galleria.',
              'Camera permission denied. Allow Camera in Android settings or pick a QR photo from your gallery.',
            )
          : L(
              'Impossibile avviare la fotocamera. Riprova oppure scegli una foto del QR dalla galleria.',
              'Unable to start camera. Retry or pick a QR photo from your gallery.',
            ),
      );
    }
  }, [L, decodePayload, stopCamera]);

  React.useEffect(() => {
    if (open) {
      setStatus('idle');
      setErrMsg('');
      const timer = window.setTimeout(() => {
        void startLiveCamera();
      }, 80);
      return () => {
        window.clearTimeout(timer);
        stopCamera();
      };
    }
    stopCamera();
  }, [open, startLiveCamera, stopCamera]);

  const handleFile = async (file: File) => {
    stopCamera();
    setStatus('decoding');
    setErrMsg('');
    try {
      const bitmap = await createImageBitmap(file);
      const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height));
      const canvas = document.createElement('canvas');
      canvas.width = Math.max(1, Math.round(bitmap.width * scale));
      canvas.height = Math.max(1, Math.round(bitmap.height * scale));
      const ctx = canvas.getContext('2d', { willReadFrequently: true });
      if (!ctx) throw new Error('canvas 2d unavailable');
      ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
      bitmap.close?.();
      const imageData = ctx.getImageData(0, 0, canvas.width, canvas.height);
      const code = jsQR(imageData.data, imageData.width, imageData.height);
      if (!code) {
        setStatus('error');
        setErrMsg(
          L(
            "Nessun QR valido trovato nell'immagine. Riprova: avvicina il telefono allo schermo e migliora la luce.",
            'No valid QR found in the image. Move closer to the screen with better lighting and retry.',
          ),
        );
        return;
      }
      const payload = decodePayload(code.data);
      if (!payload) {
        setStatus('error');
        setErrMsg(
          L(
            'Questo QR non è un codice di pairing OmniLocal (versione o formato non riconosciuto).',
            'This QR is not a valid OmniLocal pairing code.',
          ),
        );
        return;
      }
      onPaired(payload);
    } catch {
      setStatus('error');
      setErrMsg(L("Impossibile leggere l'immagine selezionata.", 'Could not read the selected image.'));
    }
  };

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4"
      onClick={() => {
        stopCamera();
        onClose();
      }}
      role="dialog"
      aria-modal="true"
      aria-label={L('Scansiona QR di pairing', 'Scan pairing QR')}
    >
      <div
        className="w-full max-w-sm rounded-2xl bg-white border border-[#ECE9E2] shadow-2xl p-5 space-y-3.5"
        onClick={e => e.stopPropagation()}
      >
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-bold text-zinc-900 flex items-center gap-2">
            <Camera className="h-4 w-4 text-[var(--ol-accent)]" />
            {L('Scansiona QR di pairing', 'Scan pairing QR')}
          </h3>
          <button
            type="button"
            onClick={() => {
              stopCamera();
              onClose();
            }}
            className="p-1.5 rounded-lg text-zinc-500 hover:text-zinc-900 hover:bg-[#F3F1EA] cursor-pointer"
            title={L('Chiudi', 'Close')}
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <p className="text-[11px] text-zinc-600">
          {L(
            'Inquadra il QR mostrato sul PC in Impostazioni → Remoto e LAN: indirizzo e token vengono configurati in automatico.',
            'Point the camera at the QR shown on your PC in Settings → Remote & LAN to configure URL and token automatically.',
          )}
        </p>

        {/* Live Camera Viewfinder */}
        <div className="relative w-full aspect-square rounded-2xl overflow-hidden bg-zinc-950 border border-[#ECE9E2] flex items-center justify-center">
          <video
            ref={videoRef}
            muted
            playsInline
            autoPlay
            className={`w-full h-full object-cover ${cameraActive ? 'opacity-100' : 'opacity-0'}`}
          />
          {cameraActive ? (
            <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
              <div className="w-48 h-48 rounded-2xl border-2 border-emerald-400/90 shadow-[0_0_0_999px_rgba(0,0,0,0.38)]" />
            </div>
          ) : (
            <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 text-zinc-400 p-4 text-center">
              <Camera className="h-8 w-8 opacity-70" />
              <span className="text-xs">
                {status === 'decoding'
                  ? L('Decodifica immagine...', 'Decoding image...')
                  : L('Avvio fotocamera...', 'Starting camera...')}
              </span>
              {status === 'error' && (
                <button
                  type="button"
                  onClick={() => void startLiveCamera()}
                  className="mt-1 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full bg-white/15 hover:bg-white/25 text-white text-xs font-medium cursor-pointer"
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  {L('Riprova fotocamera', 'Retry camera')}
                </button>
              )}
            </div>
          )}
        </div>

        <input
          ref={fileRef}
          type="file"
          accept="image/*"
          capture="environment"
          className="hidden"
          onChange={e => {
            const f = e.target.files?.[0];
            if (f) void handleFile(f);
            e.target.value = '';
          }}
        />
        <button
          type="button"
          onClick={() => fileRef.current?.click()}
          disabled={status === 'decoding'}
          className="w-full py-2.5 rounded-xl bg-[#F3F1EA] hover:bg-[#ECE9E2] border border-[#ECE9E2] text-zinc-800 text-xs font-semibold transition-all cursor-pointer disabled:opacity-50 flex items-center justify-center gap-2"
        >
          <ImageIcon className="h-4 w-4" />
          <span>{status === 'decoding' ? L('Decodifica in corso...', 'Decoding...') : L('Oppure scegli foto / screenshot dalla galleria', 'Or pick photo / screenshot from gallery')}</span>
        </button>

        {errMsg && (
          <p className="text-[11px] text-red-700 bg-red-50 border border-red-500/30 rounded-lg px-3 py-2">
            {errMsg}
          </p>
        )}
      </div>
    </div>
  );
}