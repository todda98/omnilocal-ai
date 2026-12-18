/**
 * Parse a monetary string that may use either European (1.234,56) or
 * Anglo (1,234.56) formatting, plus optional currency symbols and spaces.
 * Returns NaN when the value can't be interpreted as a number.
 */
export function parseAmount(raw: string | number | null | undefined): number {
  if (raw == null) return NaN
  if (typeof raw === 'number') return raw

  let s = raw.trim()
  if (s === '') return NaN

  // Strip currency symbols/letters and spaces, keep digits, separators, sign.
  s = s.replace(/[^0-9.,\-+]/g, '')
  if (s === '' || s === '-' || s === '+') return NaN

  const lastComma = s.lastIndexOf(',')
  const lastDot = s.lastIndexOf('.')

  if (lastComma !== -1 && lastDot !== -1) {
    // Both present: the right-most one is the decimal separator.
    if (lastComma > lastDot) {
      // European: dot = thousands, comma = decimal.
      s = s.replace(/\./g, '').replace(',', '.')
    } else {
      // Anglo: comma = thousands, dot = decimal.
      s = s.replace(/,/g, '')
    }
  } else if (lastComma !== -1) {
    // Only comma. Treat as decimal if it looks like one (<=2 trailing digits),
    // otherwise as a thousands separator.
    const decimals = s.length - lastComma - 1
    s = decimals > 0 && decimals <= 2 ? s.replace(',', '.') : s.replace(/,/g, '')
  }
  // Only dot (or none): already valid JS number syntax.

  const n = Number(s)
  return Number.isFinite(n) ? n : NaN
}

/**
 * Normalize a date string from various bank formats to ISO YYYY-MM-DD.
 * Handles ISO datetimes, DD/MM/YYYY, DD-MM-YYYY and DD.MM.YYYY.
 * Returns an empty string when parsing fails.
 */
export function parseDate(raw: string | null | undefined): string {
  if (!raw) return ''
  const s = raw.trim()
  if (s === '') return ''

  // ISO datetime or date, e.g. "2024-03-05 14:22:01" or "2024-03-05".
  const iso = s.match(/^(\d{4})-(\d{2})-(\d{2})/)
  if (iso) return `${iso[1]}-${iso[2]}-${iso[3]}`

  // DD/MM/YYYY (with / - or . separators), optional time.
  const dmy = s.match(/^(\d{1,2})[/.-](\d{1,2})[/.-](\d{2,4})/)
  if (dmy) {
    const day = dmy[1].padStart(2, '0')
    const month = dmy[2].padStart(2, '0')
    let year = dmy[3]
    if (year.length === 2) year = `20${year}`
    return `${year}-${month}-${day}`
  }

  // Last resort: let the Date parser try.
  const d = new Date(s)
  if (!Number.isNaN(d.getTime())) {
    return d.toISOString().slice(0, 10)
  }
  return ''
}
