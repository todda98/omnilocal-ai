import { supabase } from './supabase'
import type { Budget, Category, InvestmentEvent, Transaction } from '../types'

export interface Snapshot {
  transactions: Transaction[]
  categories: Category[]
  budgets: Budget[]
  investments: InvestmentEvent[]
}

/**
 * Pull all of the user's data from Supabase.
 * Returns null when the account has no data yet (brand-new user).
 */
export async function pullAll(userId: string): Promise<Snapshot | null> {
  if (!supabase) return null

  const [cats, txns, buds, invs] = await Promise.all([
    supabase.from('categories').select('*').eq('user_id', userId),
    supabase.from('transactions').select('*').eq('user_id', userId),
    supabase.from('budgets').select('*').eq('user_id', userId),
    supabase.from('investment_events').select('*').eq('user_id', userId),
  ])

  if (cats.error) throw cats.error
  if (txns.error) throw txns.error
  if (buds.error) throw buds.error
  if (invs.error) throw invs.error

  const empty =
    (cats.data?.length ?? 0) === 0 &&
    (txns.data?.length ?? 0) === 0 &&
    (buds.data?.length ?? 0) === 0 &&
    (invs.data?.length ?? 0) === 0
  if (empty) return null

  const categories: Category[] = (cats.data ?? []).map((c) => ({
    id: c.id,
    name: c.name,
    color: c.color,
    icon: c.icon,
    keywords: c.keywords ?? [],
  }))

  const transactions: Transaction[] = (txns.data ?? [])
    .map((t) => ({
      id: t.id,
      date: t.date,
      description: t.description,
      amount: Number(t.amount),
      currency: t.currency,
      category: t.category,
      source: t.source,
      note: t.note ?? undefined,
      categoryLocked: t.category_locked,
    }))
    .sort((a, b) => b.date.localeCompare(a.date))

  const budgets: Budget[] = (buds.data ?? []).map((b) => ({
    categoryId: b.category_id,
    monthlyLimit: Number(b.monthly_limit),
  }))

  const investments: InvestmentEvent[] = (invs.data ?? [])
    .map((e) => ({
      id: e.id,
      broker: e.broker,
      date: e.date,
      type: e.type,
      product: e.product ?? '',
      isin: e.isin ?? '',
      quantity: Number(e.quantity),
      amountEur: Number(e.amount_eur),
      description: e.description ?? '',
    }))
    .sort((a, b) => b.date.localeCompare(a.date))

  return { transactions, categories, budgets, investments }
}

/**
 * Mirror the local snapshot to Supabase: upsert current rows, then delete rows
 * that no longer exist locally. Small personal datasets make this simple and
 * correct without needing per-op change tracking.
 */
export async function pushAll(userId: string, snap: Snapshot): Promise<void> {
  if (!supabase) return

  const catRows = snap.categories.map((c) => ({
    user_id: userId,
    id: c.id,
    name: c.name,
    color: c.color,
    icon: c.icon,
    keywords: c.keywords,
    updated_at: new Date().toISOString(),
  }))
  const txnRows = snap.transactions.map((t) => ({
    user_id: userId,
    id: t.id,
    date: t.date,
    description: t.description,
    amount: t.amount,
    currency: t.currency,
    category: t.category,
    source: t.source,
    note: t.note ?? null,
    category_locked: t.categoryLocked ?? false,
    updated_at: new Date().toISOString(),
  }))
  const budRows = snap.budgets.map((b) => ({
    user_id: userId,
    category_id: b.categoryId,
    monthly_limit: b.monthlyLimit,
    updated_at: new Date().toISOString(),
  }))
  const invRows = snap.investments.map((e) => ({
    user_id: userId,
    id: e.id,
    broker: e.broker,
    date: e.date,
    type: e.type,
    product: e.product,
    isin: e.isin,
    quantity: e.quantity,
    amount_eur: e.amountEur,
    description: e.description,
    updated_at: new Date().toISOString(),
  }))

  if (catRows.length) {
    const { error } = await supabase.from('categories').upsert(catRows)
    if (error) throw error
  }
  if (txnRows.length) {
    const { error } = await supabase.from('transactions').upsert(txnRows)
    if (error) throw error
  }
  if (budRows.length) {
    const { error } = await supabase.from('budgets').upsert(budRows)
    if (error) throw error
  }
  if (invRows.length) {
    const { error } = await supabase.from('investment_events').upsert(invRows)
    if (error) throw error
  }

  // Delete rows removed locally.
  await deleteMissing('categories', userId, 'id', snap.categories.map((c) => c.id))
  await deleteMissing('transactions', userId, 'id', snap.transactions.map((t) => t.id))
  await deleteMissing('budgets', userId, 'category_id', snap.budgets.map((b) => b.categoryId))
  await deleteMissing('investment_events', userId, 'id', snap.investments.map((e) => e.id))
}

async function deleteMissing(
  table: string,
  userId: string,
  keyCol: string,
  keep: string[],
): Promise<void> {
  if (!supabase) return
  let q = supabase.from(table).delete().eq('user_id', userId)
  if (keep.length > 0) {
    // PostgREST "not in" list; ids are app-generated, no quoting hazard.
    q = q.not(keyCol, 'in', `(${keep.map((k) => `"${k}"`).join(',')})`)
  }
  const { error } = await q
  if (error) throw error
}
