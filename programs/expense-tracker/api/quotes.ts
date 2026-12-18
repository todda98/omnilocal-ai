/**
 * Market quotes for the holdings in a portfolio.
 *
 * Takes the ISINs (and names) of positions parsed out of a broker statement
 * and returns the current price per share converted to EUR.
 *
 * This runs server-side rather than in the browser because Yahoo sends no
 * CORS headers, so a direct fetch from the page is blocked. It lives on
 * Vercel next to the app — rather than on Supabase — so quotes keep working
 * for visitors who never log in, and don't go down when the database is idle.
 *
 * Yahoo's finance API is public but undocumented, so every field is treated
 * as optional and failures are soft: a holding we cannot price comes back in
 * `unresolved` and the UI says so, instead of a zero silently erasing value
 * from the portfolio.
 */

export const config = { runtime: 'edge' }

const YAHOO = 'https://query2.finance.yahoo.com'
const UA = 'Mozilla/5.0 (compatible; ExpenseTracker/1.0)'

/**
 * A few venues quote in minor units — London in pence, Johannesburg in cents.
 * These aren't ISO 4217 codes, and taken at face value they overstate a
 * holding by 100x.
 */
const MINOR_UNITS: Record<string, [string, number]> = {
  GBp: ['GBP', 0.01],
  ZAc: ['ZAR', 0.01],
  ILA: ['ILS', 0.01],
}

interface Ask {
  /** Caller's own id for the holding, echoed back so results can be re-paired. */
  key?: string
  isin?: string
  name?: string
  /** Exchange ticker, when the source statement gives one. Used as-is. */
  symbol?: string
}

export interface Quote {
  key: string
  isin: string
  symbol: string
  name: string
  exchange: string
  /** Price per share in its native currency, already converted out of minor units. */
  price: number
  currency: string
  /** Price per share in EUR. */
  priceEur: number
  /**
   * Which lookup found this listing. A name match is a guess — two companies
   * can share a trading name — so the UI flags it for the user to confirm
   * rather than presenting it with the same confidence as an ISIN match.
   */
  matchedBy: 'isin' | 'name' | 'symbol'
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

/** Resolve an ISIN — or, failing that, a product name — to a Yahoo symbol. */
async function resolveSymbol(
  query: string,
): Promise<{ symbol: string; name: string; exchange: string } | null> {
  const data = await yahoo(
    `/v1/finance/search?q=${encodeURIComponent(query)}&quotesCount=8&newsCount=0`,
  )
  const candidates: any[] = Array.isArray(data?.quotes) ? data.quotes : []
  const usable = candidates.filter((q) => q?.symbol && q?.isYahooFinance !== false)
  if (usable.length === 0) return null
  // Results come best-scored first, but mutual-fund mirrors of a listing can
  // outrank the tradable line — prefer a share or ETF when one is present.
  const best = usable.find((q) => q.quoteType === 'EQUITY' || q.quoteType === 'ETF') ?? usable[0]
  return {
    symbol: String(best.symbol),
    name: String(best.longname ?? best.shortname ?? ''),
    exchange: String(best.exchDisp ?? best.exchange ?? ''),
  }
}

async function fetchPrice(symbol: string): Promise<{ price: number; currency: string } | null> {
  const data = await yahoo(`/v8/finance/chart/${encodeURIComponent(symbol)}?range=1d&interval=1d`)
  const meta = data?.chart?.result?.[0]?.meta
  const raw = meta?.regularMarketPrice ?? meta?.previousClose
  if (typeof raw !== 'number' || !Number.isFinite(raw)) return null

  let price = raw
  let currency = String(meta?.currency ?? 'EUR').trim()
  const minor = MINOR_UNITS[currency]
  if (minor) {
    currency = minor[0]
    price *= minor[1]
  }
  return { price, currency: currency.toUpperCase() }
}

/** What one unit of `currency` is worth in EUR. */
async function eurRate(currency: string, cache: Map<string, number | null>): Promise<number | null> {
  if (currency === 'EUR') return 1
  const cached = cache.get(currency)
  if (cached !== undefined) return cached
  // EURUSD=X quotes USD per 1 EUR, so a USD price is divided by it.
  const data = await yahoo(`/v8/finance/chart/EUR${currency}=X?range=1d&interval=1d`)
  const perEur = data?.chart?.result?.[0]?.meta?.regularMarketPrice
  const rate = typeof perEur === 'number' && perEur > 0 ? 1 / perEur : null
  cache.set(currency, rate)
  return rate
}

export async function handleQuotes(asks: Ask[]): Promise<{
  quotes: Quote[]
  unresolved: string[]
  fetchedAt: string
}> {
  const fxCache = new Map<string, number | null>()
  const quotes: Quote[] = []
  const unresolved: string[] = []

  // Sequential on purpose: Yahoo rate-limits bursts, and a portfolio is a
  // handful of holdings rather than thousands.
  for (const ask of asks) {
    const isin = String(ask?.isin ?? '').trim()
    const name = String(ask?.name ?? '').trim()
    const ticker = String(ask?.symbol ?? '').trim()
    const query = isin || ticker || name
    if (!query) continue
    const key = String(ask?.key ?? '').trim() || query

    // A ticker from the statement is already the listing's identifier, so it
    // is used directly — no search, and no doubt about which company it is.
    let matchedBy: 'isin' | 'name' | 'symbol' = isin ? 'isin' : ticker ? 'symbol' : 'name'
    let found = ticker
      ? { symbol: ticker, name: name || ticker, exchange: '' }
      : await resolveSymbol(query)
    if (!found && isin && name) {
      found = await resolveSymbol(name)
      matchedBy = 'name'
    }
    const priced = found ? await fetchPrice(found.symbol) : null
    const rate = priced ? await eurRate(priced.currency, fxCache) : null

    if (!found || !priced || rate === null) {
      unresolved.push(key)
      continue
    }
    quotes.push({
      key,
      isin: isin || found.symbol,
      symbol: found.symbol,
      name: found.name || name,
      exchange: found.exchange,
      price: priced.price,
      currency: priced.currency,
      priceEur: priced.price * rate,
      matchedBy,
    })
  }

  return { quotes, unresolved, fetchedAt: new Date().toISOString() }
}

export default async function handler(req: Request): Promise<Response> {
  const json = (body: unknown, status = 200) =>
    new Response(JSON.stringify(body), {
      status,
      headers: { 'Content-Type': 'application/json', 'Cache-Control': 'no-store' },
    })

  if (req.method !== 'POST') return json({ error: 'POST required' }, 405)

  let asks: Ask[] = []
  try {
    const body = await req.json()
    // Cap the batch so a malformed client can't turn one request into hundreds
    // of upstream calls.
    asks = Array.isArray(body?.positions) ? body.positions.slice(0, 50) : []
  } catch {
    return json({ error: 'invalid JSON body' }, 400)
  }

  return json(await handleQuotes(asks))
}
