/**
 * Sincronizzazione con OmniLocal.
 *
 * Il clone gira nella stessa origine di OmniLocal: oltre alla cache in
 * localStorage, lo stato viene salvato nel backend (/api/apps/expense-tracker/state)
 * così l'agente può leggere le finanze reali e produrre consigli/report.
 * Il token API è quello già presente in localStorage (stessa origine).
 */
const STORAGE_KEY = 'expense-tracker-v1'
const TOKEN_KEY = 'omnilocal_api_token'
const STATE_URL = '/api/apps/expense-tracker/state?owner_id=default'

let timer: ReturnType<typeof setTimeout> | undefined
let pending: string | null = null
let saving = false

export function authHeaders(extra: Record<string, string> = {}): Record<string, string> {
  const token =
    typeof localStorage !== 'undefined' ? localStorage.getItem(TOKEN_KEY) || '' : ''
  return token ? { ...extra, 'X-OmniLocal-Token': token } : extra
}

async function fetchBackendState(): Promise<string | null> {
  try {
    const res = await fetch(STATE_URL, {
      headers: authHeaders(),
      credentials: 'same-origin',
    })
    if (!res.ok) return null
    const data = await res.json()
    if (data && data.state) {
      const payload = data.state
      // zustand persist si aspetta { state, version }. Accetta anche uno
      // stato "nudo" (es. scritto da script/API) e lo avvolge.
      if (payload && typeof payload === 'object' && 'state' in payload) {
        return JSON.stringify(payload)
      }
      return JSON.stringify({ state: payload, version: 1 })
    }
  } catch {
    // backend non raggiungibile: si continua con la cache locale
  }
  return null
}

async function flush(): Promise<void> {
  if (saving || pending === null) return
  saving = true
  const value = pending
  pending = null
  try {
    await fetch(STATE_URL, {
      method: 'PUT',
      headers: authHeaders({ 'Content-Type': 'application/json' }),
      credentials: 'same-origin',
      keepalive: true,
      body: JSON.stringify({ state: JSON.parse(value) }),
    })
  } catch {
    // riprova al prossimo salvataggio
    if (pending === null) pending = value
  } finally {
    saving = false
    if (pending !== null) scheduleFlush()
  }
}

function scheduleFlush(): void {
  if (timer !== undefined) clearTimeout(timer)
  timer = setTimeout(() => {
    timer = undefined
    void flush()
  }, 350)
}

/** Salvataggio immediato (es. chiusura pagina) best-effort. */
export function flushOmniLocalSync(): void {
  if (timer !== undefined) {
    clearTimeout(timer)
    timer = undefined
  }
  void flush()
}

export const omnilocalStorage = {
  getItem: async (_name: string): Promise<string | null> => {
    const local =
      typeof localStorage !== 'undefined' ? localStorage.getItem(STORAGE_KEY) : null
    const remote = await fetchBackendState()
    if (remote) {
      try {
        localStorage.setItem(STORAGE_KEY, remote)
      } catch {
        // storage pieno/non disponibile: usa comunque lo stato remoto
      }
      return remote
    }
    if (local) {
      // Primo avvio dopo l'aggiornamento: carica nel backend i dati già locali.
      pending = local
      scheduleFlush()
    }
    return local
  },
  setItem: (_name: string, value: string): void => {
    try {
      localStorage.setItem(STORAGE_KEY, value)
    } catch {
      // ignora quota
    }
    pending = value
    scheduleFlush()
  },
  removeItem: (_name: string): void => {
    try {
      localStorage.removeItem(STORAGE_KEY)
    } catch {
      // ignora
    }
  },
}

if (typeof window !== 'undefined') {
  window.addEventListener('pagehide', flushOmniLocalSync)
  window.addEventListener('beforeunload', flushOmniLocalSync)
}
