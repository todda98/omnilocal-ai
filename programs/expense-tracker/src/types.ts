// Core domain types for the expense tracker.

/** A single financial movement, normalized across all import sources. */
export interface Transaction {
  id: string
  /** ISO date string (YYYY-MM-DD). */
  date: string
  /** Original description / merchant text from the statement. */
  description: string
  /** Signed amount in the account currency. Negative = expense, positive = income. */
  amount: number
  currency: string
  /** Category id (see DEFAULT_CATEGORIES) or "uncategorized". */
  category: string
  /** Where this transaction came from. */
  source: TransactionSource
  /** Which account it belongs to ("Revolut", "Mediolanum"), for balances. */
  account?: string
  /** Account balance right after this movement, when the statement gives one. */
  balance?: number
  /** Free-form note added by the user. */
  note?: string
  /** True when the user manually set the category (protects it from re-categorization). */
  categoryLocked?: boolean
}

export type TransactionSource = 'revolut' | 'generic' | 'manual' | 'degiro'

export interface Category {
  id: string
  name: string
  /** Hex color used across charts and badges. */
  color: string
  icon: string
  /** Lowercase keywords matched against transaction descriptions for auto-categorization. */
  keywords: string[]
}

/** Monthly spending budget for a category. */
export interface Budget {
  categoryId: string
  /** Positive monthly limit in the base currency. */
  monthlyLimit: number
}

/** A normalized investment event from a broker statement (Degiro, Revolut or eToro). */
export interface InvestmentEvent {
  id: string
  broker: 'degiro' | 'revolut' | 'etoro'
  /** ISO date (YYYY-MM-DD). */
  date: string
  type:
    | 'buy'
    | 'sell'
    | 'fx'
    | 'fee'
    | 'dividend'
    | 'interest'
    | 'deposit'
    | 'withdrawal'
    /** Corporate action that changes the share count at no cost. */
    | 'split'
  /** Product name as it appears in the statement (empty for cash events). */
  product: string
  isin: string
  /** Signed share quantity for buy/sell rows (+bought, −sold), 0 otherwise. May be fractional. */
  quantity: number
  /** Exchange ticker when the statement gives one instead of an ISIN. */
  symbol?: string
  /** Signed EUR cash flow of this event (0 for foreign-currency trade legs). */
  amountEur: number
  description: string
}

/** A market price for one holding, as returned by the quotes endpoint. */
export interface Quote {
  /** Matches the `key` of the Position it prices. */
  key: string
  isin: string
  symbol: string
  name: string
  exchange: string
  /** Price per share in its native currency. */
  price: number
  currency: string
  /** Price per share in EUR. */
  priceEur: number
  /** `name` means the ISIN did not resolve and the product name was used. */
  matchedBy: 'isin' | 'name' | 'symbol'
}

/** Column mapping used by the generic CSV importer for non-Revolut banks. */
export interface ColumnMapping {
  date: string
  description: string
  /** Single signed amount column (used when debit/credit are combined). */
  amount?: string
  /** Separate debit column (positive numbers meaning money out). */
  debit?: string
  /** Separate credit column (positive numbers meaning money in). */
  credit?: string
  currency?: string
}
