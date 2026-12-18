import { useMemo, useState } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { useStore } from '../store'
import {
  availableMonths,
  expenseByCategory,
  monthlyTotals,
  summarize,
} from '../lib/analytics'
import { formatCurrency, monthKey, monthLabel } from '../lib/format'
import { Button, Card, CategoryDot, EmptyState, PageHeader, inputCls } from './ui'
import { useTheme, chartChrome } from '../theme'

const OTHER_COLOR = '#71717a'
const TOP_N = 7

export function Dashboard({ onGoImport }: { onGoImport: () => void }) {
  const transactions = useStore((s) => s.transactions)
  const categories = useStore((s) => s.categories)
  const theme = useTheme((s) => s.theme)
  const chrome = chartChrome(theme)

  const catById = useMemo(() => new Map(categories.map((c) => [c.id, c])), [categories])
  const months = useMemo(() => availableMonths(transactions), [transactions])
  const [month, setMonth] = useState<string>('all')

  const filtered = useMemo(
    () => (month === 'all' ? transactions : transactions.filter((t) => monthKey(t.date) === month)),
    [transactions, month],
  )

  const summary = useMemo(() => summarize(filtered), [filtered])
  const byCategory = useMemo(() => expenseByCategory(filtered), [filtered])
  const monthly = useMemo(() => monthlyTotals(transactions), [transactions])

  if (transactions.length === 0) {
    return (
      <EmptyState
        title="Nessun dato, ancora"
        hint="Importa un estratto conto Revolut o di un'altra banca, oppure aggiungi un movimento a mano per iniziare a vedere l'andamento delle tue spese."
        action={<Button onClick={onGoImport}>Importa dati</Button>}
      />
    )
  }

  // Group all but the top N categories into "Altro".
  const grouped = (() => {
    const rows = byCategory.map((c) => ({
      name: catById.get(c.categoryId)?.name ?? c.categoryId,
      icon: catById.get(c.categoryId)?.icon ?? '•',
      value: Number(c.total.toFixed(2)),
      color: catById.get(c.categoryId)?.color ?? OTHER_COLOR,
    }))
    if (rows.length <= TOP_N + 1) return rows
    const top = rows.slice(0, TOP_N)
    const rest = rows.slice(TOP_N).reduce((s, r) => s + r.value, 0)
    return [...top, { name: 'Altro', icon: '•', value: Number(rest.toFixed(2)), color: OTHER_COLOR }]
  })()

  const barData = monthly.map((m) => ({
    name: monthLabel(m.month),
    Entrate: Number(m.income.toFixed(2)),
    Uscite: Number(m.expense.toFixed(2)),
    // What was left over. Negative months are the interesting ones, so the
    // bar is drawn rather than clipped to zero.
    Risparmio: Number((m.income - m.expense).toFixed(2)),
  }))

  // Newest first: the recent months are the ones being checked.
  const monthlyRows = [...monthly]
    .reverse()
    .map((m) => ({
      month: m.month,
      income: m.income,
      expense: m.expense,
      saved: m.income - m.expense,
      rate: m.income > 0 ? (m.income - m.expense) / m.income : null,
    }))

  const totalExpense = Math.abs(summary.expense)

  return (
    <div className="space-y-6">
      <PageHeader title="Panoramica">
        <select value={month} onChange={(e) => setMonth(e.target.value)} className={inputCls}>
          <option value="all">Tutto il periodo</option>
          {months.map((m) => (
            <option key={m} value={m}>
              {monthLabel(m)}
            </option>
          ))}
        </select>
      </PageHeader>

      {/* Hero balance */}
      <div>
        <p className="text-sm text-muted">Saldo del periodo</p>
        <p
          className={`mt-1 text-4xl font-semibold tracking-tight tnum sm:text-5xl ${
            summary.net >= 0 ? 'text-fg' : 'text-negative'
          }`}
        >
          {summary.net >= 0 ? '' : '−'}
          {formatCurrency(Math.abs(summary.net))}
        </p>
        <div className="mt-4 flex flex-wrap gap-6">
          <Stat label="Entrate" value={summary.income} tone="positive" />
          <Stat label="Uscite" value={totalExpense} tone="negative" />
          <Stat label="Movimenti" value={summary.count} tone="plain" isCount />
        </div>
      </div>

      {/* Monthly trend */}
      <Card className="p-5">
        <h3 className="card-title mb-4">Andamento mensile</h3>
        {barData.length === 0 ? (
          <p className="py-12 text-center text-sm text-faint">Nessun dato.</p>
        ) : (
          <div className="h-56">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={barData} barGap={2} margin={{ top: 4, right: 4, bottom: 0, left: 0 }}>
                <CartesianGrid stroke={chrome.grid} vertical={false} />
                <XAxis
                  dataKey="name"
                  tick={{ fontSize: 11, fill: chrome.axis }}
                  axisLine={{ stroke: chrome.grid }}
                  tickLine={false}
                />
                <YAxis
                  tick={{ fontSize: 11, fill: chrome.axis }}
                  axisLine={false}
                  tickLine={false}
                  width={52}
                />
                <Tooltip
                  cursor={{ fill: chrome.grid, opacity: 0.3 }}
                  formatter={(v: number, n) => [formatCurrency(v), n as string]}
                  contentStyle={tooltip(chrome)}
                  itemStyle={{ color: chrome.tooltipFg }}
                  labelStyle={{ color: chrome.tooltipFg }}
                />
                {/* Square bars, capped width: rounded caps on a 4px bar read as
                    decoration, and a bar wider than its label is just ink. */}
                <Bar dataKey="Entrate" fill={chrome.series.positive} maxBarSize={26} isAnimationActive={false} />
                <Bar dataKey="Uscite" fill={chrome.series.negative} maxBarSize={26} isAnimationActive={false} />
                <Bar dataKey="Risparmio" fill={chrome.series.neutral} maxBarSize={26} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}

        {monthlyRows.length > 0 && (
          <div className="mt-5 overflow-x-auto">
            <table className="data-table min-w-[420px]">
              <thead>
                <tr>
                  <th className="name">Mese</th>
                  <th className="num">Entrate</th>
                  <th className="num">Uscite</th>
                  <th className="num">Risparmio</th>
                </tr>
              </thead>
              <tbody>
                {monthlyRows.map((r) => (
                  <tr key={r.month}>
                    <td className="name">{monthLabel(r.month)}</td>
                    <td className="num text-positive">{formatCurrency(r.income)}</td>
                    <td className="num text-negative">{formatCurrency(r.expense)}</td>
                    <td
                      className={`num font-medium ${
                        r.saved >= 0 ? 'text-positive' : 'text-negative'
                      }`}
                    >
                      {r.saved >= 0 ? '+' : '−'}
                      {formatCurrency(Math.abs(r.saved))}
                      {r.rate !== null && (
                        <span className="ml-2 text-xs font-normal text-faint">
                          {Math.round(r.rate * 100)}%
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="mt-3 text-xs text-faint">
              Il risparmio è quanto resta delle entrate. I trasferimenti fra conti tuoi non
              contano né come entrata né come spesa.
            </p>
          </div>
        )}
      </Card>

      {/* Categories: the split bar states the proportions, the table the
          figures. A donut said the same thing as the bar in ten times the
          space, and needed a legend to be read at all. */}
      <Card className="p-5">
        <div className="mb-3 flex items-baseline justify-between gap-3">
          <h3 className="card-title">Spese per categoria</h3>
          <span className="text-sm font-semibold tnum">{formatCurrency(totalExpense)}</span>
        </div>
        {byCategory.length === 0 ? (
          <p className="py-6 text-sm text-faint">Nessuna spesa nel periodo.</p>
        ) : (
          <>
            <div className="mb-4 flex h-1.5 w-full gap-px overflow-hidden rounded-sm">
              {grouped.map((g) => (
                <div
                  key={g.name}
                  style={{
                    width: `${totalExpense !== 0 ? (g.value / totalExpense) * 100 : 0}%`,
                    backgroundColor: g.color,
                  }}
                  title={`${g.name} — ${formatCurrency(g.value)}`}
                />
              ))}
            </div>
            <table className="data-table">
              <thead>
                <tr>
                  <th className="name">Categoria</th>
                  <th className="num">Quota</th>
                  <th className="num">Speso</th>
                </tr>
              </thead>
              <tbody>
                {byCategory.map((c) => {
                  const cat = catById.get(c.categoryId)
                  const pct = totalExpense !== 0 ? (c.total / totalExpense) * 100 : 0
                  return (
                    <tr key={c.categoryId}>
                      <td className="name">
                        <span className="inline-flex items-center gap-2">
                          <CategoryDot color={cat?.color ?? OTHER_COLOR} size={8} />
                          <span className="truncate">{cat?.name ?? c.categoryId}</span>
                        </span>
                      </td>
                      <td className="num text-faint">{pct.toFixed(0)}%</td>
                      <td className="num font-medium">{formatCurrency(c.total)}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </>
        )}
      </Card>
    </div>
  )
}

function Stat({
  label,
  value,
  tone,
  isCount,
}: {
  label: string
  value: number
  tone: 'positive' | 'negative' | 'plain'
  isCount?: boolean
}) {
  const color =
    tone === 'positive' ? 'text-positive' : tone === 'negative' ? 'text-negative' : 'text-fg'
  return (
    <div>
      <p className="text-xs text-muted">{label}</p>
      <p className={`mt-0.5 text-lg font-semibold tnum ${color}`}>
        {isCount ? value : formatCurrency(value)}
      </p>
    </div>
  )
}

function tooltip(chrome: ReturnType<typeof chartChrome>) {
  return {
    backgroundColor: chrome.tooltipBg,
    border: `1px solid ${chrome.grid}`,
    borderRadius: 4,
    color: chrome.tooltipFg,
    fontSize: 13,
    padding: '8px 12px',
  }
}
