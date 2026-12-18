import type { InvestmentEvent, Quote } from '../types'
import type { Tabular } from './csv'
import { newId } from './csv'
import { parseAmount, parseDate } from './parseAmount'

/**
 * Parse a Degiro "Estratto conto" into normalized investment events.
 *
 * The statement mixes trade legs in foreign currency with their EUR FX
 * conversions. We keep EUR flows only (so everything reconciles in EUR):
 *  - trades settled directly in EUR carry their own amount;
 *  - trades in USD carry amount 0 — their EUR value arrives via the
 *    product-attributed "Credito FX" / "Prelievo FX" rows;
 *  - product-less FX rows are dividend/cash conversions (kept, no product);
 *  - internal cash sweeps between Degiro and flatex are skipped.
 */
export function parseDegiroStatement(t: Tabular): InvestmentEvent[] {
  const header = (t.aoa[0] ?? []).map((x) => String(x).trim().toLowerCase())
  const idx = (...names: string[]) => {
    for (const n of names) {
      const i = header.indexOf(n)
      if (i !== -1) return i
    }
    for (const n of names) {
      const i = header.findIndex((h) => h.includes(n))
      if (i !== -1) return i
    }
    return -1
  }
  const iDate = idx('data')
  const iProd = idx('prodotto')
  const iIsin = idx('isin')
  const iDesc = idx('descrizione')
  const iVarCur = idx('variazioni', 'variazione', 'mutazione')
  const iVarAmt = iVarCur >= 0 ? iVarCur + 1 : -1
  if (iDate < 0 || iDesc < 0 || iVarCur < 0) return []

  const out: InvestmentEvent[] = []

  for (const row of t.aoa.slice(1)) {
    const date = parseDate(String(row[iDate] ?? ''))
    if (!date) continue

    const desc = String(row[iDesc] ?? '').trim()
    const descL = desc.toLowerCase()
    const product = iProd >= 0 ? String(row[iProd] ?? '').trim() : ''
    const isin = iIsin >= 0 ? String(row[iIsin] ?? '').trim() : ''
    const currency = String(row[iVarCur] ?? '').trim().toUpperCase()
    const amount = parseAmount(row[iVarAmt] as string | number)
    const eur = currency === 'EUR' && Number.isFinite(amount) ? amount : 0

    const push = (
      type: InvestmentEvent['type'],
      quantity = 0,
      amountEur = eur,
    ) =>
      out.push({
        id: newId(),
        broker: 'degiro',
        date,
        type,
        product,
        isin,
        quantity,
        amountEur,
        description: desc,
      })

    // Trades — quantity comes from the description ("Acquisto 37 …" / "Vendita 39 …").
    const buy = descL.match(/^acquisto\s+(\d+)/)
    const sell = descL.match(/^vendita\s+(\d+)/)
    if (buy) {
      push('buy', Number(buy[1]))
      continue
    }
    if (sell) {
      push('sell', -Number(sell[1]))
      continue
    }

    // FX conversion legs: keep EUR side only (both product-attributed and not).
    if (descL.startsWith('credito fx') || descL.startsWith('prelievo fx') || descL.startsWith('addebito fx')) {
      if (currency === 'EUR' && eur !== 0) push('fx')
      continue
    }

    if (descL.includes('costi di transazione') || descL.includes('commissione') || descL.includes('connessione')) {
      if (eur !== 0) push('fee')
      continue
    }

    if (descL.startsWith('interesse') || descL.includes('interessi') || descL.includes('interest')) {
      if (eur !== 0) push('interest')
      continue
    }

    if (descL.startsWith('dividendo') || descL.includes('ritenuta')) {
      // EUR dividends land here directly; USD ones arrive via product-less FX.
      if (currency === 'EUR' && eur !== 0) push('dividend')
      continue
    }

    if (descL.includes('deposito') || descL.includes('versamento')) {
      if (eur > 0) push('deposit')
      continue
    }
    if (descL.includes('prelievo flatex') || descL.includes('withdrawal')) {
      if (eur < 0) push('withdrawal')
      continue
    }

    // Internal flatex/Degiro cash sweeps and anything else: skip.
  }

  return out
}

// ── Portfolio analytics ──────────────────────────────────────────────────────

export interface Position {
  key: string
  product: string
  isin: string
  /** Exchange ticker, when the statement provided one instead of an ISIN. */
  symbol?: string
  /** Brokers this holding was traded through. */
  brokers: string[]
  qty: number
  /** Net EUR flow of all trade/FX/fee events attributed to this product. */
  eurFlow: number
  fees: number
  closed: boolean
  /** Realized P&L for closed positions (EUR, fees included). */
  realized: number
  /** Capital currently invested for open positions (EUR, at cost). */
  invested: number
  /** Average cost per share (EUR), for open positions. */
  avgCost: number
  /** Live price for this holding, when one could be resolved. */
  quote?: Quote
  /** qty x current price (EUR). Undefined when unpriced. */
  marketValue?: number
  /**
   * marketValue - invested. For a holding that was never partly sold this is
   * the unrealized gain. Where some units were already sold, `invested` is net
   * of those proceeds, so this reads as the total return on the position.
   */
  unrealized?: number
}

export interface PortfolioSummary {
  realized: number
  dividends: number
  fees: number
  interest: number
  deposits: number
  withdrawals: number
  openInvested: number
  positions: Position[]
  /** realized + dividends + interest − account costs: what you actually earned. */
  totalEarned: number

  /** Current worth of the open positions we could price (EUR). */
  openMarketValue: number
  /** Paper gain/loss on the priced open positions (EUR). */
  unrealized: number
  /** totalEarned + unrealized: banked money plus what the holdings are worth now. */
  totalReal: number
  /** True once at least one open position carries a live price. */
  hasQuotes: boolean
  /** Open positions still missing a price — totalReal is incomplete while non-empty. */
  unpricedPositions: Position[]
}

export function computePortfolio(
  events: InvestmentEvent[],
  quotes: Record<string, Quote> = {},
): PortfolioSummary {
  const byKey = new Map<string, Position>()
  /** Cash-affecting events per position per day, oldest first. */
  const ledger = new Map<string, Map<string, { qty: number; eur: number }>>()

  const keyOf = (e: InvestmentEvent) => e.isin || e.product

  for (const e of events) {
    const key = keyOf(e)
    if (!key) continue
    // 'split' carries quantity at zero cost; the rest move cash, shares, or both.
    if (!['buy', 'sell', 'fx', 'fee', 'split'].includes(e.type)) continue

    let p = byKey.get(key)
    if (!p) {
      p = {
        key,
        product: e.product || key,
        isin: e.isin,
        symbol: e.symbol,
        brokers: [],
        qty: 0,
        eurFlow: 0,
        fees: 0,
        closed: false,
        realized: 0,
        invested: 0,
        avgCost: 0,
      }
      byKey.set(key, p)
      ledger.set(key, new Map())
    }
    if (e.product && p.product === p.key) p.product = e.product
    if (e.symbol && !p.symbol) p.symbol = e.symbol
    if (e.broker && !p.brokers.includes(e.broker)) p.brokers.push(e.broker)
    p.eurFlow += e.amountEur
    if (e.type === 'fee') p.fees += e.amountEur

    // A foreign-currency trade books its shares on one row and its euro cost on
    // separate FX rows the same day, so the day — not the row — is the unit
    // that pairs quantity with what it actually cost.
    const days = ledger.get(key) as Map<string, { qty: number; eur: number }>
    const day = days.get(e.date) ?? { qty: 0, eur: 0 }
    day.qty += e.quantity
    day.eur += e.amountEur
    days.set(e.date, day)
  }

  // Fractional-share brokers leave rounding dust behind when a position is
  // fully sold, so "no shares left" has to be a tolerance, not an equality.
  const isFlat = (qty: number) => Math.abs(qty) < 1e-6

  for (const [key, p] of byKey) {
    const days = [...(ledger.get(key) ?? new Map()).entries()].sort(([a], [b]) =>
      a.localeCompare(b),
    )
    // Weighted-average cost: each sale releases its share of the cost pool and
    // books the difference as realized. Netting cash flows instead would let
    // the proceeds of shares already sold masquerade as a discount on the ones
    // still held — a position bought at 42 EUR and partly sold looked like it
    // had cost 6.
    let shares = 0
    let costBasis = 0
    let realized = 0
    for (const [, day] of days) {
      if (day.qty > 0) {
        shares += day.qty
        costBasis += -day.eur
      } else if (day.qty < 0) {
        const sold = -day.qty
        const costOfSold = shares > 0 ? costBasis * Math.min(sold / shares, 1) : 0
        realized += day.eur - costOfSold
        costBasis -= costOfSold
        shares -= sold
      } else if (shares > 0) {
        // Cash with no share movement (a fee, say) adds to what the holding cost.
        costBasis += -day.eur
      } else {
        realized += day.eur
      }
    }

    p.qty = shares
    p.realized = realized
    p.closed = isFlat(shares)
    if (!p.closed) {
      p.invested = costBasis
      p.avgCost = costBasis / shares
    }
  }

  let realized = 0
  let openInvested = 0
  const positions = [...byKey.values()].filter((p) => !isFlat(p.qty) || p.eurFlow !== 0)
  for (const p of positions) {
    realized += p.realized
    if (p.closed) continue
    openInvested += p.invested

    const quote = quotes[p.key]
    if (quote && Number.isFinite(quote.priceEur)) {
      p.quote = quote
      p.marketValue = p.qty * quote.priceEur
      p.unrealized = p.marketValue - p.invested
    }
  }
  positions.sort((a, b) => Number(a.closed) - Number(b.closed) || Math.abs(b.eurFlow) - Math.abs(a.eurFlow))

  let dividends = 0
  let fees = 0
  let interest = 0
  let deposits = 0
  let withdrawals = 0
  for (const e of events) {
    const attributed = Boolean(e.isin || e.product)
    if (e.type === 'dividend') dividends += e.amountEur
    else if (e.type === 'fx' && !attributed) dividends += e.amountEur // USD dividend conversions
    else if (e.type === 'fee' && !attributed) fees += e.amountEur
    else if (e.type === 'interest') interest += e.amountEur
    else if (e.type === 'deposit') deposits += e.amountEur
    else if (e.type === 'withdrawal') withdrawals += e.amountEur
  }

  const openPositions = positions.filter((p) => !p.closed)
  const priced = openPositions.filter((p) => p.marketValue !== undefined)
  const openMarketValue = priced.reduce((acc, p) => acc + (p.marketValue ?? 0), 0)
  const unrealized = priced.reduce((acc, p) => acc + (p.unrealized ?? 0), 0)
  // Account-level costs (custody, connection) are not attributable to any one
  // holding, so they never entered a cost basis — they come off here instead.
  const totalEarned = realized + dividends + interest + fees

  return {
    realized,
    dividends,
    fees,
    interest,
    deposits,
    withdrawals,
    openInvested,
    positions,
    totalEarned,
    openMarketValue,
    unrealized,
    totalReal: totalEarned + unrealized,
    hasQuotes: priced.length > 0,
    unpricedPositions: openPositions.filter((p) => p.marketValue === undefined),
  }
}
