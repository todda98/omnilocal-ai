import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { useStore } from '../store'
import { computePortfolio } from '../lib/degiro'
import { fetchHistory } from '../lib/history'
import {
  netWorthSeries,
  portfolioReturn,
  savingsByMonth,
  valueByBroker,
  type MonthlyPrice,
} from '../lib/networth'
import { brokerName, formatCurrency, monthLabel, productName } from '../lib/format'
import { Button, Card, EmptyState, Notice, PageHeader } from './ui'
import { chartChrome, useTheme } from '../theme'

export function NetWorth({ onGoImport }: { onGoImport: () => void }) {
  const investments = useStore((s) => s.investments)
  const transactions = useStore((s) => s.transactions)
  const quotes = useStore((s) => s.quotes)
  const accountBalances = useStore((s) => s.accountBalances)
  const theme = useTheme((s) => s.theme)
  const chrome = chartChrome(theme)

  const [history, setHistory] = useState<Record<string, MonthlyPrice[]>>({})
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const summary = useMemo(() => computePortfolio(investments, quotes), [investments, quotes])
  const open = useMemo(() => summary.positions.filter((p) => !p.closed), [summary])

  const firstMonth = useMemo(() => {
    const dates = investments.map((e) => e.date).filter(Boolean).sort()
    return dates.length ? dates[0].slice(0, 7) : ''
  }, [investments])

  const load = useCallback(async () => {
    if (open.length === 0 || !firstMonth) return
    setLoading(true)
    setError(null)
    try {
      const res = await fetchHistory(
        open.map((p) => ({ key: p.key, isin: p.isin, product: p.product, symbol: p.symbol })),
        firstMonth,
      )
      setHistory(res.series)
    } catch {
      setError('Non riesco a recuperare lo storico dei prezzi. Riprova tra poco.')
    } finally {
      setLoading(false)
    }
  }, [open, firstMonth])

  // Fetched once per visit: a decade of prices for every holding is a slow
  // call, and the answer does not change within a session.
  const asked = useRef(false)
  useEffect(() => {
    if (asked.current || open.length === 0) return
    asked.current = true
    void load()
  }, [open.length, load])

  const series = useMemo(
    () => netWorthSeries(investments, transactions, history),
    [investments, transactions, history],
  )
  const savings = useMemo(() => savingsByMonth(transactions), [transactions])
  const ret = useMemo(() => portfolioReturn(investments, quotes), [investments, quotes])
  const byBroker = useMemo(() => valueByBroker(summary.positions), [summary])

  // Today's cash: a statement's own balance where there is one, otherwise the
  // figure the account stated when it was imported.
  const cashToday = useMemo(() => {
    const latest = new Map<string, { date: string; balance: number }>()
    for (const t of transactions) {
      if (typeof t.balance !== 'number' || !t.account) continue
      const seen = latest.get(t.account)
      if (!seen || t.date > seen.date) latest.set(t.account, { date: t.date, balance: t.balance })
    }
    const accounts = new Set([...Object.keys(accountBalances), ...latest.keys()])
    let total = 0
    const rows: { account: string; amount: number }[] = []
    for (const account of accounts) {
      const amount = latest.get(account)?.balance ?? accountBalances[account]
      if (typeof amount !== 'number') continue
      total += amount
      rows.push({ account, amount })
    }
    return { total, rows: rows.sort((a, b) => b.amount - a.amount) }
  }, [transactions, accountBalances])

  if (investments.length === 0 && transactions.length === 0) {
    return (
      <EmptyState
        title="Nessun dato"
        hint="Carica gli estratti conto dalla sezione Importa: con banca e broker insieme, qui vedrai il patrimonio totale e come è cresciuto nel tempo."
        action={<Button onClick={onGoImport}>Vai a Importa</Button>}
      />
    )
  }

  const total = summary.openMarketValue + cashToday.total
  const chartData = series.map((p) => ({
    month: p.month,
    Investimenti: Math.round(p.investments * 100) / 100,
    Liquidità: Math.round(p.cash * 100) / 100,
  }))
  const withSavings = savings.filter((s) => s.rate !== null)
  const avgRate =
    withSavings.length > 0
      ? withSavings.reduce((a, s) => a + (s.rate as number), 0) / withSavings.length
      : null

  return (
    <div className="space-y-6">
      <PageHeader title="Patrimonio">
        <Button variant="secondary" onClick={() => void load()} disabled={loading}>
          {loading ? 'Calcolo…' : 'Aggiorna storico'}
        </Button>
      </PageHeader>

      <div>
        <p className="text-sm text-muted">Patrimonio totale</p>
        <p className="mt-1 text-4xl font-semibold tracking-tight tnum sm:text-5xl">
          {formatCurrency(total)}
        </p>
        <p className="mt-1 text-xs text-faint">
          Investimenti {formatCurrency(summary.openMarketValue)} · Liquidità{' '}
          {formatCurrency(cashToday.total)}
        </p>
      </div>

      {error && <Notice tone="error">{error}</Notice>}

      {/* How it got here */}
      <Card className="p-5">
        <h3 className="card-title mb-1">Andamento nel tempo</h3>
        <p className="mb-3 text-xs text-faint">
          Ogni mese è valutato ai prezzi di quel mese. La liquidità compare solo dove hai
          caricato gli estratti bancari.
        </p>
        {chartData.length === 0 ? (
          <p className="py-8 text-center text-sm text-faint">
            {loading ? 'Recupero lo storico dei prezzi…' : 'Nessuno storico disponibile.'}
          </p>
        ) : (
          <div className="h-64">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={chartData} margin={{ top: 4, right: 4, bottom: 0, left: 0 }}>
                <CartesianGrid stroke={chrome.grid} vertical={false} />
                <XAxis
                  dataKey="month"
                  tickFormatter={monthLabel}
                  tick={{ fontSize: 11, fill: chrome.axis }}
                  axisLine={{ stroke: chrome.grid }}
                  tickLine={false}
                  minTickGap={28}
                />
                <YAxis
                  tick={{ fontSize: 11, fill: chrome.axis }}
                  axisLine={false}
                  tickLine={false}
                  width={64}
                  tickFormatter={(v) => `${Math.round(Number(v) / 1000)}k`}
                />
                <Tooltip
                  contentStyle={tooltipStyle(chrome)}
                  itemStyle={{ color: chrome.tooltipFg }}
                  labelFormatter={(m) => monthLabel(String(m))}
                  formatter={(v: number, name: string) => [formatCurrency(v), name]}
                />
                {/* One accent for the holdings, grey for the cash sitting
                    beside them: the shape of the curve is the message. */}
                <Area
                  type="monotone"
                  dataKey="Investimenti"
                  stackId="1"
                  stroke={chrome.series.accent}
                  strokeWidth={1.5}
                  fill={chrome.series.accent}
                  fillOpacity={0.18}
                  isAnimationActive={false}
                />
                <Area
                  type="monotone"
                  dataKey="Liquidità"
                  stackId="1"
                  stroke={chrome.series.neutral}
                  strokeWidth={1.5}
                  fill={chrome.series.neutral}
                  fillOpacity={0.18}
                  isAnimationActive={false}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        )}
      </Card>

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Return */}
        <Card className="p-5">
          <h3 className="card-title mb-3">Rendimento del portafoglio</h3>
          <div className="flex flex-wrap gap-6">
            <Stat label="Investito" value={formatCurrency(ret.invested)} />
            <Stat label="Vale oggi" value={formatCurrency(ret.value)} />
            <Stat
              label="Guadagno totale"
              value={signed(ret.gain)}
              tone={ret.gain >= 0 ? 'positive' : 'negative'}
            />
          </div>
          <div className="mt-4 flex flex-wrap gap-6">
            <Stat
              label="Rendimento"
              value={ret.percent === null ? '—' : percent(ret.percent)}
              tone={(ret.percent ?? 0) >= 0 ? 'positive' : 'negative'}
            />
            <Stat
              label="Annualizzato"
              value={ret.annualized === null ? '—' : percent(ret.annualized)}
              tone={(ret.annualized ?? 0) >= 0 ? 'positive' : 'negative'}
            />
            <Stat
              label="Storico"
              value={`${ret.years.toLocaleString('it-IT', { maximumFractionDigits: 1 })} anni`}
            />
          </div>
          <p className="mt-3 text-xs text-faint">
            Il guadagno comprende sia le posizioni ancora aperte sia quanto hai già incassato.
            L'annualizzato distribuisce il rendimento sugli anni di storico, senza tenere conto
            di quando hai versato: con contributi mensili il valore reale è più alto.
          </p>
        </Card>

        {/* Composition */}
        <Card className="p-5">
          <h3 className="card-title mb-3">Composizione</h3>
          {cashToday.rows.length > 0 && (
            <div className="mb-4">
              <p className="section-label mb-1">Liquidità</p>
              {cashToday.rows.map((r) => (
                <Row key={r.account} label={r.account} value={formatCurrency(r.amount)} />
              ))}
            </div>
          )}
          <p className="section-label mb-1">Investimenti per broker</p>
          {byBroker.length === 0 ? (
            <p className="py-2 text-sm text-faint">Nessuna posizione valorizzata.</p>
          ) : (
            byBroker.map((b) => (
              <Row
                key={b.broker}
                label={brokerName(b.broker)}
                value={formatCurrency(b.value)}
                share={summary.openMarketValue > 0 ? b.value / summary.openMarketValue : 0}
              />
            ))
          )}
        </Card>

        {/* Savings rate */}
        <Card className="p-5">
          <h3 className="card-title mb-1">Tasso di risparmio</h3>
          <p className="mb-3 text-xs text-faint">
            Quanta parte delle entrate resta ogni mese. I trasferimenti fra conti tuoi non contano.
          </p>
          {savings.length === 0 ? (
            <p className="py-2 text-sm text-faint">Servono estratti bancari per calcolarlo.</p>
          ) : (
            <>
              {avgRate !== null && (
                <div className="mb-3">
                  <Stat
                    label="Media"
                    value={percent(avgRate)}
                    tone={avgRate >= 0 ? 'positive' : 'negative'}
                  />
                </div>
              )}
              {savings.map((s) => (
                <Row
                  key={s.month}
                  label={monthLabel(s.month)}
                  value={`${signed(s.saved)}${s.rate === null ? '' : ` · ${percent(s.rate)}`}`}
                  tone={s.saved >= 0 ? 'positive' : 'negative'}
                />
              ))}
            </>
          )}
        </Card>

        {/* Best and worst */}
        <Card className="p-5">
          <h3 className="card-title mb-3">Migliori e peggiori</h3>
          <Ranked positions={summary.positions} />
        </Card>
      </div>
    </div>
  )
}

function Ranked({ positions }: { positions: ReturnType<typeof computePortfolio>['positions'] }) {
  // A holding's result is what it has produced overall: the paper gain on what
  // is still held, plus anything already banked from selling part of it.
  const scored = positions
    .map((p) => ({ name: productName(p.product), result: (p.unrealized ?? 0) + p.realized }))
    .filter((p) => Math.abs(p.result) > 0.005)
    .sort((a, b) => b.result - a.result)

  if (scored.length === 0) return <p className="py-2 text-sm text-faint">Nessun risultato ancora.</p>

  const best = scored.slice(0, 3)
  const worst = scored.slice(-3).reverse().filter((p) => !best.includes(p))

  return (
    <>
      <p className="section-label mb-1">Che hanno reso di più</p>
      {best.map((p) => (
        <Row key={p.name} label={p.name} value={signed(p.result)} tone="positive" />
      ))}
      {worst.length > 0 && (
        <>
          <p className="section-label mb-1 mt-5">Che hanno reso meno</p>
          {worst.map((p) => (
            <Row key={p.name} label={p.name} value={signed(p.result)} tone="negative" />
          ))}
        </>
      )}
    </>
  )
}

function Row({
  label,
  value,
  share,
  tone,
}: {
  label: string
  value: string
  share?: number
  tone?: 'positive' | 'negative'
}) {
  return (
    <div className="flex items-baseline justify-between gap-3 border-b border-line py-2 text-sm last:border-0">
      <span className="min-w-0 flex-1 truncate">{label}</span>
      {share !== undefined && (
        <span className="shrink-0 text-xs text-faint tnum">{Math.round(share * 100)}%</span>
      )}
      <span
        className={`shrink-0 font-medium tnum ${
          tone === 'positive' ? 'text-positive' : tone === 'negative' ? 'text-negative' : ''
        }`}
      >
        {value}
      </span>
    </div>
  )
}

function Stat({
  label,
  value,
  tone,
}: {
  label: string
  value: string
  tone?: 'positive' | 'negative'
}) {
  return (
    <div>
      <p className="text-xs text-muted">{label}</p>
      <p
        className={`mt-0.5 text-lg font-semibold tnum ${
          tone === 'positive' ? 'text-positive' : tone === 'negative' ? 'text-negative' : 'text-fg'
        }`}
      >
        {value}
      </p>
    </div>
  )
}

function signed(v: number): string {
  return `${v >= 0 ? '+' : '−'}${formatCurrency(Math.abs(v))}`
}

function percent(v: number): string {
  const n = Math.abs(v * 100).toLocaleString('it-IT', { maximumFractionDigits: 1 })
  return `${v >= 0 ? '+' : '−'}${n}%`
}

function tooltipStyle(chrome: ReturnType<typeof chartChrome>) {
  return {
    backgroundColor: chrome.tooltipBg,
    border: `1px solid ${chrome.grid}`,
    borderRadius: 4,
    color: chrome.tooltipFg,
    fontSize: 13,
    padding: '8px 12px',
  }
}
