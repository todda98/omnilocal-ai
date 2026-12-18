import { useRef, useState } from 'react'
import { useStore } from '../store'
import type { Budget, Category, InvestmentEvent, Transaction } from '../types'
import { Button, Card, Notice, inputCls } from './ui'

export function Settings() {
  const categories = useStore((s) => s.categories)
  const updateCategory = useStore((s) => s.updateCategory)
  const addCategory = useStore((s) => s.addCategory)
  const deleteCategory = useStore((s) => s.deleteCategory)
  const recategorizeAll = useStore((s) => s.recategorizeAll)
  const clearTransactions = useStore((s) => s.clearTransactions)
  const transactions = useStore((s) => s.transactions)
  const budgets = useStore((s) => s.budgets)
  const investments = useStore((s) => s.investments)
  const hydrate = useStore((s) => s.hydrate)

  const [newName, setNewName] = useState('')
  const [recatDone, setRecatDone] = useState(false)
  const [restoreMsg, setRestoreMsg] = useState<string | null>(null)
  const [restoreErr, setRestoreErr] = useState<string | null>(null)
  const restoreInput = useRef<HTMLInputElement>(null)

  function exportData() {
    const data = JSON.stringify(
      {
        version: 1,
        exportedAt: new Date().toISOString(),
        transactions,
        categories,
        budgets,
        // Broker events live in their own list; leaving them out meant the
        // Investments section could not be restored from a backup at all.
        investments,
      },
      null,
      2,
    )
    const blob = new Blob([data], { type: 'application/json' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `spese-backup-${new Date().toISOString().slice(0, 10)}.json`
    a.click()
    URL.revokeObjectURL(url)
  }

  /**
   * Load a previously exported backup, replacing everything currently held.
   *
   * Exporting without a way to read the file back is a backup in name only,
   * so this is the other half. Backups written before investments were
   * included restore fine — the missing list just comes back empty.
   */
  async function restoreData(file: File) {
    setRestoreMsg(null)
    setRestoreErr(null)
    try {
      const parsed = JSON.parse(await file.text()) as {
        transactions?: Transaction[]
        categories?: Category[]
        budgets?: Budget[]
        investments?: InvestmentEvent[]
      }
      if (!Array.isArray(parsed.transactions) || !Array.isArray(parsed.categories)) {
        setRestoreErr('Questo file non sembra un backup dell\'app.')
        return
      }
      const counts = {
        t: parsed.transactions.length,
        i: parsed.investments?.length ?? 0,
      }
      const ok = confirm(
        `Ripristinare ${counts.t} movimenti e ${counts.i} operazioni di investimento?\n\n` +
          'Tutti i dati attualmente nell\'app verranno sostituiti.',
      )
      if (!ok) return

      hydrate({
        transactions: parsed.transactions,
        categories: parsed.categories,
        budgets: Array.isArray(parsed.budgets) ? parsed.budgets : [],
        investments: Array.isArray(parsed.investments) ? parsed.investments : [],
      })
      setRestoreMsg(`Ripristinati ${counts.t} movimenti e ${counts.i} operazioni.`)
    } catch {
      setRestoreErr('Non riesco a leggere il file: assicurati che sia il JSON esportato da qui.')
    }
  }

  return (
    <div className="space-y-6">
      <Card className="p-5">
        <div className="mb-3 flex items-center justify-between gap-2">
          <h2 className="card-title">Categorie e regole</h2>
          <Button
            variant="secondary"
            onClick={() => {
              recategorizeAll()
              setRecatDone(true)
              setTimeout(() => setRecatDone(false), 2000)
            }}
          >
            {recatDone ? 'Fatto ✓' : 'Ri-categorizza tutto'}
          </Button>
        </div>
        <p className="mb-4 text-sm text-muted">
          Le parole chiave (separate da virgola) vengono cercate nelle descrizioni per assegnare
          la categoria automaticamente. Le categorie impostate a mano non vengono sovrascritte.
        </p>

        <div className="space-y-2.5">
          {categories.map((c) => (
            <div
              key={c.id}
              className="flex flex-col gap-2 rounded-md border border-line p-3 sm:flex-row sm:items-center"
            >
              <input
                type="color"
                value={c.color}
                onChange={(e) => updateCategory(c.id, { color: e.target.value })}
                className="h-9 w-9 shrink-0 cursor-pointer rounded-md border-0 bg-transparent p-0"
                title="Colore"
              />
              <input
                type="text"
                value={c.icon}
                onChange={(e) => updateCategory(c.id, { icon: e.target.value })}
                className={`${inputCls} w-12 shrink-0 text-center`}
                title="Icona"
              />
              <input
                type="text"
                value={c.name}
                onChange={(e) => updateCategory(c.id, { name: e.target.value })}
                className={`${inputCls} w-full font-medium sm:w-48`}
              />
              <input
                type="text"
                value={c.keywords.join(', ')}
                placeholder="parole chiave, separate, da virgola"
                onChange={(e) =>
                  updateCategory(c.id, {
                    keywords: e.target.value.split(',').map((k) => k.trim().toLowerCase()).filter(Boolean),
                  })
                }
                className={`${inputCls} w-full flex-1`}
              />
              {c.id !== 'uncategorized' && (
                <button
                  onClick={() => {
                    if (confirm(`Eliminare la categoria "${c.name}"?`)) deleteCategory(c.id)
                  }}
                  className="shrink-0 rounded-md px-2 py-1 text-faint hover:text-negative"
                  title="Elimina categoria"
                >
                  ✕
                </button>
              )}
            </div>
          ))}
        </div>

        <div className="mt-4 flex gap-2">
          <input
            type="text"
            value={newName}
            onChange={(e) => setNewName(e.target.value)}
            placeholder="Nuova categoria…"
            className={`${inputCls} flex-1`}
          />
          <Button
            onClick={() => {
              if (!newName.trim()) return
              addCategory({ name: newName.trim(), color: '#3987e5', icon: '🏷️', keywords: [] })
              setNewName('')
            }}
          >
            Aggiungi
          </Button>
        </div>
      </Card>

      <Card className="p-5">
        <h2 className="card-title mb-1">Dati</h2>
        <p className="mb-4 text-sm text-muted">
          Esporta un backup completo — movimenti, investimenti, categorie e budget — o
          ricaricane uno salvato in precedenza. Utile anche per spostare i dati su un altro
          browser o computer.
        </p>
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" onClick={exportData}>
            Esporta backup (JSON)
          </Button>
          <input
            ref={restoreInput}
            type="file"
            accept="application/json,.json"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0]
              if (file) void restoreData(file)
              e.target.value = ''
            }}
          />
          <Button variant="secondary" onClick={() => restoreInput.current?.click()}>
            Ripristina da backup
          </Button>
          <button
            onClick={() => {
              if (confirm('Eliminare TUTTI i movimenti? Le categorie e i budget restano.'))
                clearTransactions()
            }}
            className="rounded-md border border-negative/40 px-3.5 py-2 text-sm font-medium text-negative hover:bg-negative/10"
          >
            Cancella tutti i movimenti
          </button>
        </div>
        {restoreMsg && <Notice tone="success" className="mt-3">{restoreMsg}</Notice>}
        {restoreErr && <Notice tone="error" className="mt-3">{restoreErr}</Notice>}
      </Card>
    </div>
  )
}
