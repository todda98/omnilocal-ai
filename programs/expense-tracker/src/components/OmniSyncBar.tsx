import { useState, useSyncExternalStore } from 'react'
import {
  getOmniLocalSyncSnapshot,
  omniLocalSync,
  retryOmniLocalSync,
  subscribeOmniLocalSync,
  type SyncStatus,
} from '../lib/omnilocal'
import { useStore } from '../store'

interface StateSummary {
  transactions: number
  budgets: number
  investments: number
  accounts: number
}

function summarizeState(serialized: string): StateSummary | null {
  if (!serialized) return null
  try {
    const parsed = JSON.parse(serialized)
    const inner = parsed && typeof parsed === 'object' && 'state' in parsed ? parsed.state : parsed
    if (!inner || typeof inner !== 'object') return null
    return {
      transactions: Array.isArray(inner.transactions) ? inner.transactions.length : 0,
      budgets: Array.isArray(inner.budgets) ? inner.budgets.length : 0,
      investments: Array.isArray(inner.investments) ? inner.investments.length : 0,
      accounts:
        inner.accountBalances && typeof inner.accountBalances === 'object'
          ? Object.keys(inner.accountBalances).length
          : 0,
    }
  } catch {
    return null
  }
}

function downloadJson(filename: string, rawJson: string) {
  const blob = new Blob([rawJson], { type: 'application/json;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}

const BADGE_STYLE: Record<SyncStatus, { dot: string; text: string; border: string }> = {
  saved: {
    dot: 'bg-emerald-500',
    text: 'text-muted',
    border: 'border-line',
  },
  syncing: {
    dot: 'bg-sky-500 animate-pulse',
    text: 'text-fg',
    border: 'border-line',
  },
  local_only: {
    dot: 'bg-amber-500',
    text: 'text-amber-600 dark:text-amber-400',
    border: 'border-amber-500/40',
  },
  needs_attention: {
    dot: 'bg-rose-500',
    text: 'text-rose-600 dark:text-rose-400 font-medium',
    border: 'border-rose-500/50 bg-rose-500/10',
  },
}

export function OmniSyncBar() {
  const snap = useSyncExternalStore(subscribeOmniLocalSync, getOmniLocalSyncSnapshot)
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const hydrate = useStore((s) => s.hydrate)

  const style = BADGE_STYLE[snap.status]
  const localSummary = snap.conflict ? summarizeState(snap.conflict.localState) : null
  const remoteSummary = snap.conflict ? summarizeState(snap.conflict.remoteState) : null

  const handleUseRemote = async () => {
    setBusy(true)
    try {
      const remoteRaw = await omniLocalSync.acceptRemoteConflict()
      if (remoteRaw) {
        const parsed = JSON.parse(remoteRaw)
        const inner = parsed && typeof parsed === 'object' && 'state' in parsed ? parsed.state : parsed
        if (inner && typeof inner === 'object') {
          hydrate({
            transactions: Array.isArray(inner.transactions) ? inner.transactions : [],
            categories: Array.isArray(inner.categories) ? inner.categories : [],
            budgets: Array.isArray(inner.budgets) ? inner.budgets : [],
            investments: Array.isArray(inner.investments) ? inner.investments : [],
          })
        }
      }
      setOpen(false)
    } finally {
      setBusy(false)
    }
  }

  const handleKeepLocal = async () => {
    setBusy(true)
    try {
      const ok = await omniLocalSync.keepLocalConflict()
      if (ok) setOpen(false)
    } finally {
      setBusy(false)
    }
  }

  const handleRetry = async () => {
    setBusy(true)
    try {
      const ok = await retryOmniLocalSync()
      if (ok) setOpen(false)
    } finally {
      setBusy(false)
    }
  }

  const handleExportCurrent = () => {
    const meta = omniLocalSync._getMeta()
    const raw =
      meta.draftState ??
      meta.confirmedState ??
      JSON.stringify({ state: useStore.getState(), version: 1 })
    downloadJson(`spese-backup-locale-${new Date().toISOString().slice(0, 10)}.json`, raw)
  }

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className={`flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs transition hover:bg-surface2 ${style.border} ${style.text}`}
        title={snap.lastError?.message ?? snap.label}
        aria-label={`Stato sincronizzazione: ${snap.label}`}
      >
        <span className={`h-2 w-2 rounded-full ${style.dot}`} aria-hidden="true" />
        <span className="max-w-[140px] truncate">{snap.label}</span>
      </button>

      {open && (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 backdrop-blur-xs"
          role="dialog"
          aria-modal="true"
          aria-labelledby="sync-dialog-title"
        >
          <div className="w-full max-w-lg rounded-xl border border-line bg-surface p-5 shadow-xl">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 id="sync-dialog-title" className="text-base font-semibold">
                  Stato salvataggio — {snap.label}
                </h2>
                <p className="mt-0.5 text-xs text-muted">
                  {snap.confirmedRevision !== null
                    ? `Revisione confermata dal server: #${snap.confirmedRevision}`
                    : 'Nessuna sincronizzazione confermata finora'}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setOpen(false)}
                className="rounded-md px-2 py-1 text-sm text-muted hover:bg-surface2 hover:text-fg"
                aria-label="Chiudi"
              >
                ✕
              </button>
            </div>

            {snap.lastError && (
              <div className="mt-4 rounded-lg border border-rose-500/40 bg-rose-500/10 p-3 text-xs text-fg">
                <p className="font-medium">{snap.lastError.message}</p>
                {snap.lastError.sizeBytes !== undefined && snap.lastError.maxBytes !== undefined && (
                  <p className="mt-1 text-muted">
                    Dimensione attuale: {(snap.lastError.sizeBytes / 1024).toFixed(1)} KB · Limite:{' '}
                    {(snap.lastError.maxBytes / 1024).toFixed(1)} KB
                  </p>
                )}
              </div>
            )}

            {snap.conflict ? (
              <div className="mt-4 space-y-3">
                <p className="text-xs text-muted">
                  Due dispositivi hanno modificato i dati dalla stessa versione. Nessun importo
                  viene fuso automaticamente: confronta le due copie, esportale se vuoi conservarle
                  entrambe, poi scegli quale versione rendere attiva.
                </p>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div className="rounded-lg border border-line bg-canvas p-3 text-xs">
                    <p className="font-semibold">Questo dispositivo (bozza)</p>
                    {localSummary ? (
                      <ul className="mt-1.5 space-y-0.5 text-muted">
                        <li>Movimenti: {localSummary.transactions}</li>
                        <li>Budget: {localSummary.budgets}</li>
                        <li>Investimenti: {localSummary.investments}</li>
                        <li>Conti: {localSummary.accounts}</li>
                      </ul>
                    ) : (
                      <p className="mt-1 text-muted">Dati locali presenti</p>
                    )}
                    <button
                      type="button"
                      onClick={() =>
                        downloadJson('spese-conflitto-locale.json', snap.conflict!.localState)
                      }
                      className="mt-2.5 w-full rounded-md border border-line px-2 py-1.5 text-xs hover:bg-surface2"
                    >
                      Esporta locale (JSON)
                    </button>
                  </div>

                  <div className="rounded-lg border border-line bg-canvas p-3 text-xs">
                    <p className="font-semibold">
                      Server (rev. #{snap.conflict.remoteRevision})
                    </p>
                    {remoteSummary ? (
                      <ul className="mt-1.5 space-y-0.5 text-muted">
                        <li>Movimenti: {remoteSummary.transactions}</li>
                        <li>Budget: {remoteSummary.budgets}</li>
                        <li>Investimenti: {remoteSummary.investments}</li>
                        <li>Conti: {remoteSummary.accounts}</li>
                      </ul>
                    ) : (
                      <p className="mt-1 text-muted">Dati remoti presenti</p>
                    )}
                    <button
                      type="button"
                      onClick={() =>
                        downloadJson('spese-conflitto-remoto.json', snap.conflict!.remoteState)
                      }
                      className="mt-2.5 w-full rounded-md border border-line px-2 py-1.5 text-xs hover:bg-surface2"
                    >
                      Esporta remoto (JSON)
                    </button>
                  </div>
                </div>

                <div className="flex flex-wrap justify-end gap-2 pt-2">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={handleUseRemote}
                    className="rounded-md border border-line px-3 py-1.5 text-xs font-medium hover:bg-surface2 disabled:opacity-50"
                  >
                    Usa versione remota
                  </button>
                  <button
                    type="button"
                    disabled={busy}
                    onClick={handleKeepLocal}
                    className="rounded-md bg-fg px-3 py-1.5 text-xs font-medium text-canvas hover:opacity-90 disabled:opacity-50"
                  >
                    Mantieni versione locale
                  </button>
                </div>
              </div>
            ) : (
              <div className="mt-4 flex flex-wrap items-center justify-between gap-2">
                <button
                  type="button"
                  onClick={handleExportCurrent}
                  className="rounded-md border border-line px-3 py-1.5 text-xs hover:bg-surface2"
                >
                  Esporta copia locale (JSON)
                </button>
                <div className="flex gap-2">
                  {snap.hasUnsavedDraft && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={handleRetry}
                      className="rounded-md bg-fg px-3 py-1.5 text-xs font-medium text-canvas hover:opacity-90 disabled:opacity-50"
                    >
                      {busy ? 'Invio…' : 'Riprova salvataggio'}
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => setOpen(false)}
                    className="rounded-md border border-line px-3 py-1.5 text-xs hover:bg-surface2"
                  >
                    Chiudi
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </>
  )
}
