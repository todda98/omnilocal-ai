import React from 'react';

/**
 * Wrapper strutturale per la sezione Connessione estratta da SettingsView (OL-16).
 * Mantiene immutati chiavi, valori e componenti esistenti consentendo
 * isolamento progressivo e navigazione per gruppo.
 */
export function SettingsConnectionGroup({ children }: { children: React.ReactNode }) {
  return (
    <section aria-label="Impostazioni Connessione" className="space-y-4">
      <div className="flex items-center justify-between px-1">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
          Connessione
        </span>
      </div>
      {children}
    </section>
  );
}
