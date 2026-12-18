import Papa from 'papaparse'
import * as XLSX from 'xlsx'
import type { ColumnMapping, Transaction } from '../types'
import { parseAmount, parseDate } from './parseAmount'
import { TRANSFER_ID, UNCATEGORIZED_ID } from './categories'

export interface ParsedCsv {
  headers: string[]
  rows: Record<string, string>[]
}

/** A tabular file normalized for both object-based and positional access. */
export interface Tabular {
  headers: string[]
  /** Object rows keyed by header (used by Revolut/generic mappers). */
  rows: Record<string, string>[]
  /** Array-of-arrays including the header row (used by positional parsers). */
  aoa: (string | number)[][]
  /** Sheet names (xlsx only). */
  sheetNames: string[]
  /** Every sheet as an array-of-arrays, keyed by name. Empty for CSVs. */
  sheets: Record<string, (string | number)[][]>
}

/** Read a CSV or Excel (.xls/.xlsx) file into a normalized tabular shape. */
export async function readTabularFile(file: File): Promise<Tabular> {
  const name = file.name.toLowerCase()
  if (name.endsWith('.xls') || name.endsWith('.xlsx')) {
    const buf = await file.arrayBuffer()
    const wb = XLSX.read(buf, { type: 'array', cellDates: true })
    const ws = wb.Sheets[wb.SheetNames[0]]
    const aoa = (XLSX.utils.sheet_to_json(ws, { header: 1, defval: '', raw: true }) as unknown[][]).map(
      (r) => r.map((c) => (c == null ? '' : (c as string | number))),
    )
    const rows = XLSX.utils.sheet_to_json(ws, { defval: '' }) as Record<string, string>[]
    const headers = (aoa[0] ?? []).map((h) => String(h))
    // Some statements spread their data across sheets rather than rows —
    // eToro keeps closed positions, activity and dividends in separate tabs —
    // so every sheet is exposed, not just the first.
    const sheets: Record<string, (string | number)[][]> = {}
    for (const name of wb.SheetNames) {
      sheets[name] = (
        XLSX.utils.sheet_to_json(wb.Sheets[name], { header: 1, defval: '', raw: true }) as unknown[][]
      ).map((r) => r.map((c) => (c == null ? '' : (c as string | number))))
    }
    return { headers, rows, aoa, sheetNames: wb.SheetNames, sheets }
  }
  // CSVs are read positionally first. Degiro's export has two amount columns
  // with blank headers ("Variazioni,,Saldo,,"), which collapse into one another
  // when rows are keyed by header name — so the array-of-arrays is built from
  // the raw parse and the keyed rows are derived from it, not the reverse.
  const aoa = await parseCsvRows(file)
  const headers = (aoa[0] ?? []).map((h) => String(h).trim())
  const rows = aoa.slice(1).map((cells) => {
    const row: Record<string, string> = {}
    headers.forEach((h, i) => {
      if (h) row[h] = String(cells[i] ?? '')
    })
    return row
  })
  return { headers, rows, aoa, sheetNames: [], sheets: {} }
}

/** Parse a CSV positionally, so blank or repeated headers cannot collide. */
function parseCsvRows(file: File): Promise<string[][]> {
  return new Promise((resolve, reject) => {
    Papa.parse<string[]>(file, {
      header: false,
      skipEmptyLines: 'greedy',
      complete: (res) => resolve(res.data),
      error: (err) => reject(err),
    })
  })
}

/** Parse a CSV File into headers + row objects using PapaParse. */
export function parseCsvFile(file: File): Promise<ParsedCsv> {
  return new Promise((resolve, reject) => {
    Papa.parse<Record<string, string>>(file, {
      header: true,
      skipEmptyLines: 'greedy',
      transformHeader: (h) => h.trim(),
      complete: (res) => {
        const headers = res.meta.fields ?? []
        resolve({ headers, rows: res.data })
      },
      error: (err) => reject(err),
    })
  })
}

function newId(): string {
  return (
    Date.now().toString(36) + Math.random().toString(36).slice(2, 10)
  )
}

/** A finite number, or undefined — so unparsable cells stay absent, not NaN. */
function orUndefined(n: number): number | undefined {
  return Number.isFinite(n) ? n : undefined
}

/** Find the first header whose lowercase name includes one of the candidates. */
function findHeader(headers: string[], candidates: string[]): string | undefined {
  const lower = headers.map((h) => h.toLowerCase())
  for (const cand of candidates) {
    const idx = lower.findIndex((h) => h.includes(cand))
    if (idx !== -1) return headers[idx]
  }
  return undefined
}

/**
 * Heuristic: does this CSV look like a Revolut export?
 *
 * Revolut localizes the statement to the account's language, so an Italian
 * account exports "Data di completamento" where an English one exports
 * "Completed Date". Matching only the English names sent Italian files down
 * the generic-CSV path, where the columns had to be guessed.
 */
export function looksLikeRevolut(headers: string[]): boolean {
  const lower = headers.map((h) => h.toLowerCase().trim())
  const some = (...names: string[]) => names.some((n) => lower.some((h) => h.includes(n)))
  const hasDate = some('started date', 'completed date', 'data di inizio', 'data di completamento')
  const hasKind = some('product', 'prodotto') || lower.includes('type') || lower.includes('tipo')
  return hasDate && hasKind
}

/** Map Revolut rows into normalized transactions. */
export function mapRevolut(parsed: ParsedCsv): Transaction[] {
  const { headers, rows } = parsed
  // Each list is ordered by preference, English first then Italian. The
  // settlement date is preferred over the initiation date so a purchase lands
  // on the day the money actually moved.
  const dateH = findHeader(headers, [
    'completed date', 'data di completamento', 'started date', 'data di inizio', 'date',
  ])
  const descH = findHeader(headers, ['description', 'descrizione'])
  const amountH = findHeader(headers, ['amount', 'importo'])
  const feeH = findHeader(headers, ['fee', 'costo'])
  const currencyH = findHeader(headers, ['currency', 'valuta'])
  const stateH = findHeader(headers, ['state', 'stato'])
  const typeH = findHeader(headers, ['type', 'tipo'])
  const startedH = findHeader(headers, ['started date', 'data di inizio'])
  const balanceH = findHeader(headers, ['balance', 'saldo'])

  // Row kinds Revolut uses for money that only moves between the user's own
  // balances: a card top-up funded from another bank, or a currency exchange.
  const isSelfMoveType = (kind: string) =>
    /ricarica|top-?up|cambio|exchange/i.test(kind)

  // Pot transfers ("move 12 EUR into Vestiti") are written as two mirrored
  // rows — one leaving the current account, one entering the savings product,
  // same wording and same timestamp. Neither side is spending, but nothing in
  // a single row says so: the pairing is the only reliable signal, and it
  // works whatever language the statement is in.
  const describe = (row: Record<string, string>) =>
    (descH ? row[descH] : '')?.trim() || 'Movimento Revolut'
  const pairKey = (row: Record<string, string>) =>
    `${describe(row)}|${(startedH ? row[startedH] : '')?.trim() ?? ''}`

  const mirrored = new Set<string>()
  if (startedH) {
    const groups = new Map<string, number[]>()
    for (const row of rows) {
      const key = pairKey(row)
      const amt = parseAmount(amountH ? row[amountH] : '')
      if (!Number.isFinite(amt)) continue
      groups.set(key, [...(groups.get(key) ?? []), amt])
    }
    for (const [key, amounts] of groups) {
      const cancels = Math.abs(amounts.reduce((a, b) => a + b, 0)) < 0.005
      const bothWays = amounts.some((a) => a > 0) && amounts.some((a) => a < 0)
      if (amounts.length >= 2 && cancels && bothWays) mirrored.add(key)
    }
  }

  const out: Transaction[] = []
  for (const row of rows) {
    // Skip reverted / pending rows that never settled. The column keeps its
    // English name in localized exports but its values are translated, so an
    // Italian file reads COMPLETATO where an English one reads COMPLETED.
    if (stateH) {
      const state = (row[stateH] ?? '').toLowerCase().trim()
      if (state && state !== 'completed' && state !== 'completato') continue
    }

    const date = parseDate(dateH ? row[dateH] : '')
    const amount = parseAmount(amountH ? row[amountH] : '')
    if (!date || Number.isNaN(amount)) continue

    const fee = feeH ? parseAmount(row[feeH]) : 0
    const total = amount - (Number.isFinite(fee) ? Math.abs(fee) * (amount < 0 ? 1 : 0) : 0)

    const description = describe(row)
    const selfMove =
      isSelfMoveType((typeH ? row[typeH] : '') ?? '') || mirrored.has(pairKey(row))

    out.push({
      id: newId(),
      date,
      description,
      amount: total,
      currency: (currencyH ? row[currencyH] : 'EUR')?.trim() || 'EUR',
      category: selfMove ? TRANSFER_ID : UNCATEGORIZED_ID,
      // Locked so keyword auto-categorization cannot override it: the file's
      // own structure is better evidence than guessing from the wording.
      categoryLocked: selfMove || undefined,
      source: 'revolut',
      account: 'Revolut',
      // Revolut reports the running balance per row, which is what lets a
      // net-worth curve know what was actually on the account back then.
      balance: balanceH ? orUndefined(parseAmount(row[balanceH])) : undefined,
    })
  }
  return out
}

/** Suggest a column mapping for a generic (non-Revolut) bank CSV. */
export function suggestMapping(headers: string[]): ColumnMapping {
  return {
    date: findHeader(headers, ['data', 'date', 'giorno']) ?? headers[0] ?? '',
    description:
      findHeader(headers, ['descriz', 'description', 'causale', 'dettagl', 'operazione', 'merchant']) ??
      headers[1] ?? '',
    amount: findHeader(headers, ['importo', 'amount', 'valore']),
    debit: findHeader(headers, ['dare', 'uscite', 'debit', 'addebito', 'withdrawal']),
    credit: findHeader(headers, ['avere', 'entrate', 'credit', 'accredito', 'deposit']),
    currency: findHeader(headers, ['valuta', 'currency', 'divisa']),
  }
}

/** Map a generic CSV into transactions using an explicit column mapping. */
export function mapGeneric(parsed: ParsedCsv, mapping: ColumnMapping): Transaction[] {
  const out: Transaction[] = []
  for (const row of parsed.rows) {
    const date = parseDate(row[mapping.date])
    if (!date) continue

    let amount = NaN
    if (mapping.amount && row[mapping.amount] != null && row[mapping.amount] !== '') {
      amount = parseAmount(row[mapping.amount])
    } else {
      const debit = mapping.debit ? parseAmount(row[mapping.debit]) : NaN
      const credit = mapping.credit ? parseAmount(row[mapping.credit]) : NaN
      if (Number.isFinite(debit) && debit !== 0) amount = -Math.abs(debit)
      else if (Number.isFinite(credit) && credit !== 0) amount = Math.abs(credit)
    }
    if (!Number.isFinite(amount)) continue

    out.push({
      id: newId(),
      date,
      description: (row[mapping.description] ?? '').trim() || 'Movimento',
      amount,
      currency: (mapping.currency ? row[mapping.currency] : 'EUR')?.trim() || 'EUR',
      category: UNCATEGORIZED_ID,
      source: 'generic',
    })
  }
  return out
}

/** Heuristic: does this file look like a Degiro "Estratto conto" export? */
export function looksLikeDegiro(t: Tabular): boolean {
  if (t.sheetNames.some((n) => n.toLowerCase().includes('estratto conto'))) return true
  const source = t.aoa[0] ?? t.headers
  const h = source.map((x) => String(x).toLowerCase())
  const has = (s: string) => h.some((x) => x.includes(s))
  return has('descrizione') && has('variazioni') && has('saldo') && (has('id ordine') || has('isin'))
}

export { newId }
