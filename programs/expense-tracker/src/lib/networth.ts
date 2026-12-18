import type { InvestmentEvent, Quote, Transaction } from '../types'
import { computePortfolio, type Position } from './degiro'
import { monthKey } from './format'
import { TRANSFER_ID } from './categories'

export interface MonthlyPrice {
  month: string
  priceEur: number
}

export interface NetWorthPoint {
  month: string
  /** Market value of the holdings held that month, where priceable. */
  investments: number
  /** Cash on the accounts, where a statement reported it. */
  cash: number
  total: number
}

/** How many shares of each holding were held at the end of each month. */
export function holdingsByMonth(events: InvestmentEvent[]): Map<string, Map<string, number>> {
  const counted = new Set(['buy', 'sell', 'split'])
  const sorted = [...events]
    .filter((e) => counted.has(e.type) && e.quantity !== 0)
    .sort((a, b) => a.date.localeCompare(b.date))
  if (sorted.length === 0) return new Map()

  const running = new Map<string, number>()
  const months = monthsBetween(monthKey(sorted[0].date), currentMonth())
  const byMonth = new Map<string, Map<string, number>>()

  let i = 0
  for (const month of months) {
    // Apply every trade up to the end of this month, then snapshot.
    while (i < sorted.length && monthKey(sorted[i].date) <= month) {
      const e = sorted[i++]
      const key = e.isin || e.product
      if (key) running.set(key, (running.get(key) ?? 0) + e.quantity)
    }
    byMonth.set(month, new Map([...running].filter(([, q]) => Math.abs(q) > 1e-6)))
  }
  return byMonth
}

/**
 * Net worth month by month.
 *
 * Holdings are replayed from the trade history and valued at each month's own
 * price, so the curve reflects what the portfolio was actually worth then
 * rather than restating the past at today's prices. Cash comes from the
 * balances statements report per row, so it is present only for the months
 * that were imported — the gap is real and left visible rather than
 * interpolated into a line that would look like knowledge.
 */
export function netWorthSeries(
  events: InvestmentEvent[],
  transactions: Transaction[],
  history: Record<string, MonthlyPrice[]>,
): NetWorthPoint[] {
  const holdings = holdingsByMonth(events)
  if (holdings.size === 0) return []

  const priceAt = new Map<string, Map<string, number>>()
  for (const [key, series] of Object.entries(history)) {
    priceAt.set(key, new Map(series.map((p) => [p.month, p.priceEur])))
  }

  const cash = cashByMonth(transactions)

  const points: NetWorthPoint[] = []
  for (const [month, qtys] of holdings) {
    let investments = 0
    for (const [key, qty] of qtys) {
      const price = nearestAtOrBefore(priceAt.get(key), month)
      if (price !== undefined) investments += qty * price
    }
    const cashHere = cash.get(month) ?? 0
    points.push({ month, investments, cash: cashHere, total: investments + cashHere })
  }
  return points
}

/** Closing balance per month, summed across accounts that reported one. */
export function cashByMonth(transactions: Transaction[]): Map<string, number> {
  const perAccount = new Map<string, Map<string, number>>()
  const withBalance = [...transactions]
    .filter((t) => typeof t.balance === 'number' && t.account)
    .sort((a, b) => a.date.localeCompare(b.date))

  for (const t of withBalance) {
    const account = t.account as string
    const months = perAccount.get(account) ?? new Map<string, number>()
    // Later rows in the same month overwrite earlier ones, leaving the close.
    months.set(monthKey(t.date), t.balance as number)
    perAccount.set(account, months)
  }
  if (perAccount.size === 0) return new Map()

  const allMonths = new Set<string>()
  for (const months of perAccount.values()) for (const m of months.keys()) allMonths.add(m)

  const total = new Map<string, number>()
  for (const month of [...allMonths].sort()) {
    let sum = 0
    for (const months of perAccount.values()) {
      const v = nearestAtOrBefore(months, month)
      if (v !== undefined) sum += v
    }
    total.set(month, sum)
  }
  return total
}

export interface SavingsStat {
  month: string
  income: number
  expense: number
  saved: number
  /** Share of income kept, or null when nothing came in that month. */
  rate: number | null
}

/** Income, spending and what was kept, per month. Transfers excluded. */
export function savingsByMonth(transactions: Transaction[]): SavingsStat[] {
  const map = new Map<string, { income: number; expense: number }>()
  for (const t of transactions) {
    if (t.category === TRANSFER_ID) continue
    const month = monthKey(t.date)
    if (!month) continue
    const acc = map.get(month) ?? { income: 0, expense: 0 }
    if (t.amount >= 0) acc.income += t.amount
    else acc.expense += Math.abs(t.amount)
    map.set(month, acc)
  }
  return [...map.entries()]
    .sort(([a], [b]) => a.localeCompare(b))
    .map(([month, { income, expense }]) => ({
      month,
      income,
      expense,
      saved: income - expense,
      rate: income > 0 ? (income - expense) / income : null,
    }))
}

export interface PortfolioReturn {
  invested: number
  value: number
  realized: number
  /** value + realized − invested: everything the portfolio has produced. */
  gain: number
  /** Gain over capital invested. Null when nothing is invested. */
  percent: number | null
  /** Compounded yearly rate, null under a year of history. */
  annualized: number | null
  years: number
}

export function portfolioReturn(
  events: InvestmentEvent[],
  quotes: Record<string, Quote>,
): PortfolioReturn {
  const summary = computePortfolio(events, quotes)
  const invested = summary.openInvested
  const value = summary.openMarketValue
  const realized = summary.totalEarned
  const gain = value + realized - invested

  const dates = events.map((e) => e.date).filter(Boolean).sort()
  const years = dates.length
    ? (Date.now() - Date.parse(dates[0])) / (365.25 * 24 * 3600 * 1000)
    : 0
  const percent = invested > 0 ? gain / invested : null
  const annualized =
    percent !== null && years >= 1 ? Math.pow(1 + percent, 1 / years) - 1 : null

  return { invested, value, realized, gain, percent, annualized, years }
}

export interface BrokerSlice {
  broker: string
  value: number
}

/** Current holding value split by broker. */
export function valueByBroker(positions: Position[]): BrokerSlice[] {
  const map = new Map<string, number>()
  for (const p of positions) {
    if (p.closed || p.marketValue === undefined) continue
    // A holding traded through two brokers is credited to the first that
    // touched it rather than split on a guess.
    const broker = p.brokers[0] ?? 'altro'
    map.set(broker, (map.get(broker) ?? 0) + p.marketValue)
  }
  return [...map.entries()]
    .map(([broker, value]) => ({ broker, value }))
    .sort((a, b) => b.value - a.value)
}

// ── helpers ──────────────────────────────────────────────────────────────────

function currentMonth(): string {
  return new Date().toISOString().slice(0, 7)
}

function monthsBetween(from: string, to: string): string[] {
  const out: string[] = []
  if (!from || !to) return out
  let [y, m] = from.split('-').map(Number)
  const [ty, tm] = to.split('-').map(Number)
  while (y < ty || (y === ty && m <= tm)) {
    out.push(`${y}-${String(m).padStart(2, '0')}`)
    m += 1
    if (m > 12) {
      m = 1
      y += 1
    }
  }
  return out
}

/** Latest value at or before a month — prices and balances both carry gaps. */
function nearestAtOrBefore(series: Map<string, number> | undefined, month: string): number | undefined {
  if (!series) return undefined
  const exact = series.get(month)
  if (exact !== undefined) return exact
  let best: string | undefined
  for (const key of series.keys()) {
    if (key <= month && (best === undefined || key > best)) best = key
  }
  return best ? series.get(best) : undefined
}
