import type { Transaction } from '../types'
import type { Tabular } from './csv'
import { newId } from './csv'
import { TRANSFER_ID, UNCATEGORIZED_ID } from './categories'
import { parseAmount, parseDate } from './parseAmount'

/** Column names of the real header row, which is not the first line. */
const HEADER_MARKERS = ['operazione', 'descrizione']

/**
 * Locate the header row inside a Mediolanum export.
 *
 * The file opens with account details — nickname, IBAN, balances, holder —
 * and a few blank lines before the actual columns, so the first row is not
 * the header and reading it as one mismaps every column.
 */
function headerRowIndex(aoa: (string | number)[][]): number {
  for (let i = 0; i < Math.min(aoa.length, 20); i++) {
    const cells = (aoa[i] ?? []).map((c) => String(c).trim().toLowerCase())
    const hasMarkers = HEADER_MARKERS.every((m) => cells.some((c) => c === m || c.includes(m)))
    const hasAmounts = cells.some((c) => c.includes('uscite') || c.includes('entrate'))
    if (hasMarkers && hasAmounts) return i
  }
  return -1
}

/**
 * The account holder's name, from the preamble ("Intestato a: ...").
 *
 * It is what makes a transfer to one's own other accounts recognisable. A
 * brokerage top-up reaches Degiro as a SEPA transfer to the user's own name at
 * the custodian bank, naming neither the broker nor the platform, so no
 * keyword can catch it — but the counterparty being the account holder can.
 */
function accountHolder(aoa: (string | number)[][]): string {
  for (let i = 0; i < Math.min(aoa.length, 20); i++) {
    for (const cell of aoa[i] ?? []) {
      const m = String(cell).match(/intestato\s+a:\s*(.+)$/i)
      if (m) return m[1].trim()
    }
  }
  return ''
}

/** Do these two party names refer to the same person? */
function sameParty(a: string, b: string): boolean {
  const words = (s: string) =>
    s
      .toUpperCase()
      .replace(/[^A-Z\s]/g, ' ')
      .split(/\s+/)
      .filter((w) => w.length > 2)
  const holder = words(a)
  if (holder.length === 0) return false
  const other = new Set(words(b))
  // Every part of the holder's name must appear: "BIANCHI DAVIDE" is a
  // different person from "MARIO ROSSI", and a surname alone is not enough.
  return holder.every((w) => other.has(w))
}

/**
 * The balance the statement states for the account, if any.
 *
 * Mediolanum prints this in the preamble, and it is the balance at the moment
 * the file was exported — not at the end of the period it covers. Two
 * statements for different months therefore carry the same figure, so it is
 * usable as "what is on the account now" and never as a historical point.
 */
export function statedBalance(t: Tabular): number | undefined {
  const header = headerRowIndex(t.aoa)
  const limit = header === -1 ? Math.min(t.aoa.length, 8) : header
  for (let i = 0; i < limit; i++) {
    const cells = (t.aoa[i] ?? []).map((c) => String(c).trim())
    const at = cells.findIndex((c) => /saldo\s+contabile/i.test(c))
    if (at === -1) continue
    // The label sits in a header row; the figure is in the same column below.
    for (let j = i + 1; j < limit + 1 && j < t.aoa.length; j++) {
      const value = parseAmount(String((t.aoa[j] ?? [])[at] ?? ''))
      if (Number.isFinite(value)) return value
    }
  }
  return undefined
}

/** Heuristic: does this file look like a Mediolanum account statement? */
export function looksLikeMediolanum(t: Tabular): boolean {
  return headerRowIndex(t.aoa) !== -1
}

/**
 * Pull the counterparty out of a Mediolanum description.
 *
 * The bank ships the full payment message: circuit, card number, country,
 * mandate references, CRO codes. The part a person recognises — the shop, the
 * biller, the person paid — sits in the middle, so it is lifted out and the
 * rest dropped. The original stays available as the row's own text.
 */
export function describeMediolanum(raw: string, amount = -1): string {
  return describeParts(raw, amount).label
}

/**
 * The readable label plus the counterparty it was taken from, when there is one.
 *
 * Direction comes from the amount, not the wording: the bank writes the same
 * "BONIFICO - SEPA ISTANTANEO <name>" opening whether the money is arriving or
 * leaving, and only a later fragment — COOR.BENEF. against VAL. ACCREDITO —
 * tells them apart. The sign already knows.
 */
export function describeParts(raw: string, amount = -1): { label: string; party: string } {
  const s = raw.replace(/\s+/g, ' ').trim()

  // Card payments and ATM withdrawals: "... C/O MERCHANT CITY CARTA N. ..."
  const card = s.match(/C\/O\s+(.+?)\s+CARTA\s+N\./i)
  if (card) {
    const merchant = card[1].trim()
    const label = /^PRELIEVI/i.test(s) ? `Prelievo contante — ${merchant}` : merchant
    return { label, party: merchant }
  }

  const direction = amount >= 0 ? 'da' : 'a'

  // Money credited to the account: "DISPOSIZIONE VS. FAVORE NAME VAL. ..." and
  // the "BONIFICO A VS. FAVORE NAME NOTE: ..." wording used for refunds.
  const favour = s.match(
    /(?:DISPOSIZIONE|BONIFICO)\s+A?\s*VS\.\s*FAVORE\s+(.+?)\s+(?:VAL\.|COD\.|NOTE:|DATA)/i,
  )
  if (favour) return { label: withNote(`Bonifico da ${titleish(favour[1])}`, s), party: favour[1] }

  // Plain SEPA transfers, which read identically in both directions.
  const sepa = s.match(/BONIFICO[^A-Z]*(?:SEPA\s+)?(?:ISTANTANEO\s+)?(.+?)\s+(?:COOR\.BENEF\.|VAL\.)/i)
  if (sepa) {
    return { label: withNote(`Bonifico ${direction} ${titleish(sepa[1])}`, s), party: sepa[1] }
  }

  // Salary: "EMOLUMENTI DA COMPANY NOTE: ..."
  const salary = s.match(/EMOLUMENTI\s+DA\s+(.+?)\s+(?:NOTE:|DATA)/i)
  if (salary) return { label: `Stipendio — ${titleish(salary[1])}`, party: salary[1] }

  // Direct debits: "... PRG.CAR.: <id> <mandate> CREDITOR - ..."
  const sdd = s.match(/PRG\.CAR\.:\s*\S+\s+\S+\s+(.+?)\s+-\s/i)
  if (sdd) return { label: titleish(sdd[1]), party: sdd[1] }

  // Bank charges and anything else: keep it, just trimmed.
  return { label: s.length > 70 ? `${s.slice(0, 70)}…` : s, party: '' }
}

/** Append the free-text note a transfer carries, when there is one. */
function withNote(base: string, full: string): string {
  const note = full.match(/NOTE:\s*(.+?)(?:\s+(?:CONTO|COD\.|CRO:|BANCA)|$)/i)
  const text = note?.[1]?.trim()
  return text && text.length <= 40 ? `${base} — ${titleish(text)}` : base
}

/** Bank text is upper case; make it readable without mangling short acronyms. */
function titleish(s: string): string {
  const t = s.trim().replace(/\s+/g, ' ')
  if (t.length <= 4) return t
  return t
    .toLowerCase()
    .replace(/(^|\s|\()([a-z])/g, (_, sp, ch) => sp + ch.toUpperCase())
}

/**
 * Map a Mediolanum statement into transactions.
 *
 * Money out and money in arrive in separate columns, with the outgoing side
 * already signed negative, and amounts carry a euro suffix.
 */
export function parseMediolanum(t: Tabular): Transaction[] {
  const start = headerRowIndex(t.aoa)
  if (start === -1) return []
  const holder = accountHolder(t.aoa)

  const header = (t.aoa[start] ?? []).map((c) => String(c).trim().toLowerCase())
  const col = (...names: string[]) => {
    for (const n of names) {
      const i = header.findIndex((h) => h.includes(n))
      if (i !== -1) return i
    }
    return -1
  }
  const iDate = col('operazione')
  const iKind = col('tipologia')
  const iDesc = col('descrizione')
  const iOut = col('uscite')
  const iIn = col('entrate')
  if (iDate < 0 || iDesc < 0) return []

  const out: Transaction[] = []
  for (const row of t.aoa.slice(start + 1)) {
    const date = parseDate(String(row[iDate] ?? ''))
    if (!date) continue

    const debit = iOut >= 0 ? parseAmount(row[iOut] as string) : NaN
    const credit = iIn >= 0 ? parseAmount(row[iIn] as string) : NaN
    let amount = NaN
    if (Number.isFinite(debit) && debit !== 0) amount = -Math.abs(debit)
    else if (Number.isFinite(credit) && credit !== 0) amount = Math.abs(credit)
    if (!Number.isFinite(amount)) continue

    const raw = String(row[iDesc] ?? '')
    const kind = iKind >= 0 ? String(row[iKind] ?? '').trim() : ''
    const { label, party } = describeParts(raw, amount)

    // Paying yourself is moving money, not spending it. This is how funding a
    // brokerage looks from the bank's side: the counterparty is the account
    // holder, at the custodian's IBAN, with the broker named nowhere.
    const toSelf = Boolean(party) && sameParty(holder, party)

    out.push({
      id: newId(),
      date,
      // The operation type disambiguates rows whose text alone is opaque —
      // bank charges especially, which name no counterparty at all.
      description: kind && label.length < 12 ? `${label} (${kind})` : label,
      amount,
      currency: 'EUR',
      account: 'Mediolanum',
      category: toSelf ? TRANSFER_ID : UNCATEGORIZED_ID,
      // Locked so keyword matching cannot override what the names establish.
      categoryLocked: toSelf || undefined,
      source: 'generic',
    })
  }
  return out
}
