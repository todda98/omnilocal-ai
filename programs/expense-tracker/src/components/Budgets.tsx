import { useMemo, useState } from 'react'
import { useStore } from '../store'
import { availableMonths, categorySpendInMonth } from '../lib/analytics'
import { formatCurrency, monthLabel } from '../lib/format'
import { Card, CategoryDot, EmptyState, Notice, PageHeader, inputCls } from './ui'

export function Budgets() {
  const transactions = useStore((s) => s.transactions)
  const categories = useStore((s) => s.categories)
  const budgets = useStore((s) => s.budgets)
  const setBudget = useStore((s) => s.setBudget)

  const months = useMemo(() => availableMonths(transactions), [transactions])
  const currentMonth = new Date().toISOString().slice(0, 7)
  const [month, setMonth] = useState<string>(
    months.includes(currentMonth) ? currentMonth : (months[0] ?? currentMonth),
  )

  const budgetable = categories.filter(
    (c) => !['income', 'transfer', 'uncategorized'].includes(c.id),
  )
  const budgetByCat = new Map(budgets.map((b) => [b.categoryId, b.monthlyLimit]))
  const overCount = budgetable.filter((c) => {
    const limit = budgetByCat.get(c.id) ?? 0
    return limit > 0 && categorySpendInMonth(transactions, c.id, month) > limit
  }).length

  return (
    <div className="space-y-6">
      <PageHeader title="Budget mensili">
        <select value={month} onChange={(e) => setMonth(e.target.value)} className={inputCls}>
          {(months.includes(month) ? months : [month, ...months]).map((m) => (
            <option key={m} value={m}>
              {monthLabel(m)}
            </option>
          ))}
        </select>
      </PageHeader>

      {overCount > 0 && (
        <Notice tone="error">
          Hai superato il budget in {overCount} {overCount === 1 ? 'categoria' : 'categorie'} questo mese.
        </Notice>
      )}

      <Card className="p-5">
        <p className="mb-5 text-sm text-muted">
          Imposta un limite di spesa mensile per categoria. Le barre mostrano quanto hai speso a{' '}
          {monthLabel(month)}.
        </p>

        {budgetable.length === 0 ? (
          <EmptyState title="Nessuna categoria disponibile" />
        ) : (
          <div className="space-y-5">
            {budgetable.map((c) => {
              const limit = budgetByCat.get(c.id) ?? 0
              const spent = categorySpendInMonth(transactions, c.id, month)
              const pct = limit > 0 ? Math.min((spent / limit) * 100, 100) : 0
              const over = limit > 0 && spent > limit
              const near = limit > 0 && !over && spent >= limit * 0.8
              const barColor = over ? 'var(--negative)' : near ? '#f59e0b' : c.color

              return (
                <div key={c.id}>
                  <div className="mb-1.5 flex flex-wrap items-center justify-between gap-2 text-sm">
                    <span className="inline-flex items-center gap-2 font-medium">
                      <CategoryDot color={c.color} /> {c.name}
                    </span>
                    <div className="flex items-center gap-3">
                      <span className={`tnum ${over ? 'text-negative' : 'text-muted'}`}>
                        {formatCurrency(spent)}
                        {limit > 0 && <span className="text-faint"> / {formatCurrency(limit)}</span>}
                      </span>
                      <div className="flex items-center gap-1 text-faint">
                        <span>€</span>
                        <input
                          type="number"
                          min={0}
                          step={10}
                          value={limit || ''}
                          placeholder="—"
                          onChange={(e) => setBudget(c.id, Number(e.target.value) || 0)}
                          className="w-20 rounded-md border border-line bg-surface2 px-2 py-1 text-right text-sm text-fg tnum focus:outline-none focus:ring-2 focus:ring-fg/15"
                        />
                      </div>
                    </div>
                  </div>
                  {limit > 0 && (
                    <div className="h-1.5 overflow-hidden rounded-sm bg-surface2">
                      <div
                        className="h-full transition-all"
                        style={{ width: `${pct}%`, backgroundColor: barColor }}
                      />
                    </div>
                  )}
                  {over && (
                    <p className="mt-1 text-xs text-negative">
                      Superato di {formatCurrency(spent - limit)}
                    </p>
                  )}
                  {near && (
                    <p className="mt-1 text-xs text-amber-500">
                      Vicino al limite ({((spent / limit) * 100).toFixed(0)}%)
                    </p>
                  )}
                </div>
              )
            })}
          </div>
        )}
      </Card>
    </div>
  )
}
