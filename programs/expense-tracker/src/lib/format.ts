/** Format a number as a currency string using Italian locale. */
export function formatCurrency(amount: number, currency = 'EUR'): string {
  try {
    return new Intl.NumberFormat('it-IT', {
      style: 'currency',
      currency,
      maximumFractionDigits: 2,
    }).format(amount)
  } catch {
    return `${amount.toFixed(2)} ${currency}`
  }
}

/** Format an ISO date (YYYY-MM-DD) as DD/MM/YYYY. */
export function formatDate(iso: string): string {
  const m = iso.match(/^(\d{4})-(\d{2})-(\d{2})/)
  if (!m) return iso
  return `${m[3]}/${m[2]}/${m[1]}`
}

/** YYYY-MM key from an ISO date, used for monthly grouping. */
export function monthKey(iso: string): string {
  return iso.slice(0, 7)
}

/** Human-readable month label, e.g. "Mar 2024". */
export function monthLabel(key: string): string {
  const [y, m] = key.split('-')
  const months = ['Gen', 'Feb', 'Mar', 'Apr', 'Mag', 'Giu', 'Lug', 'Ago', 'Set', 'Ott', 'Nov', 'Dic']
  const idx = Number(m) - 1
  return `${months[idx] ?? m} ${y}`
}


/** Tidy a broker product name for display. */
export function productName(s: string): string {
  const t = s.trim()
  if (t.length <= 4) return t
  if (/^[A-Z0-9]{1,8}(\.[A-Z]{1,4})?$/.test(t)) return t

  // Degiro shouts every product name, so nothing in it is a deliberate
  // acronym and the whole thing is worth title-casing. eToro writes names
  // normally and reserves capitals for real ones — ETF, CFD, the ticker in
  // brackets — which should survive.
  const shouted = t === t.toUpperCase()

  return t
    .split(/(\s+)/)
    .map((word) => {
      if (!shouted) {
        const bare = word.replace(/[^A-Za-z0-9&/.]/g, '')
        if (bare.length > 0 && bare.length <= 5 && bare === bare.toUpperCase()) return word
      }
      // Capitalise after a bracket or a joiner too, so S&P and A/S keep both
      // of their letters.
      return word.toLowerCase().replace(/(^|\(|&|\/)([a-z])/g, (_, sep, ch) => sep + ch.toUpperCase())
    })
    .join('')
}


/** Display name for a broker id, for the ones the app imports statements from. */
const BROKER_NAMES: Record<string, string> = {
  degiro: 'Degiro',
  revolut: 'Revolut',
  etoro: 'eToro',
}

export function brokerName(id: string): string {
  return BROKER_NAMES[id] ?? id
}

/**
 * Where a holding is held, for the position tables.
 *
 * A holding can legitimately sit at two brokers at once — the same ticker
 * bought on Degiro and on Revolut is one position with one cost basis — so
 * this joins them rather than picking the first.
 */
export function brokerLabel(brokers: string[]): string {
  if (brokers.length === 0) return '—'
  return brokers.map(brokerName).join(' + ')
}
