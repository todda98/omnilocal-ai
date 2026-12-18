import type { Category, Transaction } from '../types'
import { UNCATEGORIZED_ID } from './categories'

/**
 * Pick the best-matching category id for a transaction description using the
 * keyword rules. Positive amounts (income) prefer the "income" category when it
 * has no keyword hit. Returns UNCATEGORIZED_ID when nothing matches.
 */
export function categorizeDescription(
  description: string,
  amount: number,
  categories: Category[],
): string {
  const text = description.toLowerCase()

  let bestId = UNCATEGORIZED_ID
  let bestLen = 0

  for (const cat of categories) {
    // "Rimborso", "accredito" and friends describe money arriving. On an
    // outgoing row they are part of the reason for the payment, not its
    // nature — a 300 EUR transfer noted "rimborso casa" is a payment made,
    // and letting it match would book it as negative income.
    if (cat.id === 'income' && amount < 0) continue
    for (const kw of cat.keywords) {
      const keyword = kw.trim().toLowerCase()
      if (keyword.length === 0) continue
      // Longer keyword matches win — they are more specific.
      if (text.includes(keyword) && keyword.length > bestLen) {
        bestId = cat.id
        bestLen = keyword.length
      }
    }
  }

  // Fallback: unmatched positive amounts are most likely income.
  if (bestId === UNCATEGORIZED_ID && amount > 0) {
    const income = categories.find((c) => c.id === 'income')
    if (income) return income.id
  }

  return bestId
}

/** Apply auto-categorization to a batch, respecting user-locked categories. */
export function categorizeTransactions(
  transactions: Transaction[],
  categories: Category[],
): Transaction[] {
  return transactions.map((t) =>
    t.categoryLocked
      ? t
      : { ...t, category: categorizeDescription(t.description, t.amount, categories) },
  )
}
