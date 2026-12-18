import type { Quote } from '../types'
import { authHeaders } from './omnilocal'

export interface QuotesResult {
  quotes: Quote[]
  /** Position keys we could not find a price for. */
  unresolved: string[]
  fetchedAt: string
}

/**
 * Look up current market prices for the given holdings.
 *
 * Goes through our own `/api/quotes` endpoint rather than calling a price
 * source directly, because the browser is not allowed to fetch Yahoo (no CORS
 * headers) and because the source should be swappable without touching the UI.
 */
export async function fetchQuotes(
  positions: { key: string; isin: string; product: string; symbol?: string }[],
): Promise<QuotesResult> {
  if (positions.length === 0) return { quotes: [], unresolved: [], fetchedAt: new Date().toISOString() }

  const res = await fetch('/api/apps/expense-tracker/quotes', {
    method: 'POST',
    headers: authHeaders({ 'Content-Type': 'application/json' }),
    body: JSON.stringify({
      positions: positions.map((p) => ({
        key: p.key,
        isin: p.isin,
        name: p.product,
        symbol: p.symbol,
      })),
    }),
  })
  if (!res.ok) throw new Error(`Quotazioni non disponibili (${res.status})`)

  const data = await res.json()
  return {
    quotes: Array.isArray(data?.quotes) ? data.quotes : [],
    unresolved: Array.isArray(data?.unresolved) ? data.unresolved : [],
    fetchedAt: typeof data?.fetchedAt === 'string' ? data.fetchedAt : new Date().toISOString(),
  }
}

/** Prices go stale quickly; refetch rather than showing yesterday's number. */
export const QUOTES_TTL_MS = 15 * 60 * 1000

export function quotesAreStale(fetchedAt: string | null): boolean {
  if (!fetchedAt) return true
  const age = Date.now() - new Date(fetchedAt).getTime()
  return !Number.isFinite(age) || age > QUOTES_TTL_MS
}
