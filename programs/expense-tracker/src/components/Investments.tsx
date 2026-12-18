import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useStore } from '../store'
import { computePortfolio, type Position } from '../lib/degiro'
import { fetchQuotes, quotesAreStale } from '../lib/quotes'
import { brokerLabel, formatCurrency, formatDate, productName } from '../lib/format'
import { Button, Card, EmptyState, Notice, PageHeader } from './ui'

export function Investments({ onGoImport }: { onGoImport: () => void }) {
  const investments = useStore((s) => s.investments)
  const quotes = useStore((s) => s.quotes)
  const quotesFetchedAt = useStore((s) => s.quotesFetchedAt)
  const setQuotes = useStore((s) => s.setQuotes)

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const summary = useMemo(() => computePortfolio(investments, quotes), [investments, quotes])
  const open = summary.positions.filter((p) => !p.closed)
  const closed = summary.positions.filter((p) => p.closed)

  const refresh = useCallback(
    async (positions: Position[]) => {
      if (positions.length === 0) return
      setLoading(true)
      setError(null)
      try {
        const res = await fetchQuotes(
          positions.map((p) => ({
            key: p.key,
            isin: p.isin,
            product: p.product,
            symbol: p.symbol,
          })),
        )
        setQuotes(res.quotes, res.unresolved, res.fetchedAt)
      } catch {
        setError('Non riesco a recuperare le quotazioni. Riprova tra poco.')
      } finally {
        setLoading(false)
      }
    },
    [setQuotes],
  )

  // Fetch on first view and whenever the cached prices have gone stale, so the
  // headline number is never quietly hours old. The ref keeps React's double
  // effect invocation in development from firing two identical requests.
  const openKeys = open.map((p) => p.key).join(',')
  const inFlight = useRef(false)
  useEffect(() => {
    if (inFlight.current || openKeys === '') return
    if (!quotesAreStale(quotesFetchedAt)) return
    inFlight.current = true
    void refresh(open).finally(() => {
      inFlight.current = false
    })
    // `open` is derived from openKeys; depending on it directly would refetch
    // on every render since the array identity changes each time.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [openKeys, quotesFetchedAt, refresh])

  if (investments.length === 0) {
    return (
      <EmptyState
        title="Nessun investimento"
        hint="Carica un estratto conto del broker — Degiro o Revolut — dalla sezione Importa: viene riconosciuto in automatico e qui vedrai quanto hai davvero guadagnato, con posizioni chiuse, dividendi e valore attuale di quelle ancora aperte."
        action={<Button onClick={onGoImport}>Importa estratto broker</Button>}
      />
    )
  }

  const headline = summary.hasQuotes ? summary.totalReal : summary.totalEarned
  const costs = summary.fees + summary.interest

  return (
    <div className="space-y-6">
      <PageHeader title="Investimenti">
        {quotesFetchedAt && !loading && (
          <span className="text-xs text-faint">
            Prezzi delle {new Date(quotesFetchedAt).toLocaleTimeString('it-IT', { hour: '2-digit', minute: '2-digit' })}
          </span>
        )}
        <Button variant="secondary" onClick={() => void refresh(open)} disabled={loading || open.length === 0}>
          {loading ? 'Aggiorno…' : 'Aggiorna prezzi'}
        </Button>
      </PageHeader>

      {/* Hero: everything the portfolio has actually produced. */}
      <div>
        <p className="text-sm text-muted">
          {summary.hasQuotes ? 'Guadagno totale reale' : 'Guadagno realizzato'}
        </p>
        <p
          className={`mt-1 text-4xl font-semibold tracking-tight tnum sm:text-5xl ${
            headline >= 0 ? 'text-positive' : 'text-negative'
          }`}
        >
          {signed(headline)}
        </p>
        {summary.hasQuotes ? (
          <p className="mt-1 text-xs text-faint">
            Già incassato {signed(summary.totalEarned)} · Sulle posizioni aperte{' '}
            {signed(summary.unrealized)}
          </p>
        ) : (
          <p className="mt-1 text-xs text-faint">
            Posizioni chiuse {signed(summary.realized)} · Dividendi {signed(summary.dividends)} ·
            Interessi e costi {signed(costs)}
          </p>
        )}

        <div className="mt-4 flex flex-wrap gap-6">
          {summary.hasQuotes && <Stat label="Valore posizioni aperte" value={summary.openMarketValue} />}
          <Stat label="Investito (a costo)" value={summary.openInvested} />
          <Stat label="Versato sul conto" value={summary.deposits} />
        </div>
      </div>

      {error && <Notice tone="error">{error}</Notice>}

      {summary.unpricedPositions.length > 0 && !loading && (
        <Notice className="!text-xs">
          Nessun prezzo trovato per {listNames(summary.unpricedPositions)}. Quelle posizioni restano
          valutate al costo d'acquisto, quindi il totale qui sopra le esclude.
        </Notice>
      )}

      {/* Open positions — the part that moves with the market. */}
      <Card className="p-5">
        <h3 className="card-title mb-3">Posizioni aperte</h3>
        {open.length === 0 ? (
          <p className="py-4 text-sm text-faint">Nessuna posizione aperta.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="data-table min-w-[720px]">
              <thead>
                <tr>
                  <th className="name">Titolo</th>
                  <th>Broker</th>
                  <th className="num">Quote</th>
                  <th className="num">Costo medio</th>
                  <th className="num">Prezzo</th>
                  <th className="num">Valore</th>
                  <th className="num">P&amp;L</th>
                </tr>
              </thead>
              <tbody>
                {open.map((p) => (
                  <OpenRow key={p.key} p={p} />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      {/* Closed positions — already banked, no longer moving. */}
      <Card className="p-5">
        <h3 className="card-title mb-3">Posizioni chiuse</h3>
        {closed.length === 0 ? (
          <p className="py-4 text-sm text-faint">Nessuna posizione chiusa nel periodo.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="data-table min-w-[520px]">
              <thead>
                <tr>
                  <th className="name">Titolo</th>
                  <th>Broker</th>
                  <th className="num">Commissioni</th>
                  <th className="num">Incassato</th>
                </tr>
              </thead>
              <tbody>
                {closed.map((p) => (
                  <tr key={p.key}>
                    <td className="name font-medium">{productName(p.product)}</td>
                    <td className="whitespace-nowrap text-xs text-faint">{brokerLabel(p.brokers)}</td>
                    <td className="num text-muted">{formatCurrency(Math.abs(p.fees))}</td>
                    <td className={`num font-medium ${p.realized >= 0 ? 'text-positive' : 'text-negative'}`}>
                      {signed(p.realized)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <Card className="p-5">
        <h3 className="card-title mb-3">Ultimi eventi</h3>
        <div className="overflow-x-auto">
          <table className="data-table min-w-[420px]">
            <thead>
              <tr>
                <th>Data</th>
                <th className="name">Operazione</th>
                <th className="num">Importo</th>
              </tr>
            </thead>
            <tbody>
              {investments.slice(0, 12).map((e) => (
                <tr key={e.id}>
                  <td className="text-xs text-faint tnum">{formatDate(e.date)}</td>
                  <td className="name" title={e.description}>
                    {eventLabel(e.type)}
                    {e.product && <span className="text-muted"> — {productName(e.product)}</span>}
                  </td>
                  <td
                    className={`num ${
                      e.amountEur > 0 ? 'text-positive' : e.amountEur < 0 ? 'text-muted' : 'text-faint'
                    }`}
                  >
                    {e.amountEur === 0 ? '—' : signed(e.amountEur)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  )
}

function OpenRow({ p }: { p: Position }) {
  const priced = p.marketValue !== undefined && p.unrealized !== undefined
  const pct = priced && p.invested !== 0 ? ((p.unrealized as number) / p.invested) * 100 : null

  return (
    <tr>
      <td className="name">
        <span className="font-medium">{productName(p.product)}</span>
        {p.quote?.matchedBy === 'name' && (
          <span
            className="ml-2 rounded border border-line px-1 py-0.5 text-[10px] font-normal text-faint"
            title="Trovato cercando il nome, non l'ISIN: verifica che il titolo sia quello giusto."
          >
            da verificare
          </span>
        )}
      </td>
      <td className="whitespace-nowrap text-xs text-faint">{brokerLabel(p.brokers)}</td>
      <td className="num text-muted">{formatQty(p.qty)}</td>
      <td className="num text-muted">{formatCurrency(p.avgCost)}</td>
      <td className="num text-muted">{p.quote ? formatCurrency(p.quote.priceEur) : '—'}</td>
      <td className="num font-medium">
        {formatCurrency(priced ? (p.marketValue as number) : p.invested)}
      </td>
      {priced ? (
        <td
          className={`num font-medium ${
            (p.unrealized as number) >= 0 ? 'text-positive' : 'text-negative'
          }`}
        >
          {signed(p.unrealized as number)}
          {pct !== null && <span className="ml-2 text-xs opacity-70">{formatPercent(pct)}</span>}
        </td>
      ) : (
        <td className="num text-faint">a costo</td>
      )}
    </tr>
  )
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <div>
      <p className="text-xs text-muted">{label}</p>
      <p className="mt-0.5 text-lg font-semibold tnum text-fg">{formatCurrency(Math.abs(value))}</p>
    </div>
  )
}

/**
 * Share counts, trimmed. Fractional-share brokers report eight decimals, which
 * is noise at a glance; whole holdings should still read as whole numbers.
 */
function formatQty(qty: number): string {
  const rounded = Math.round(qty * 1e6) / 1e6
  if (Number.isInteger(rounded)) return rounded.toLocaleString('it-IT')
  return rounded.toLocaleString('it-IT', { maximumFractionDigits: 4 })
}

/** Signed percentage in Italian notation (comma decimal separator). */
function formatPercent(pct: number): string {
  const n = Math.abs(pct).toLocaleString('it-IT', {
    minimumFractionDigits: 1,
    maximumFractionDigits: 1,
  })
  return `${pct >= 0 ? '+' : '−'}${n}%`
}

/** Amount with an explicit sign — the direction matters more than the digits. */
function signed(v: number): string {
  return `${v >= 0 ? '+' : '−'}${formatCurrency(Math.abs(v))}`
}

function listNames(positions: Position[]): string {
  const names = positions.map((p) => productName(p.product))
  if (names.length === 1) return names[0]
  return `${names.slice(0, -1).join(', ')} e ${names[names.length - 1]}`
}

/**
 * Tidy a product name for display, leaving exchange tickers alone.
 *
 * Degiro writes product names in caps ("LEVERAGE SHARES 4X LONG"), which read
 * better title-cased. Revolut identifies holdings by ticker instead, and those
 * are names in their own right — title-casing turns SPWRQ into "Spwrq".
 */
function eventLabel(type: string): string {
  const map: Record<string, string> = {
    buy: 'Acquisto',
    sell: 'Vendita',
    fx: 'Cambio valuta',
    fee: 'Commissione',
    dividend: 'Dividendo',
    interest: 'Interessi',
    deposit: 'Versamento',
    withdrawal: 'Prelievo',
    split: 'Frazionamento',
  }
  return map[type] ?? type
}
