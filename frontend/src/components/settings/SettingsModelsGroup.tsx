import React from 'react';

/**
 * Wrapper strutturale per la sezione Modelli estratta da SettingsView (OL-16).
 * Mantiene immutati formato e valori delle preferenze salvate.
 */
export function SettingsModelsGroup({ children }: { children: React.ReactNode }) {
  return (
    <section aria-label="Impostazioni Modelli" className="space-y-4">
      <div className="flex items-center justify-between px-1">
        <span className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
          Modelli e inferenza
        </span>
      </div>
      {children}
    </section>
  );
}
