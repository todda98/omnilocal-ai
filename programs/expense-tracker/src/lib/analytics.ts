import type { Transaction } from '../types'
import { monthKey } from './format'
import { TRANSFER_ID } from './categories'

/**
 * Moving money between your own accounts is neither earning nor spending it,
 * so transfers are left out of every total. Topping a card up from another
 * bank, or shifting cash into a savings pot, would otherwise show up twice:
 * once as income and once as an expense, inflating both sides of the month.
 * The transactions themselves stay visible in the list.
 */
function spendable(txns: Transaction[]): Transaction[] {
  return txns.filter((t) => t.category !== TRANSFER_ID)
}

export interface Summary {
  income: number
  expense: number
  net: number
  count: number
}

export function summarize(all: Transaction[]): Summary {
  const txns = spendable(all)
  let income = 0
  let expense = 0
  for (const t of txns) {
    if (t.amount >= 0) income += t.amount
    else expense += t.amount
  }
  // Counts every movement in the period, transfers included, so the figure
  // matches the transaction list; only the money totals leave them out.
  return { income, expense, net: income + expense, count: all.length }
}

export interface CategoryTotal {
  categoryId: string
  total: number
}

/** Total expense (absolute value) per category, largest first. */
export function expenseByCategory(all: Transaction[]): CategoryTotal[] {
  const map = new Map<string, number>()
  for (const t of spendable(all)) {
    if (t.amount >= 0) continue
    map.set(t.category, (map.get(t.category) ?? 0) + Math.abs(t.amount))
  }
  return [...map.entries()]
    .map(([categoryId, total]) => ({ categoryId, total }))
    .sort((a, b) => b.total - a.total)
}

export interface MonthlyPoint {
  month: string
  income: number
  expense: number
  net: number
}

/** Income / expense per month, chronological. */
export function monthlyTotals(all: Transaction[]): MonthlyPoint[] {
  const map = new Map<string, MonthlyPoint>()
  for (const t of spendable(all)) {
    const key = monthKey(t.date)
    if (!key) continue
    const point = map.get(key) ?? { month: key, income: 0, expense: 0, net: 0 }
    if (t.amount >= 0) point.income += t.amount
    else point.expense += Math.abs(t.amount)
    point.net = point.income - point.expense
    map.set(key, point)
  }
  return [...map.values()].sort((a, b) => a.month.localeCompare(b.month))
}

/** Distinct YYYY-MM keys present in the data, newest first. */
export function availableMonths(txns: Transaction[]): string[] {
  const set = new Set<string>()
  for (const t of txns) {
    const k = monthKey(t.date)
    if (k) set.add(k)
  }
  return [...set].sort((a, b) => b.localeCompare(a))
}

/** Spend (absolute) for a category within a specific month. */
export function categorySpendInMonth(
  txns: Transaction[],
  categoryId: string,
  month: string,
): number {
  let total = 0
  for (const t of txns) {
    if (t.category !== categoryId) continue
    if (t.amount >= 0) continue
    if (monthKey(t.date) !== month) continue
    total += Math.abs(t.amount)
  }
  return total
}
