import type { InvestmentEvent } from '../types'
import type { ParsedCsv } from './csv'
import { newId } from './csv'
import { parseAmount, parseDate } from './parseAmount'

/** Find the first header whose lowercase name includes one of the candidates. */
function header(headers: string[], candidates: string[]): string | undefined {
  const lower = headers.map((h) => h.toLowerCase().trim())
  for (const cand of candidates) {
    const i = lower.findIndex((h) => h.includes(cand))
    if (i !== -1) return headers[i]
  }
  return undefined
}

/**
 * Heuristic: is this a Revolut *trading* statement?
 *
 * Distinct from the spending statement, which carries Product/Type and a
 * localized date header. Revolut has shipped more than one layout for this
 * export — older files name the instrument column "Ticker", newer ones
 * "Symbol" — so both are accepted.
 */
export function looksLikeRevolutTrading(headers: string[]): boolean {
  const lower = headers.map((h) => h.toLowerCase().trim())
  const has = (...names: string[]) => names.some((n) => lower.some((h) => h.includes(n)))
  return has('ticker', 'symbol') && has('type') && has('total amount') && has('fx rate')
}

/**
 * Parse a Revolut trading statement into normalized investment events.
 *
 * Everything is reported in the trade's own currency with that day's rate in
 * an FX Rate column (units of the trade currency per euro), so each row is
 * converted at the rate it actually happened at rather than today's.
 *
 * Three row kinds need care, and getting them wrong quietly corrupts the
 * portfolio rather than failing loudly:
 *
 *  - TRANSFER rows record Revolut moving holdings between its own legal
 *    entities. They restate the entire position, so counting them as
 *    purchases doubles the holding.
 *  - POSITION CLOSURE is how a delisted or bankrupt holding ends. It carries
 *    a residual cash amount but no quantity, so the shares have to be closed
 *    out explicitly or the position stays open forever at its old cost.
 *  - STOCK SPLIT adds shares at no cost; treating it as a purchase would
 *    invent money spent that never was.
 */
export function parseRevolutTrading(parsed: ParsedCsv): InvestmentEvent[] {
  const { headers, rows } = parsed
  const hDate = header(headers, ['date'])
  const hTicker = header(headers, ['ticker', 'symbol'])
  const hType = header(headers, ['type'])
  const hQty = header(headers, ['quantity'])
  const hTotal = header(headers, ['total amount'])
  const hCurrency = header(headers, ['currency'])
  const hFx = header(headers, ['fx rate'])
  const hFees = header(headers, ['fees'])
  if (!hDate || !hType || !hTotal) return []

  const out: InvestmentEvent[] = []
  /** Running share count per ticker, so a closure can sell exactly what is held. */
  const held = new Map<string, number>()

  for (const row of rows) {
    const date = parseDate(row[hDate] ?? '')
    if (!date) continue

    const kind = (row[hType] ?? '').trim().toUpperCase()
    if (!kind) continue
    const symbol = (hTicker ? row[hTicker] : '')?.trim() ?? ''

    // Amounts carry their currency inline ("USD 50"); parseAmount keeps the
    // number. The rate is trade-currency per euro, so dividing gives euros.
    const raw = parseAmount(row[hTotal])
    const fx = hFx ? parseAmount(row[hFx]) : NaN
    const rate = Number.isFinite(fx) && fx > 0 ? fx : 1
    const currency = (hCurrency ? row[hCurrency] : 'EUR')?.trim().toUpperCase() || 'EUR'
    const amountEur = Number.isFinite(raw) ? (currency === 'EUR' ? raw : raw / rate) : 0

    const fees = hFees ? parseAmount(row[hFees]) : NaN
    const feeEur = Number.isFinite(fees) && fees !== 0 ? Math.abs(fees) / rate : 0

    const qtyRaw = hQty ? parseAmount(row[hQty]) : NaN
    const qty = Number.isFinite(qtyRaw) ? qtyRaw : 0

    const push = (type: InvestmentEvent['type'], quantity: number, eur: number) =>
      out.push({
        id: newId(),
        broker: 'revolut',
        date,
        type,
        product: symbol,
        isin: '',
        symbol: symbol || undefined,
        quantity,
        amountEur: eur,
        description: symbol ? `${kind} ${symbol}` : kind,
      })

    // Internal entity migration: a restatement of what is already held.
    if (kind.startsWith('TRANSFER')) continue

    if (kind.startsWith('BUY')) {
      held.set(symbol, (held.get(symbol) ?? 0) + qty)
      // A buy costs money; the statement reports the total as a positive number.
      push('buy', qty, -Math.abs(amountEur) - feeEur)
      continue
    }

    if (kind.startsWith('SELL')) {
      held.set(symbol, (held.get(symbol) ?? 0) - qty)
      push('sell', -qty, Math.abs(amountEur) - feeEur)
      continue
    }

    if (kind === 'STOCK SPLIT') {
      held.set(symbol, (held.get(symbol) ?? 0) + qty)
      push('split', qty, 0)
      continue
    }

    if (kind === 'POSITION CLOSURE') {
      // Close out whatever is still held, and book the residual cash as the
      // proceeds so the loss on a wiped-out holding is realized, not hidden.
      const remaining = held.get(symbol) ?? 0
      held.set(symbol, 0)
      push('sell', -remaining, amountEur)
      continue
    }

    if (kind.includes('DIVIDEND')) {
      push('dividend', 0, amountEur)
      continue
    }

    if (kind.includes('FEE')) {
      // A reversal refunds a fee, and the statement already signs it positive.
      push('fee', 0, amountEur)
      continue
    }

    if (kind.includes('TOP-UP') || kind.includes('TOP UP')) {
      push('deposit', 0, amountEur)
      continue
    }

    if (kind.includes('WITHDRAWAL')) {
      push('withdrawal', 0, amountEur)
      continue
    }

    // Anything unrecognized is left out rather than guessed at.
  }

  return out
}
