import { useMemo, useState } from 'react'
import { Bar, BarChart, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { useStore } from '../store'
import { availableMonths, expenseByCategory, summarize } from '../lib/analytics'
import { formatCurrency, formatDate, monthKey, monthLabel } from '../lib/format'
import { Button, Card, CategoryDot, EmptyState, inputCls } from './ui'
import { chartChrome, useTheme } from '../theme'

const OTHER_COLOR = '#71717a'
/** Enough bars to see where the money went, few enough to read at a glance. */
const TOP_N = 8

export function Transactions({ onGoImport }: { onGoImport: () => void }) {
  const transactions = useStore((s) => s.transactions)
  const categories = useStore((s) => s.categories)
  const setCategoryFor = useStore((s) => s.setCategoryFor)
  const deleteTransaction = useStore((s) => s.deleteTransaction)

  const [search, setSearch] = useState('')
  const [month, setMonth] = useState('all')
  const [categoryFilter, setCategoryFilter] = useState('all')

  const theme = useTheme((s) => s.theme)
  const chrome = chartChrome(theme)

  const catById = useMemo(() => new Map(categories.map((c) => [c.id, c])), [categories])
  const months = useMemo(() => availableMonths(transactions), [transactions])

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase()
    return transactions.filter((t) => {
      if (month !== 'all' && monthKey(t.date) !== month) return false
      if (categoryFilter !== 'all' && t.category !== categoryFilter) return false
      if (q && !t.description.toLowerCase().includes(q)) return false
      return true
    })
  }, [transactions, search, month, categoryFilter])

  const summary = useMemo(() => summarize(filtered), [filtered])
  const byCategory = useMemo(() => expenseByCategory(filtered), [filtered])

  // Longest bars first, with the tail folded into one row so a long list of
  // one-euro categories does not squeeze the ones that matter.
  const chartRows = useMemo(() => {
    const rows = byCategory.map((c) => ({
      name: catById.get(c.categoryId)?.name ?? c.categoryId,
      value: Number(c.total.toFixed(2)),
      color: catById.get(c.categoryId)?.color ?? OTHER_COLOR,
    }))
    if (rows.length <= TOP_N + 1) return rows
    const rest = rows.slice(TOP_N).reduce((sum, r) => sum + r.value, 0)
    return [...rows.slice(0, TOP_N), { name: 'Altro', value: Number(rest.toFixed(2)), color: OTHER_COLOR }]
  }, [byCategory, catById])

  if (transactions.length === 0) {
    return (
      <EmptyState
        title="Nessun movimento"
        hint="Importa un estratto conto o aggiungi un movimento manuale."
        action={<Button onClick={onGoImport}>Importa dati</Button>}
      />
    )
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        <input
          type="search"
          placeholder="Cerca…"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className={`${inputCls} min-w-[10rem] flex-1`}
        />
        <select value={month} onChange={(e) => setMonth(e.target.value)} className={inputCls}>
          <option value="all">Tutti i mesi</option>
          {months.map((m) => (
            <option key={m} value={m}>
              {monthLabel(m)}
            </option>
          ))}
        </select>
        <select
          value={categoryFilter}
          onChange={(e) => setCategoryFilter(e.target.value)}
          className={inputCls}
        >
          <option value="all">Tutte le categorie</option>
          {categories.map((c) => (
            <option key={c.id} value={c.id}>
              {c.icon} {c.name}
            </option>
          ))}
        </select>
      </div>

      {/* Summary of what is on screen, so the filters answer a question
          instead of just shortening the list. */}
      <Card className="p-5">
        <h3 className="card-title mb-3">Riepilogo</h3>
        <div className="flex flex-wrap gap-6">
          <Stat label="Entrate" value={formatCurrency(summary.income)} tone="positive" />
          <Stat label="Uscite" value={formatCurrency(Math.abs(summary.expense))} tone="negative" />
          <Stat
            label="Saldo"
            value={`${summary.net >= 0 ? '+' : '−'}${formatCurrency(Math.abs(summary.net))}`}
            tone={summary.net >= 0 ? 'positive' : 'negative'}
          />
          <Stat label="Movimenti" value={String(filtered.length)} />
        </div>

        {chartRows.length > 0 && (
          <div className="mt-5" style={{ height: Math.max(chartRows.length * 30 + 24, 120) }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={chartRows}
                layout="vertical"
                margin={{ top: 0, right: 8, bottom: 0, left: 0 }}
                barCategoryGap={6}
              >
                <XAxis type="number" hide />
                <YAxis
                  type="category"
                  dataKey="name"
                  width={148}
                  tick={{ fontSize: 11, fill: chrome.axis }}
                  axisLine={false}
                  tickLine={false}
                />
                <Tooltip
                  cursor={{ fill: chrome.grid, opacity: 0.3 }}
                  formatter={(v: number) => [formatCurrency(v), 'Speso']}
                  contentStyle={tooltip(chrome)}
                  itemStyle={{ color: chrome.tooltipFg }}
                  labelStyle={{ color: chrome.tooltipFg }}
                />
                <Bar dataKey="value" maxBarSize={18} isAnimationActive={false}>
                  {chartRows.map((r) => (
                    <Cell key={r.name} fill={r.color} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}
      </Card>

      <Card className="p-5">
        <h3 className="card-title mb-3">{filtered.length} movimenti</h3>
        <div className="overflow-x-auto">
          <table className="data-table min-w-[520px]">
            <thead>
              <tr>
                <th>Data</th>
                <th className="name">Descrizione</th>
                <th>Categoria</th>
                <th className="num">Importo</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {filtered.map((t) => {
                const cat = catById.get(t.category)
                return (
                  <tr key={t.id} className="group">
                    <td className="text-xs text-faint tnum">{formatDate(t.date)}</td>
                    <td className="name">
                      <span className="block max-w-[22rem] truncate" title={t.description}>
                        {t.description}
                      </span>
                    </td>
                    <td>
                      <span className="inline-flex items-center gap-1.5">
                        <CategoryDot color={cat?.color ?? '#71717a'} size={7} />
                        <select
                          value={t.category}
                          onChange={(e) => setCategoryFor(t.id, e.target.value)}
                          className="cursor-pointer bg-transparent text-xs text-muted hover:text-fg focus:outline-none"
                        >
                          {categories.map((c) => (
                            <option key={c.id} value={c.id}>
                              {c.name}
                            </option>
                          ))}
                        </select>
                      </span>
                    </td>
                    <td
                      className={`num font-medium ${t.amount < 0 ? 'text-fg' : 'text-positive'}`}
                    >
                      {t.amount < 0 ? '−' : '+'}
                      {formatCurrency(Math.abs(t.amount), t.currency)}
                    </td>
                    <td className="num">
                      <button
                        onClick={() => deleteTransaction(t.id)}
                        title="Elimina"
                        className="text-faint opacity-0 transition hover:text-negative group-hover:opacity-100"
                      >
                        ✕
                      </button>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </Card>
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
