import type { MonthlyPrice } from './networth'
import { authHeaders } from './omnilocal'

export interface HistoryResult {
  series: Record<string, MonthlyPrice[]>
  /** Position keys with no usable price history. */
  unresolved: string[]
  fetchedAt: string
}

/**
 * Monthly price history for the given holdings, from the first month needed.
 *
 * Separate from the live-quote call because the two answer different
 * questions and cost different amounts of time: quotes are wanted on every
 * visit, a decade of history only when the curve is drawn.
 */
export async function fetchHistory(
  positions: { key: string; isin: string; product: string; symbol?: string }[],
  from: string,
): Promise<HistoryResult> {
  if (positions.length === 0) {
    return { series: {}, unresolved: [], fetchedAt: new Date().toISOString() }
  }
  const res = await fetch('/api/apps/expense-tracker/history', {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({
      from,
      positions: positions.map((p) => ({
        key: p.key,
        isin: p.isin,
        name: p.product,
        symbol: p.symbol,
      })),
    }),
  })
  if (!res.ok) throw new Error(`Storico non disponibile (${res.status})`)

  const data = await res.json()
  return {
    series: data?.series ?? {},
    unresolved: Array.isArray(data?.unresolved) ? data.unresolved : [],
    fetchedAt: typeof data?.fetchedAt === 'string' ? data.fetchedAt : new Date().toISOString(),
  }
}
