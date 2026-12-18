import type { InvestmentEvent } from '../types'
import type { Tabular } from './csv'
import { newId } from './csv'
import { parseAmount, parseDate } from './parseAmount'

/** Find a sheet by any of the given names, in either language. */
function sheet(t: Tabular, ...names: string[]): (string | number)[][] {
  for (const want of names) {
    const found = t.sheetNames.find((n) => n.toLowerCase().trim() === want.toLowerCase())
    if (found) return t.sheets[found] ?? []
  }
  for (const want of names) {
    const found = t.sheetNames.find((n) => n.toLowerCase().includes(want.toLowerCase()))
    if (found) return t.sheets[found] ?? []
  }
  return []
}

/** Column index whose header contains one of the candidates. */
function col(header: (string | number)[], ...names: string[]): number {
  const h = header.map((c) => String(c).toLowerCase().trim())
  for (const n of names) {
    const i = h.findIndex((x) => x.includes(n.toLowerCase()))
    if (i !== -1) return i
  }
  return -1
}

/** Heuristic: is this an eToro account statement? */
export function looksLikeEtoro(t: Tabular): boolean {
  const names = t.sheetNames.map((n) => n.toLowerCase())
  const has = (...c: string[]) => c.some((x) => names.some((n) => n.includes(x)))
  return has('posizioni chiuse', 'closed positions') && has('attività account', 'account activity')
}

/**
 * Parse an eToro account statement into normalized investment events.
 *
 * eToro is shaped unlike the other brokers. Rather than a ledger of trades to
 * derive results from, it reports the results directly — each closed position
 * with its profit already converted to euro, and account-level totals in their
 * own sheet. Those figures are used as given: recomputing them from the
 * activity rows, which are in dollars with no per-row rate, would be less
 * accurate than what the broker already worked out.
 *
 * Open positions are deliberately not imported. The statement covers a date
 * range and lists only positions opened inside it, so anything bought earlier
 * is missing — the unrealized equity in the summary is far larger than the
 * positions visible here. Importing the visible few would present a fraction
 * of the portfolio as though it were all of it.
 */
export function parseEtoro(t: Tabular): InvestmentEvent[] {
  const out: InvestmentEvent[] = []

  const push = (
    type: InvestmentEvent['type'],
    date: string,
    amountEur: number,
    product: string,
    isin = '',
    description = '',
  ) => {
    if (!date || !Number.isFinite(amountEur) || amountEur === 0) return
    out.push({
      id: newId(),
      broker: 'etoro',
      date,
      type,
      product,
      isin,
      quantity: 0,
      amountEur,
      description: description || product,
    })
  }

  // ── Closed positions: the profit eToro attributes to each one ─────────────
  const closed = sheet(t, 'Posizioni chiuse', 'Closed Positions')
  if (closed.length > 1) {
    const h = closed[0]
    const iName = col(h, 'azione', 'action')
    const iClose = col(h, 'data di chiusura', 'close date')
    const iProfit = col(h, 'profitto (eur)', 'profit (eur)')
    const iIsin = col(h, 'isin')
    const iKind = col(h, 'tipologia', 'type')
    for (const row of closed.slice(1)) {
      const name = String(row[iName] ?? '').trim()
      if (!name) continue
      // A closed position carries no shares any more, so it is booked as a
      // pure cash result rather than as a trade to be matched.
      push(
        'sell',
        parseDate(String(row[iClose] ?? '')),
        parseAmount(row[iProfit] as string | number),
        name,
        String(row[iIsin] ?? '').trim(),
        `${String(row[iKind] ?? 'Posizione').trim()} chiusa — ${name}`,
      )
    }
  }

  // ── Dividends, per instrument, already net of withholding ────────────────
  const divs = sheet(t, 'Dividendi', 'Dividends')
  if (divs.length > 1) {
    const h = divs[0]
    const iDate = col(h, 'data di pagamento', 'payment date')
    const iName = col(h, 'nome strumento', 'instrument name')
    const iNet = col(h, 'dividendo netto ricevuto (eur)', 'net dividend received (eur)')
    const iIsin = col(h, 'isin')
    for (const row of divs.slice(1)) {
      const name = String(row[iName] ?? '').trim()
      if (!name) continue
      push(
        'dividend',
        parseDate(String(row[iDate] ?? '')),
        parseAmount(row[iNet] as string | number),
        name,
        String(row[iIsin] ?? '').trim(),
        `Dividendo — ${name}`,
      )
    }
  }

  // ── Account-level costs and interest, from the financial summary ──────────
  // These belong to no single holding, and the summary states them in euro.
  const asOf = statementEnd(t)
  const fin = sheet(t, 'Riepilogo finanziario', 'Financial Summary')
  if (fin.length > 1) {
    const iEur = col(fin[0], 'in (eur)', '(eur)')
    for (const row of fin.slice(1)) {
      const label = String(row[0] ?? '').trim()
      const value = parseAmount(row[iEur] as string | number)
      if (!label || !Number.isFinite(value) || value === 0) continue
      const l = label.toLowerCase()
      // Dividends already came from their own sheet; taking them here too
      // would count the same payout twice.
      if (l.includes('dividend')) continue
      if (l.includes('commission')) push('fee', asOf, value, '', '', label)
      else if (l.includes('interess')) push('interest', asOf, value, '', '', label)
    }
  }

  return out
}

/** The statement's closing date, used to date account-level totals. */
function statementEnd(t: Tabular): string {
  const summary = sheet(t, "Riepilogo dell'Account", 'Account Summary', 'Account Details')
  for (const row of summary) {
    const label = String(row[0] ?? '').toLowerCase()
    if (label.includes('data fine') || label.includes('end date')) {
      const d = parseDate(String(row[1] ?? ''))
      if (d) return d
    }
  }
  return new Date().toISOString().slice(0, 10)
}
