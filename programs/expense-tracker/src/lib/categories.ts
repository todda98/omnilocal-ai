import type { Category } from '../types'

/**
 * Default category set with keyword rules used for auto-categorization.
 * Keywords are matched (case-insensitive, substring) against the transaction
 * description. Users can edit categories and keywords from the Settings view.
 */
export const DEFAULT_CATEGORIES: Category[] = [
  {
    id: 'groceries',
    name: 'Spesa / Alimentari',
    color: '#199e70',
    icon: '🛒',
    keywords: ['esselunga', 'coop', 'conad', 'carrefour', 'lidl', 'eurospin', 'pam', 'supermerc', 'grocery', 'aldi', 'penny', 'md '],
  },
  {
    id: 'dining',
    name: 'Ristoranti / Bar',
    color: '#d95926',
    icon: '🍽️',
    keywords: ['ristorante', 'pizzeria', 'bar ', 'caffe', 'mcdonald', 'burger', 'deliveroo', 'glovo', 'just eat', 'uber eats', 'starbucks', 'osteria', 'trattoria'],
  },
  {
    id: 'transport',
    name: 'Trasporti',
    color: '#3987e5',
    icon: '🚌',
    keywords: ['trenitalia', 'italo', 'atm', 'metro', 'uber', 'taxi', 'bolt', 'benzin', 'eni', 'q8', 'esso', 'ip ', 'tamoil', 'autostrad', 'telepass', 'parking', 'parcheggio', 'bus'],
  },
  {
    id: 'shopping',
    name: 'Shopping',
    color: '#d55181',
    icon: '🛍️',
    keywords: ['amazon', 'zalando', 'zara', 'h&m', 'ikea', 'decathlon', 'mediaworld', 'unieuro', 'apple store', 'nike', 'adidas'],
  },
  {
    id: 'bills',
    name: 'Bollette / Utenze',
    color: '#c98500',
    icon: '💡',
    keywords: ['enel', 'eni gas', 'a2a', 'hera', 'acea', 'tim ', 'vodafone', 'windtre', 'iliad', 'fastweb', 'bolletta', 'utenze'],
  },
  {
    id: 'subscriptions',
    name: 'Abbonamenti',
    color: '#9085e9',
    icon: '🔁',
    keywords: ['netflix', 'spotify', 'disney', 'youtube', 'prime', 'icloud', 'google', 'dropbox', 'chatgpt', 'openai', 'subscription', 'abbonamento'],
  },
  {
    id: 'health',
    name: 'Salute',
    color: '#e66767',
    icon: '⚕️',
    keywords: ['farmacia', 'pharmacy', 'medic', 'dentist', 'ospedal', 'clinica', 'analisi', 'ottica'],
  },
  {
    id: 'housing',
    name: 'Casa / Affitto',
    color: '#0891b2',
    icon: '🏠',
    keywords: ['affitto', 'rent', 'mutuo', 'condominio', 'immobiliare'],
  },
  {
    id: 'entertainment',
    name: 'Svago',
    color: '#b06fd6',
    icon: '🎬',
    keywords: ['cinema', 'teatro', 'concerto', 'ticketone', 'steam', 'playstation', 'nintendo', 'xbox', 'palestra', 'gym'],
  },
  {
    id: 'income',
    name: 'Entrate / Stipendio',
    color: '#16a34a',
    icon: '💰',
    keywords: ['stipendio', 'salary', 'salario', 'bonifico ricevuto', 'accredito', 'payroll', 'rimborso', 'refund', 'dividendo', 'dividend', 'cedola'],
  },
  {
    id: 'investments',
    name: 'Investimenti',
    color: '#7048e8',
    icon: '📈',
    keywords: ['acquisto', 'vendita', 'buy', 'sell', 'credito fx', 'prelievo fx', 'addebito fx', 'leverage shares', 'compravendita', 'etf', 'azioni'],
  },
  {
    id: 'transfer',
    name: 'Trasferimenti',
    color: '#64748b',
    icon: '↔️',
    // Only money that stays yours belongs here, because this category is left
    // out of the income and expense totals. A bank transfer to another person
    // and cash taken from a machine are both spending: the first leaves for
    // good, and the second would otherwise vanish from the budget the moment
    // it is withdrawn, never to be seen again.
    // Named destinations that are the user's own accounts: topping up a card
    // or funding a brokerage is moving money, not spending it. The broker side
    // already books these as paid in, so counting them here as well would show
    // the same euro leaving twice.
    keywords: ['giroconto', 'ricarica', 'top-up', 'top up', 'to eur', 'to usd', 'exchange', 'versamento', 'revolut', 'degiro', 'flatex', 'interactive brokers'],
  },
  {
    id: 'fees',
    name: 'Commissioni',
    color: '#94a3b8',
    icon: '🏦',
    keywords: ['commissione', 'fee', 'canone', 'imposta', 'bollo', 'interessi', 'costi di transazione', 'transazione', 'connessione degiro', 'ritenuta'],
  },
  {
    id: 'uncategorized',
    name: 'Da categorizzare',
    color: '#6b7280',
    icon: '❓',
    keywords: [],
  },
]

export const UNCATEGORIZED_ID = 'uncategorized'

/** Money moved between the user's own accounts — neither income nor spending. */
export const TRANSFER_ID = 'transfer'
