import { create } from 'zustand'
import { createJSONStorage, persist } from 'zustand/middleware'
import { omnilocalStorage } from './lib/omnilocal'
import type { Budget, Category, InvestmentEvent, Quote, Transaction } from './types'
import { DEFAULT_CATEGORIES } from './lib/categories'
import { categorizeTransactions, categorizeDescription } from './lib/categorize'
import { newId } from './lib/csv'

interface State {
  transactions: Transaction[]
  categories: Category[]
  budgets: Budget[]
  investments: InvestmentEvent[]
  /** Latest market prices, keyed by position key. Local-only: prices are
   *  public data that goes stale in minutes, so there is nothing to sync. */
  quotes: Record<string, Quote>
  quotesFetchedAt: string | null
  /** Position keys the price lookup could not resolve, kept to warn the user. */
  quotesUnresolved: string[]
  setQuotes: (quotes: Quote[], unresolved: string[], fetchedAt: string) => void

  /**
   * What is currently on each cash account, keyed by account name.
   *
   * Kept apart from transactions because a statement states this figure as of
   * the day it was exported, not as of the period it covers — it answers
   * "how much is there now", never "how much was there then".
   */
  accountBalances: Record<string, number>
  setAccountBalance: (account: string, amount: number | null) => void

  /**
   * Add broker investment events (dedup by content). Also removes any legacy
   * Degiro rows previously imported into the expense feed.
   */
  addInvestmentEvents: (events: InvestmentEvent[]) => { added: number; skipped: number }
  clearInvestments: () => void

  /** Add imported transactions, skipping duplicates and auto-categorizing. */
  addTransactions: (txns: Transaction[]) => { added: number; skipped: number }
  /** Add a single manual transaction. */
  addManual: (t: Omit<Transaction, 'id' | 'source' | 'category'> & { category?: string }) => void
  updateTransaction: (id: string, patch: Partial<Transaction>) => void
  deleteTransaction: (id: string) => void
  clearTransactions: () => void

  setCategoryFor: (id: string, categoryId: string) => void
  recategorizeAll: () => void

  addCategory: (c: Omit<Category, 'id'>) => void
  updateCategory: (id: string, patch: Partial<Category>) => void
  deleteCategory: (id: string) => void

  setBudget: (categoryId: string, monthlyLimit: number) => void
  removeBudget: (categoryId: string) => void

  /** Replace the whole dataset (used when hydrating from the cloud). */
  hydrate: (data: {
    transactions: Transaction[]
    categories: Category[]
    budgets: Budget[]
    investments?: InvestmentEvent[]
  }) => void
  /** Reset to defaults (used on sign-out). */
  resetLocal: () => void
}

/** Deduplicate key: same date + amount + normalized description. */
function dupKey(t: Transaction): string {
  return `${t.date}|${t.amount.toFixed(2)}|${t.description.trim().toLowerCase()}`
}

/** Deduplicate key for investment events (content-based, re-import safe). */
function invKey(e: InvestmentEvent): string {
  return `${e.broker}|${e.date}|${e.type}|${e.isin}|${e.quantity}|${e.amountEur.toFixed(2)}|${e.description.trim().toLowerCase()}`
}

export const useStore = create<State>()(
  persist(
    (set, get) => ({
      transactions: [],
      categories: DEFAULT_CATEGORIES,
      budgets: [],
      investments: [],
      quotes: {},
      quotesFetchedAt: null,
      quotesUnresolved: [],
      accountBalances: {},

      setAccountBalance: (account, amount) =>
        set((s) => {
          const next = { ...s.accountBalances }
          if (amount === null || !Number.isFinite(amount)) delete next[account]
          else next[account] = amount
          return { accountBalances: next }
        }),

      setQuotes: (quotes, unresolved, fetchedAt) =>
        set({
          quotes: Object.fromEntries(quotes.map((q) => [q.key, q])),
          quotesUnresolved: unresolved,
          quotesFetchedAt: fetchedAt,
        }),

      addInvestmentEvents: (events) => {
        const { investments, transactions } = get()
        // Occurrence-aware dedup: statements legitimately contain identical
        // rows (e.g. two -2€ fees, same day, same product), so we only skip an
        // incoming copy when the store already holds that many copies.
        const existingCount = new Map<string, number>()
        for (const e of investments) {
          const k = invKey(e)
          existingCount.set(k, (existingCount.get(k) ?? 0) + 1)
        }
        const seenInBatch = new Map<string, number>()
        let added = 0
        let skipped = 0
        const fresh: InvestmentEvent[] = []
        for (const e of events) {
          const key = invKey(e)
          const ordinal = (seenInBatch.get(key) ?? 0) + 1
          seenInBatch.set(key, ordinal)
          if (ordinal <= (existingCount.get(key) ?? 0)) {
            skipped++
            continue
          }
          fresh.push(e)
          added++
        }
        const merged = [...investments, ...fresh].sort((a, b) => b.date.localeCompare(a.date))
        // Migrate away legacy behavior: Degiro rows no longer live in expenses.
        const cleanedTxns = transactions.filter((t) => t.source !== 'degiro')
        set({ investments: merged, transactions: cleanedTxns })
        return { added, skipped }
      },

      clearInvestments: () =>
        set({ investments: [], quotes: {}, quotesUnresolved: [], quotesFetchedAt: null }),

      addTransactions: (txns) => {
        const { transactions, categories } = get()
        const categorized = categorizeTransactions(txns, categories)

        // Occurrence-aware: a statement legitimately repeats a row — two 250 EUR
        // withdrawals from the same machine on the same day are two withdrawals.
        // An incoming copy is only skipped once the store already holds as many
        // as this batch has seen.
        const existingCount = new Map<string, number>()
        for (const t of transactions) {
          const k = dupKey(t)
          existingCount.set(k, (existingCount.get(k) ?? 0) + 1)
        }
        const seenInBatch = new Map<string, number>()

        let added = 0
        let skipped = 0
        const fresh: Transaction[] = []
        for (const t of categorized) {
          const key = dupKey(t)
          const ordinal = (seenInBatch.get(key) ?? 0) + 1
          seenInBatch.set(key, ordinal)
          if (ordinal <= (existingCount.get(key) ?? 0)) {
            skipped++
            continue
          }
          fresh.push(t)
          added++
        }

        // Ensure any default category referenced by the new transactions exists
        // (e.g. "Investimenti" for Degiro imports on an older category set).
        const known = new Set(categories.map((c) => c.id))
        const toAdd = DEFAULT_CATEGORIES.filter(
          (dc) => !known.has(dc.id) && fresh.some((t) => t.category === dc.id),
        )
        const nextCategories = toAdd.length ? [...categories, ...toAdd] : categories

        const merged = [...transactions, ...fresh].sort((a, b) => b.date.localeCompare(a.date))
        set({ transactions: merged, categories: nextCategories })
        return { added, skipped }
      },

      addManual: (t) => {
        const { categories } = get()
        const category =
          t.category ?? categorizeDescription(t.description, t.amount, categories)
        const txn: Transaction = {
          id: newId(),
          source: 'manual',
          categoryLocked: t.category != null,
          ...t,
          category,
        }
        set((s) => ({
          transactions: [txn, ...s.transactions].sort((a, b) => b.date.localeCompare(a.date)),
        }))
      },

      updateTransaction: (id, patch) =>
        set((s) => ({
          transactions: s.transactions.map((t) => (t.id === id ? { ...t, ...patch } : t)),
        })),

      deleteTransaction: (id) =>
        set((s) => ({ transactions: s.transactions.filter((t) => t.id !== id) })),

      clearTransactions: () => set({ transactions: [] }),

      setCategoryFor: (id, categoryId) =>
        set((s) => ({
          transactions: s.transactions.map((t) =>
            t.id === id ? { ...t, category: categoryId, categoryLocked: true } : t,
          ),
        })),

      recategorizeAll: () =>
        set((s) => ({
          transactions: categorizeTransactions(s.transactions, s.categories),
        })),

      addCategory: (c) =>
        set((s) => ({ categories: [...s.categories, { ...c, id: newId() }] })),

      updateCategory: (id, patch) =>
        set((s) => ({
          categories: s.categories.map((c) => (c.id === id ? { ...c, ...patch } : c)),
        })),

      deleteCategory: (id) =>
        set((s) => ({
          categories: s.categories.filter((c) => c.id !== id),
          budgets: s.budgets.filter((b) => b.categoryId !== id),
          transactions: s.transactions.map((t) =>
            t.category === id ? { ...t, category: 'uncategorized', categoryLocked: false } : t,
          ),
        })),

      setBudget: (categoryId, monthlyLimit) =>
        set((s) => {
          const others = s.budgets.filter((b) => b.categoryId !== categoryId)
          if (monthlyLimit <= 0) return { budgets: others }
          return { budgets: [...others, { categoryId, monthlyLimit }] }
        }),

      removeBudget: (categoryId) =>
        set((s) => ({ budgets: s.budgets.filter((b) => b.categoryId !== categoryId) })),

      hydrate: (data) =>
        set({
          transactions: [...data.transactions].sort((a, b) => b.date.localeCompare(a.date)),
          categories: data.categories.length ? data.categories : DEFAULT_CATEGORIES,
          budgets: data.budgets,
          investments: [...(data.investments ?? [])].sort((a, b) => b.date.localeCompare(a.date)),
        }),

      resetLocal: () =>
        set({
          transactions: [],
          categories: DEFAULT_CATEGORIES,
          budgets: [],
          investments: [],
          quotes: {},
          quotesUnresolved: [],
          quotesFetchedAt: null,
        }),
    }),
    {
      name: 'expense-tracker-v1',
      version: 1,
      storage: createJSONStorage(() => omnilocalStorage),
    },
  ),
)

/** Look up a category by id, falling back to the "uncategorized" entry. */
export function useCategory(id: string): Category {
  const categories = useStore((s) => s.categories)
  return (
    categories.find((c) => c.id === id) ??
    categories.find((c) => c.id === 'uncategorized') ?? {
      id: 'uncategorized',
      name: 'Da categorizzare',
      color: '#94a3b8',
      icon: '❓',
      keywords: [],
    }
  )
}
