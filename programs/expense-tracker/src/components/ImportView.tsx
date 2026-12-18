import { useRef, useState } from 'react'
import { useStore } from '../store'
import {
  looksLikeDegiro,
  looksLikeRevolut,
  mapGeneric,
  mapRevolut,
  readTabularFile,
  suggestMapping,
  type ParsedCsv,
} from '../lib/csv'
import { parseDegiroStatement } from '../lib/degiro'
import { looksLikeRevolutTrading, parseRevolutTrading } from '../lib/revolutTrading'
import { looksLikeMediolanum, parseMediolanum, statedBalance } from '../lib/mediolanum'
import { looksLikeEtoro, parseEtoro } from '../lib/etoro'
import type { ColumnMapping, Transaction } from '../types'
import { Button, Card, Notice, inputCls } from './ui'
import { ManualEntry } from './ManualEntry'
import { formatCurrency, formatDate } from '../lib/format'

type Stage =
  | { kind: 'idle' }
  | { kind: 'mapping'; parsed: ParsedCsv; mapping: ColumnMapping; fileName: string }
  | { kind: 'done'; added: number; skipped: number; target?: 'investments' }

export function ImportView() {
  const addTransactions = useStore((s) => s.addTransactions)
  const addInvestmentEvents = useStore((s) => s.addInvestmentEvents)
  const setAccountBalance = useStore((s) => s.setAccountBalance)
  const inputRef = useRef<HTMLInputElement>(null)
  const [stage, setStage] = useState<Stage>({ kind: 'idle' })
  const [error, setError] = useState<string | null>(null)
  const [preview, setPreview] = useState<Transaction[]>([])

  async function handleFile(file: File) {
    setError(null)
    setStage({ kind: 'idle' })
    setPreview([])
    try {
      const t = await readTabularFile(file)
      if (t.headers.length === 0 && t.aoa.length === 0 && t.rows.length === 0) {
        setError('Il file sembra vuoto o non è un formato supportato (CSV, XLS, XLSX).')
        return
      }

      // Degiro "Estratto conto" (.xls/.xlsx) — goes to the Investments section.
      if (looksLikeDegiro(t)) {
        const events = parseDegiroStatement(t)
        if (events.length === 0) {
          setError('Riconosciuto come Degiro ma non ho trovato operazioni valide.')
          return
        }
        const res = addInvestmentEvents(events)
        setStage({ kind: 'done', added: res.added, skipped: res.skipped, target: 'investments' })
        return
      }

      // eToro spreads its statement across sheets, so it is identified by
      // those rather than by a header row.
      if (looksLikeEtoro(t)) {
        const events = parseEtoro(t)
        if (events.length === 0) {
          setError('Riconosciuto come eToro ma non contiene operazioni chiuse, dividendi o costi.')
          return
        }
        const res = addInvestmentEvents(events)
        setStage({ kind: 'done', added: res.added, skipped: res.skipped, target: 'investments' })
        return
      }

      // Revolut trading statement — checked before the spending one, which it
      // does not resemble, and before the generic path that would guess.
      if (looksLikeRevolutTrading(t.headers)) {
        const events = parseRevolutTrading({ headers: t.headers, rows: t.rows })
        if (events.length === 0) {
          setError(
            'Riconosciuto come estratto investimenti Revolut, ma non contiene operazioni. ' +
              'Riesporta scegliendo un periodo che copra i tuoi acquisti.',
          )
          return
        }
        const res = addInvestmentEvents(events)
        setStage({ kind: 'done', added: res.added, skipped: res.skipped, target: 'investments' })
        return
      }

      if (looksLikeRevolut(t.headers)) {
        const txns = mapRevolut({ headers: t.headers, rows: t.rows })
        if (txns.length === 0) {
          setError('Riconosciuto come Revolut ma non ho trovato movimenti validi.')
          return
        }
        const res = addTransactions(txns)
        setStage({ kind: 'done', added: res.added, skipped: res.skipped })
        return
      }

      // Mediolanum buries its header under account details, so it must be
      // recognized here rather than left to the generic path, which would
      // treat the first line — nickname and IBAN — as the column names.
      if (looksLikeMediolanum(t)) {
        const txns = parseMediolanum(t)
        if (txns.length === 0) {
          setError('Riconosciuto come Mediolanum ma non ho trovato movimenti validi.')
          return
        }
        // The preamble states what is on the account today, which is the one
        // figure a statement gives that its rows cannot.
        const balance = statedBalance(t)
        if (balance !== undefined) setAccountBalance('Mediolanum', balance)
        const res = addTransactions(txns)
        setStage({ kind: 'done', added: res.added, skipped: res.skipped })
        return
      }

      const parsed: ParsedCsv = { headers: t.headers, rows: t.rows }
      const mapping = suggestMapping(parsed.headers)
      setStage({ kind: 'mapping', parsed, mapping, fileName: file.name })
      setPreview(mapGeneric(parsed, mapping).slice(0, 5))
    } catch (e) {
      setError(`Errore nel leggere il file: ${(e as Error).message}`)
    }
  }

  function updateMapping(patch: Partial<ColumnMapping>) {
    if (stage.kind !== 'mapping') return
    const mapping = { ...stage.mapping, ...patch }
    setStage({ ...stage, mapping })
    setPreview(mapGeneric(stage.parsed, mapping).slice(0, 5))
  }

  function confirmGeneric() {
    if (stage.kind !== 'mapping') return
    const txns = mapGeneric(stage.parsed, stage.mapping)
    if (txns.length === 0) {
      setError('Nessun movimento valido con questa mappatura. Controlla le colonne selezionate.')
      return
    }
    const res = addTransactions(txns)
    setStage({ kind: 'done', added: res.added, skipped: res.skipped })
    setPreview([])
  }

  return (
    <div className="space-y-6">
      <Card className="p-5">
        <h2 className="card-title">Importa estratto conto</h2>
        <p className="mb-4 mt-1 text-sm text-muted">
          Carica un file <strong className="text-fg">CSV</strong> o{' '}
          <strong className="text-fg">Excel</strong> (.xls/.xlsx). I file{' '}
          <strong className="text-fg">Revolut</strong> (spese e investimenti),{' '}
          <strong className="text-fg">Degiro</strong>,{' '}
          <strong className="text-fg">eToro</strong> e{' '}
          <strong className="text-fg">Mediolanum</strong> vengono riconosciuti
          automaticamente;
          per le altre banche potrai confermare le colonne. I dati restano sul tuo
          dispositivo.
        </p>

        <div
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault()
            const file = e.dataTransfer.files?.[0]
            if (file) handleFile(file)
          }}
          className="flex flex-col items-center justify-center gap-3 rounded-lg border border-dashed border-line bg-surface2/50 px-6 py-12 text-center"
        >
          <span className="text-2xl text-muted">↓</span>
          <p className="text-sm text-muted">Trascina qui il file (CSV, XLS, XLSX), oppure</p>
          <Button onClick={() => inputRef.current?.click()}>Scegli file</Button>
          <input
            ref={inputRef}
            type="file"
            accept=".csv,.xls,.xlsx,text/csv,application/vnd.ms-excel,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0]
              if (file) handleFile(file)
              e.target.value = ''
            }}
          />
        </div>

        {error && <Notice tone="error" className="mt-4">{error}</Notice>}
        {stage.kind === 'done' && (
          <Notice tone="success" className="mt-4">
            {stage.target === 'investments'
              ? `Estratto broker importato: ${stage.added} operazioni`
              : `Importati ${stage.added} movimenti`}
            {stage.skipped > 0 && ` (${stage.skipped} duplicati saltati)`}.
            {stage.target === 'investments' &&
              ' Trovi il guadagno effettivo nella sezione Investimenti.'}
          </Notice>
        )}
      </Card>

      {stage.kind === 'mapping' && (
        <Card className="p-5">
          <h3 className="card-title">Mappa le colonne — {stage.fileName}</h3>
          <p className="mb-4 mt-1 text-sm text-muted">
            Non è un file Revolut. Indica quali colonne corrispondono ai campi. Usa{' '}
            <em>Importo</em> se hai un'unica colonna con segno, oppure <em>Uscite/Entrate</em>{' '}
            se sono separate.
          </p>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <MapSelect label="Data" headers={stage.parsed.headers} value={stage.mapping.date} onChange={(v) => updateMapping({ date: v })} />
            <MapSelect label="Descrizione" headers={stage.parsed.headers} value={stage.mapping.description} onChange={(v) => updateMapping({ description: v })} />
            <MapSelect label="Importo (con segno)" headers={stage.parsed.headers} value={stage.mapping.amount ?? ''} optional onChange={(v) => updateMapping({ amount: v || undefined })} />
            <MapSelect label="Valuta" headers={stage.parsed.headers} value={stage.mapping.currency ?? ''} optional onChange={(v) => updateMapping({ currency: v || undefined })} />
            <MapSelect label="Uscite" headers={stage.parsed.headers} value={stage.mapping.debit ?? ''} optional onChange={(v) => updateMapping({ debit: v || undefined })} />
            <MapSelect label="Entrate" headers={stage.parsed.headers} value={stage.mapping.credit ?? ''} optional onChange={(v) => updateMapping({ credit: v || undefined })} />
          </div>

          {preview.length > 0 && (
            <div className="mt-4">
              <p className="section-label mb-2">Anteprima</p>
              <div className="divide-y divide-line rounded-md border border-line">
                {preview.map((t) => (
                  <div key={t.id} className="flex items-center justify-between px-3 py-2 text-sm">
                    <span className="text-faint tnum">{formatDate(t.date)}</span>
                    <span className="mx-3 flex-1 truncate">{t.description}</span>
                    <span className={`tnum ${t.amount < 0 ? 'text-fg' : 'text-positive'}`}>
                      {formatCurrency(t.amount, t.currency)}
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="mt-4 flex gap-2">
            <Button onClick={confirmGeneric}>Importa</Button>
            <Button variant="secondary" onClick={() => setStage({ kind: 'idle' })}>
              Annulla
            </Button>
          </div>
        </Card>
      )}

      <ManualEntry />
    </div>
  )
}

function MapSelect({
  label,
  headers,
  value,
  onChange,
  optional,
}: {
  label: string
  headers: string[]
  value: string
  onChange: (v: string) => void
  optional?: boolean
}) {
  return (
    <label className="flex flex-col gap-1 text-sm">
      <span className="text-muted">{label}</span>
      <select value={value} onChange={(e) => onChange(e.target.value)} className={`${inputCls} w-full`}>
        {optional && <option value="">— nessuna —</option>}
        {headers.map((h) => (
          <option key={h} value={h}>
            {h}
          </option>
        ))}
      </select>
    </label>
  )
}
