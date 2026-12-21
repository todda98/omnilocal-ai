import { useState } from 'react';
import { ShieldAlert } from 'lucide-react';
import { useI18n } from '../lib/i18n';

interface Props {
  appName: string;
  onCancel: () => void;
  onConfirm: (rememberChoice: boolean) => void;
}

/**
 * Avviso bloccante prima di aprire un'app generata con App Factory.
 * Non sostituisce l'isolamento di sicurezza (vedi docs/APP_FACTORY_SECURITY.md),
 * ma rende esplicito che l'app esegue codice nella stessa origine di OmniLocal.
 */
export function AppFactoryConsentDialog({ appName, onCancel, onConfirm }: Props) {
  const { L } = useI18n();
  const [remember, setRemember] = useState(false);

  return (
    <div
      className="fixed inset-0 z-[90] flex items-center justify-center bg-zinc-950/55 backdrop-blur-sm p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="app-factory-consent-title"
      aria-describedby="app-factory-consent-desc"
    >
      <div className="w-full max-w-md rounded-2xl border border-amber-200 bg-white shadow-2xl p-5 space-y-4">
        <div className="flex items-start gap-3">
          <span className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-amber-50 text-amber-700">
            <ShieldAlert className="h-5 w-5" />
          </span>
          <div className="min-w-0">
            <h2 id="app-factory-consent-title" className="text-base font-semibold text-zinc-900">
              {L('Aprire questa app generata?', 'Open this generated app?')}
            </h2>
            <p id="app-factory-consent-desc" className="text-xs text-zinc-600 mt-1 break-words">
              <strong className="text-zinc-900">{appName}</strong>
            </p>
          </div>
        </div>

        <div className="rounded-xl border border-amber-200 bg-amber-50 px-3.5 py-3 text-xs text-amber-900 space-y-2">
          <p>
            {L(
              'Questa app esegue codice HTML e JavaScript sul tuo dispositivo con la stessa origine di OmniLocal (same-origin).',
              'This app runs HTML and JavaScript on your device with the same origin as OmniLocal (same-origin).',
            )}
          </p>
          <p>
            {L(
              "Può leggere il token API salvato nel browser, chiamare le API locali e accedere allo stato delle app. Non è isolata in un sandbox separato: aprila solo se ti fidi del codice dell'app.",
              "It can read the API token stored in the browser, call local APIs and access app state. It is not isolated in a separate sandbox: open it only if you trust the app's code.",
            )}
          </p>
          <p className="text-[11px] text-amber-800/90">
            {L('Dettagli tecnici in ', 'Technical details in ')}
            <code className="font-mono">docs/APP_FACTORY_SECURITY.md</code>
          </p>
        </div>

        <label className="flex items-start gap-2 text-xs text-zinc-700 cursor-pointer">
          <input
            type="checkbox"
            checked={remember}
            onChange={e => setRemember(e.target.checked)}
            className="mt-0.5 accent-emerald-600"
          />
          <span>
            {L(
              'Consenti App Factory: apri le prossime app generate senza chiedere (puoi revocare in Impostazioni → App Factory).',
              'Allow App Factory: open future generated apps without asking (you can revoke in Settings → App Factory).',
            )}
          </span>
        </label>

        <div className="flex flex-wrap justify-end gap-2">
          <button
            type="button"
            onClick={onCancel}
            className="rounded-full px-4 py-2 text-xs font-medium bg-[#F3F1EA] text-zinc-700 hover:bg-[#E7E3DA] cursor-pointer"
          >
            {L('Annulla', 'Cancel')}
          </button>
          <button
            type="button"
            onClick={() => onConfirm(remember)}
            className="rounded-full px-4 py-2 text-xs font-semibold bg-zinc-900 text-white hover:bg-zinc-700 cursor-pointer"
          >
            {L("Apri comunque", 'Open anyway')}
          </button>
        </div>
      </div>
    </div>
  );
}
