/**
 * Monthly price history for the holdings in a portfolio.
 *
 * The quotes endpoint answers "what is this worth now"; this one answers
 * "what was it worth then", which is what a net-worth curve needs. Same
 * source and same conversion approach, but a series per holding instead of a
 * single figure — and the euro conversion uses the rate of each month rather
 * than today's, so a chart does not restate history every time the euro moves.
 */

export const config = { runtime: 'edge' }

const YAHOO = 'https://query2.finance.yahoo.com'
const UA = 'Mozilla/5.0 (compatible; ExpenseTracker/1.0)'

/** Venues quoting in minor units; left raw they overstate a holding 100x. */
const MINOR_UNITS: Record<string, [string, number]> = {
  GBp: ['GBP', 0.01],
  ZAc: ['ZAR', 0.01],
  ILA: ['ILS', 0.01],
}

interface Ask {
  key?: string
  isin?: string
  name?: string
  symbol?: string
}

export interface MonthlyPrice {
  /** YYYY-MM */
  month: string
  priceEur: number
}

async function yahoo(path: string): Promise<any> {
  try {
    const res = await fetch(`${YAHOO}${path}`, { headers: { 'User-Agent': UA } })
    if (!res.ok) return null
    return await res.json()
  } catch {
    return null
  }
}

/** Resolve an ISIN or product name to a tradable symbol. */
async function resolveSymbol(query: string): Promise<string | null> {
  const data = await yahoo(
    `/v1/finance/search?q=${encodeURIComponent(query)}&quotesCount=8&newsCount=0`,
  )
  const candidates: any[] = Array.isArray(data?.quotes) ? data.quotes : []
  const usable = candidates.filter((q) => q?.symbol && q?.isYahooFinance !== false)
  if (usable.length === 0) return null
  const best = usable.find((q) => q.quoteType === 'EQUITY' || q.quoteType === 'ETF') ?? usable[0]
  return String(best.symbol)
}

const monthOf = (seconds: number) => new Date(seconds * 1000).toISOString().slice(0, 7)

/** Monthly closes for a symbol, in its own currency, oldest first. */
async function monthlyCloses(
  symbol: string,
  fromSeconds: number,
): Promise<{ currency: string; byMonth: Map<string, number> } | null> {
  const now = Math.floor(Date.now() / 1000)
  const data = await yahoo(
    `/v8/finance/chart/${encodeURIComponent(symbol)}?period1=${fromSeconds}&period2=${now}&interval=1mo`,
  )
  const result = data?.chart?.result?.[0]
  const stamps: number[] = result?.timestamp ?? []
  const closes: (number | null)[] = result?.indicators?.quote?.[0]?.close ?? []
  if (stamps.length === 0) return null

  let currency = String(result?.meta?.currency ?? 'EUR').trim()
  let scale = 1
  const minor = MINOR_UNITS[currency]
  if (minor) {
    currency = minor[0]
    scale = minor[1]
  }

  const byMonth = new Map<string, number>()
  stamps.forEach((t, i) => {
    const close = closes[i]
    if (typeof close === 'number' && Number.isFinite(close)) {
      byMonth.set(monthOf(t), close * scale)
    }
  })
  return { currency: currency.toUpperCase(), byMonth }
}

/** Monthly EUR rates for a currency: how many EUR one unit was worth. */
async function monthlyEurRates(
  currency: string,
  fromSeconds: number,
  cache: Map<string, Map<string, number> | null>,
): Promise<Map<string, number> | null> {
  if (currency === 'EUR') return null // caller treats null as "already euro"
  const cached = cache.get(currency)
  if (cached !== undefined) return cached

  const series = await monthlyCloses(`EUR${currency}=X`, fromSeconds)
  const rates = series
    ? new Map([...series.byMonth].map(([m, perEur]) => [m, perEur > 0 ? 1 / perEur : 0]))
    : null
  cache.set(currency, rates)
  return rates
}

/** Nearest known value at or before a month, so gaps do not blank the chart. */
function valueAt(series: Map<string, number>, month: string): number | undefined {
  if (series.has(month)) return series.get(month)
  let best: string | undefined
  for (const key of series.keys()) {
    if (key <= month && (best === undefined || key > best)) best = key
  }
  return best ? series.get(best) : undefined
}

export default async function handler(req: Request): Promise<Response> {
  const json = (body: unknown, status = 200) =>
    new Response(JSON.stringify(body), {
      status,
      headers: { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' },
    })

  if (req.method !== 'POST') return json({ error: 'POST required' }, 405)

  let asks: Ask[] = []
  let from = ''
  try {
    const body = await req.json()
    asks = Array.isArray(body?.positions) ? body.positions.slice(0, 50) : []
    from = typeof body?.from === 'string' ? body.from : ''
  } catch {
    return json({ error: 'invalid JSON body' }, 400)
  }

  // Default to a decade, which covers any statement anyone is likely to hold.
  const fromSeconds = /^\d{4}-\d{2}$/.test(from)
    ? Math.floor(Date.parse(`${from}-01T00:00:00Z`) / 1000)
    : Math.floor(Date.now() / 1000) - 10 * 365 * 24 * 3600

  const fxCache = new Map<string, Map<string, number> | null>()
  const series: Record<string, MonthlyPrice[]> = {}
  const unresolved: string[] = []

  for (const ask of asks) {
    const isin = String(ask?.isin ?? '').trim()
    const ticker = String(ask?.symbol ?? '').trim()
    const name = String(ask?.name ?? '').trim()
    const key = String(ask?.key ?? '').trim() || isin || ticker || name
    if (!key) continue

    const symbol = ticker || (await resolveSymbol(isin || name))
    const prices = symbol ? await monthlyCloses(symbol, fromSeconds) : null
    if (!prices || prices.byMonth.size === 0) {
      unresolved.push(key)
      continue
    }

    const rates = await monthlyEurRates(prices.currency, fromSeconds, fxCache)
    if (prices.currency !== 'EUR' && !rates) {
      unresolved.push(key)
      continue
    }

    const out: MonthlyPrice[] = []
    for (const [month, price] of [...prices.byMonth].sort(([a], [b]) => a.localeCompare(b))) {
      const rate = rates ? valueAt(rates, month) : 1
      if (rate === undefined || !Number.isFinite(rate)) continue
      out.push({ month, priceEur: price * rate })
    }
    if (out.length === 0) unresolved.push(key)
    else series[key] = out
  }

  return json({ series, unresolved, fetchedAt: new Date().toISOString() })
}
