import React from 'react';
import jsQR from 'jsqr';
import { Camera, X } from 'lucide-react';

export interface PairingPayload {
  url: string;
  token: string;
}

interface PairingScanProps {
  open: boolean;
  onClose: () => void;
  onPaired: (p: PairingPayload) => void;
}

/** Dimensione massima lato lungo prima della decifica (le foto del telefono
 *  sono enormi; jsQR su immagini ridotte è più veloce e altrettanto preciso
 *  per un QR a schermo). */
const MAX_SIDE = 1600;

/**
 * Scansione QR di pairing: l'utente scatta una foto (o sceglie uno screenshot)
 * dell'QR mostrato sul PC; l'immagine viene decodificata con jsQR e il payload
 * {v:1, url, token} applicato alle impostazioni. Niente plugin nativi: l'input
 * file con accept="image/*" apre su Android/iOS la fotocamera o la galleria.
 */
export function PairingScan({ open, onClose, onPaired }: PairingScanProps) {
  const [status, setStatus] = React.useState<'idle' | 'decoding' | 'error'>('idle');
  const [errMsg, setErrMsg] = React.useState('');
  const fileRef = React.useRef<HTMLInputElement>(null);

  React.useEffect(() => {
    if (open) {
      setStatus('idle');
      setErrMsg('');
    }
  }, [open]);

  const handleFile = async (file: File) => {
    setStatus('decoding');
    setErrMsg('');
    try {
      const bitmap = await createImageBitmap(file);
      const scale = Math.min(1, MAX_SIDE / Math.max(bitmap.width, bitmap.height));
      const canvas = document.createElement('canvas');
      canvas.width = Math.max(1, Math.round(bitmap.width * scale));
      canvas.height = Math.max(1, Math.round(bitmap.height * scale));
      const ctx = canvas.getContext('2d', { willReadFrequently: true });
      if (!ctx) throw new Error('canvas 2d non disponibile');
      ctx.drawImage(bitmap, 0, 0, canvas.width, canvas.height);
      bitmap.close?.();
      const imageData = ctx.getImageData(0, 0, canvas.width, canvas.height);
      const code = jsQR(imageData.data, imageData.width, imageData.height);
      if (!code) {
        setStatus('error');
        setErrMsg('Nessun QR valido trovato nell\'immagine. Riprova: avvicina il telefono allo schermo e migliora la luce.');
        return;
      }
      let parsed: unknown;
      try {
        parsed = JSON.parse(code.data);
      } catch {
        parsed = null;
      }
      const p = parsed as { v?: number; url?: unknown; token?: unknown } | null;
      if (!p || p.v !== 1 || typeof p.url !== 'string' || !/^https?:\/\//i.test(p.url)) {
        setStatus('error');
        setErrMsg('Questo QR non è un codice di pairing OmniLocal (versione o formato non riconosciuto).');
        return;
      }
      onPaired({ url: p.url, token: typeof p.token === 'string' ? p.token : '' });
    } catch {
      setStatus('error');
      setErrMsg('Impossibile leggere l\'immagine selezionata.');
    }
  };

  if (!open) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="Scansiona QR di pairing"
    >
      <div
        className="w-full max-w-sm rounded-2xl bg-white border border-[#E2DDD4] shadow-2xl p-5 space-y-4"
        onClick={e => e.stopPropagation()}
      >
        <div className="flex items-center justify-between">
          <h3 className="text-sm font-bold text-zinc-900 flex items-center gap-2">
            <Camera className="h-4 w-4 text-emerald-700" />
            Scansiona QR di pairing
          </h3>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-zinc-500 hover:text-zinc-900 hover:bg-[#EFECE6] cursor-pointer"
            title="Chiudi"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <p className="text-[11px] text-zinc-600">
          Inquadra il QR mostrato sul PC dal server: l&apos;immagine viene decodificata localmente
          (nessun upload) e configureranno automaticamente indirizzo e token del server.
        </p>

        <input
          ref={fileRef}
          type="file"
          accept="image/*"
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
          className="w-full py-3 rounded-xl bg-emerald-600 hover:bg-emerald-700 active:scale-98 text-white text-xs font-semibold shadow-md transition-all cursor-pointer disabled:opacity-50 flex items-center justify-center gap-2"
        >
          <Camera className="h-4 w-4" />
          <span>{status === 'decoding' ? 'Decodifica in corso...' : 'Scatta foto o sceglie immagine'}</span>
        </button>

        {status === 'error' && (
          <p className="text-[11px] text-red-700 bg-red-50 border border-red-500/30 rounded-lg px-3 py-2">
            {errMsg}
          </p>
        )}
      </div>
    </div>
  );
}