/**
 * Sincronizzazione verificabile con OmniLocal (OL-01, OL-02, OL-13).
 *
 * - Distingue sempre stato remoto `absent` | `loaded` | `unavailable`.
 * - Conserva in modo durevole bozza locale e ultima copia confermata dal server
 *   (mantenendo leggibile la chiave storica `expense-tracker-v1`).
 * - Usa revisioni monotone (`expected_revision`) e gestisce conflitti 409 senza
 *   mai sovrascrivere silenziosamente o fondere importi in automatico.
 * - Verifica HTTP + payload applicativo, distingue errori transitori (backoff
 *   esponenziale limitato) da permanenti/413/quota (nessun ciclo di retry).
 */

export const STORAGE_KEY = 'expense-tracker-v1'
export const SYNC_META_KEY = 'expense-tracker-v1:sync-meta'
const TOKEN_KEY = 'omnilocal_api_token'
const STATE_URL = '/api/apps/expense-tracker/state?owner_id=default'

export type SyncStatus = 'local_only' | 'syncing' | 'saved' | 'needs_attention'

export type SyncErrorKind =
  | 'transient'
  | 'permanent'
  | 'too_large'
  | 'quota'
  | 'conflict'

export interface SyncErrorInfo {
  kind: SyncErrorKind
  status?: number
  code?: string
  message: string
  sizeBytes?: number
  maxBytes?: number
}

export interface ConflictInfo {
  localState: string
  remoteState: string
  remoteRevision: number
  remoteUpdatedAt: string | null
  detectedAt: string
}

export interface SyncMeta {
  confirmedState: string | null
  confirmedRevision: number | null
  draftState: string | null
  draftSeq: number
  confirmedSeq: number
  conflict: ConflictInfo | null
  lastError: SyncErrorInfo | null
  storageQuotaExceeded: boolean
  lastSyncedAt: string | null
}

export interface SyncSnapshot {
  status: SyncStatus
  label: string
  hasUnsavedDraft: boolean
  confirmedRevision: number | null
  conflict: ConflictInfo | null
  lastError: SyncErrorInfo | null
  storageQuotaExceeded: boolean
  lastSyncedAt: string | null
  retryAttempt: number
  maxRetries: number
}

export type RemoteFetchResult =
  | { status: 'loaded'; state: string; revision: number; updatedAt: string | null }
  | { status: 'absent'; revision: 0 }
  | { status: 'unavailable'; httpStatus?: number; reason: string }

export interface StorageLike {
  getItem(key: string): string | null
  setItem(key: string, value: string): void
  removeItem(key: string): void
}

export interface OmniLocalSyncDeps {
  fetchFn?: typeof fetch
  storage?: StorageLike | null
  stateUrl?: string
  debounceMs?: number
  baseRetryMs?: number
  maxRetryMs?: number
  maxRetries?: number
  onRemoteStateAccepted?: (serializedState: string) => void
}

export const SYNC_STATUS_LABELS: Record<SyncStatus, string> = {
  local_only: 'Solo su questo dispositivo',
  syncing: 'Sincronizzazione',
  saved: 'Salvato',
  needs_attention: 'Da risolvere',
}

function defaultMeta(): SyncMeta {
  return {
    confirmedState: null,
    confirmedRevision: null,
    draftState: null,
    draftSeq: 0,
    confirmedSeq: 0,
    conflict: null,
    lastError: null,
    storageQuotaExceeded: false,
    lastSyncedAt: null,
  }
}

export function authHeaders(
  extra: Record<string, string> = {},
  storage: StorageLike | null = typeof localStorage !== 'undefined' ? localStorage : null,
): Record<string, string> {
  let token = ''
  try {
    token = storage?.getItem(TOKEN_KEY) || ''
  } catch {
    token = ''
  }
  return token ? { ...extra, 'X-OmniLocal-Token': token } : extra
}

export function normalizePayload(payload: unknown): string {
  if (payload && typeof payload === 'object' && 'state' in payload) {
    return JSON.stringify(payload)
  }
  return JSON.stringify({ state: payload, version: 1 })
}

function isTransientHttpStatus(status: number): boolean {
  return status === 408 || status === 429 || status >= 500
}

export function createOmniLocalSyncAdapter(deps: OmniLocalSyncDeps = {}) {
  const fetchFn = deps.fetchFn ?? ((...args: Parameters<typeof fetch>) => fetch(...args))
  const getStorage = (): StorageLike | null => {
    if (deps.storage !== undefined) return deps.storage
    return typeof localStorage !== 'undefined' ? localStorage : null
  }
  const stateUrl = deps.stateUrl ?? STATE_URL
  const debounceMs = deps.debounceMs ?? 350
  const baseRetryMs = deps.baseRetryMs ?? 1000
  const maxRetryMs = deps.maxRetryMs ?? 30_000
  const maxRetries = deps.maxRetries ?? 5

  let meta: SyncMeta = loadMetaFromStorage()
  let timer: ReturnType<typeof setTimeout> | undefined
  let saving = false
  let retryAttempt = 0
  let currentStatus: SyncStatus = deriveInitialStatus(meta)
  const listeners = new Set<() => void>()
  let cachedSnapshot: SyncSnapshot | null = null

  function loadMetaFromStorage(): SyncMeta {
    const store = getStorage()
    if (!store) return defaultMeta()
    try {
      const raw = store.getItem(SYNC_META_KEY)
      if (!raw) return defaultMeta()
      const parsed = JSON.parse(raw) as Partial<SyncMeta>
      return {
        ...defaultMeta(),
        ...parsed,
      }
    } catch {
      return defaultMeta()
    }
  }

  function persistMeta(): boolean {
    const store = getStorage()
    if (!store) return false
    try {
      store.setItem(SYNC_META_KEY, JSON.stringify(meta))
      return true
    } catch {
      meta.storageQuotaExceeded = true
      meta.lastError = {
        kind: 'quota',
        message:
          'Spazio locale del browser esaurito: la modifica non è stata salvata su questo dispositivo. Esporta un backup JSON.',
      }
      return false
    }
  }

  function persistActiveState(value: string): boolean {
    const store = getStorage()
    if (!store) return false
    try {
      store.setItem(STORAGE_KEY, value)
      meta.storageQuotaExceeded = false
      return true
    } catch {
      meta.storageQuotaExceeded = true
      meta.lastError = {
        kind: 'quota',
        message:
          'Spazio locale del browser esaurito: la modifica non può essere salvata su questo dispositivo. Esporta un backup JSON.',
      }
      return false
    }
  }

  function deriveInitialStatus(m: SyncMeta): SyncStatus {
    if (
      m.conflict ||
      m.storageQuotaExceeded ||
      (m.lastError &&
        (m.lastError.kind === 'permanent' ||
          m.lastError.kind === 'too_large' ||
          m.lastError.kind === 'quota' ||
          m.lastError.kind === 'conflict'))
    ) {
      return 'needs_attention'
    }
    if (m.draftState !== null && m.draftSeq > m.confirmedSeq) {
      return 'local_only'
    }
    if (m.confirmedRevision !== null) {
      return 'saved'
    }
    return 'local_only'
  }

  function emit(): void {
    cachedSnapshot = null
    for (const listener of listeners) {
      listener()
    }
  }

  function setStatus(next: SyncStatus): void {
    currentStatus = next
    emit()
  }

  function clearTimer(): void {
    if (timer !== undefined) {
      clearTimeout(timer)
      timer = undefined
    }
  }

  function scheduleFlush(delayMs = debounceMs): void {
    clearTimer()
    timer = setTimeout(() => {
      timer = undefined
      void flush()
    }, delayMs)
  }

  async function fetchRemoteState(): Promise<RemoteFetchResult> {
    try {
      const res = await fetchFn(stateUrl, {
        headers: authHeaders({}, getStorage()),
        credentials: 'same-origin',
      })
      if (!res.ok) {
        return {
          status: 'unavailable',
          httpStatus: res.status,
          reason: `HTTP ${res.status}`,
        }
      }
      const data = await res.json().catch(() => null)
      if (!data || typeof data !== 'object') {
        return { status: 'unavailable', reason: 'Risposta JSON non valida' }
      }
      const rev = typeof data.revision === 'number' ? data.revision : 0
      if (data.state === null || data.state === undefined) {
        return { status: 'absent', revision: 0 }
      }
      return {
        status: 'loaded',
        state: normalizePayload(data.state),
        revision: rev > 0 ? rev : 1,
        updatedAt: typeof data.updated_at === 'string' ? data.updated_at : null,
      }
    } catch (err) {
      return {
        status: 'unavailable',
        reason: err instanceof Error ? err.message : 'Rete non raggiungibile',
      }
    }
  }

  async function flush(options: { manual?: boolean; forceRevision?: number } = {}): Promise<boolean> {
    if (saving) return false
    if (meta.draftState === null || meta.draftSeq <= meta.confirmedSeq) {
      if (!meta.conflict && !meta.storageQuotaExceeded && meta.confirmedRevision !== null) {
        setStatus('saved')
      }
      return true
    }
    if (meta.conflict && options.forceRevision === undefined) {
      setStatus('needs_attention')
      return false
    }

    saving = true
    if (options.manual) {
      retryAttempt = 0
    }
    setStatus('syncing')

    const seqAtStart = meta.draftSeq
    const value = meta.draftState
    const expectedRevision =
      options.forceRevision !== undefined
        ? options.forceRevision
        : (meta.confirmedRevision ?? 0)

    let parsedState: unknown
    try {
      parsedState = JSON.parse(value)
    } catch {
      saving = false
      meta.lastError = {
        kind: 'permanent',
        message: 'Stato locale non serializzabile in JSON valido.',
      }
      persistMeta()
      setStatus('needs_attention')
      return false
    }

    try {
      const res = await fetchFn(stateUrl, {
        method: 'PUT',
        headers: authHeaders({ 'Content-Type': 'application/json' }, getStorage()),
        credentials: 'same-origin',
        keepalive: value.length < 60_000,
        body: JSON.stringify({
          state: parsedState,
          expected_revision: expectedRevision,
        }),
      })

      const data = await res.json().catch(() => null)

      if (res.ok) {
        if (!data || typeof data !== 'object' || typeof data.revision !== 'number') {
          throw new Error('Risposta server incompleta: revisione mancante')
        }
        retryAttempt = 0
        meta.confirmedState = value
        meta.confirmedRevision = data.revision
        meta.confirmedSeq = seqAtStart
        meta.conflict = null
        meta.lastSyncedAt =
          typeof data.updated_at === 'string' ? data.updated_at : new Date().toISOString()
        if (!meta.storageQuotaExceeded) {
          meta.lastError = null
        }

        const hasNewerDraft = meta.draftSeq > seqAtStart
        if (!hasNewerDraft) {
          meta.draftState = null
        }
        persistMeta()
        saving = false

        if (hasNewerDraft) {
          // Una nuova modifica C è arrivata mentre B era in volo: invia subito C.
          scheduleFlush(debounceMs)
          setStatus('syncing')
        } else if (meta.storageQuotaExceeded) {
          setStatus('needs_attention')
        } else {
          setStatus('saved')
        }
        return true
      }

      // Conflitto di revisione (OL-02)
      if (res.status === 409) {
        const remoteRevision =
          data && typeof data.current_revision === 'number' ? data.current_revision : 0
        const remoteState =
          data && data.current_state !== undefined && data.current_state !== null
            ? normalizePayload(data.current_state)
            : ''
        const remoteUpdatedAt =
          data && typeof data.updated_at === 'string' ? data.updated_at : null

        // Caso risposta persa: se lo stato remoto coincide esattamente con la bozza inviata,
        // possiamo confermare la revisione senza conflitto!
        if (remoteState && remoteState === value) {
          retryAttempt = 0
          meta.confirmedState = value
          meta.confirmedRevision = remoteRevision
          meta.confirmedSeq = seqAtStart
          meta.conflict = null
          meta.lastError = null
          if (meta.draftSeq === seqAtStart) {
            meta.draftState = null
          }
          persistMeta()
          saving = false
          setStatus(meta.draftState !== null ? 'syncing' : 'saved')
          if (meta.draftState !== null) scheduleFlush(debounceMs)
          return true
        }

        meta.conflict = {
          localState: value,
          remoteState,
          remoteRevision,
          remoteUpdatedAt,
          detectedAt: new Date().toISOString(),
        }
        meta.lastError = {
          kind: 'conflict',
          status: 409,
          code: 'revision_conflict',
          message:
            'Lo stato è stato modificato da un altro dispositivo. Scegli quale versione mantenere o esporta entrambe.',
        }
        persistMeta()
        saving = false
        clearTimer()
        setStatus('needs_attention')
        return false
      }

      // Dimensione oltre limite UTF-8 (OL-13)
      if (res.status === 413 || (data && data.code === 'state_too_large')) {
        meta.lastError = {
          kind: 'too_large',
          status: res.status,
          code: 'state_too_large',
          sizeBytes: typeof data?.size_bytes === 'number' ? data.size_bytes : undefined,
          maxBytes: typeof data?.max_bytes === 'number' ? data.max_bytes : undefined,
          message:
            (typeof data?.detail === 'string' && data.detail) ||
            'Lo stato supera il limite massimo consentito dal server. Riduci i dati o esporta un backup.',
        }
        persistMeta()
        saving = false
        clearTimer()
        setStatus('needs_attention')
        return false
      }

      // Errori permanenti (400/401/403/404/422): nessun retry automatico
      if (!isTransientHttpStatus(res.status)) {
        meta.lastError = {
          kind: 'permanent',
          status: res.status,
          message:
            (typeof data?.detail === 'string' && data.detail) ||
            `Errore server permanente (HTTP ${res.status}). Verifica configurazione o riprova manualmente.`,
        }
        persistMeta()
        saving = false
        clearTimer()
        setStatus('needs_attention')
        return false
      }

      // Errore HTTP transitorio (5xx, 408, 429)
      throw new Error(
        (typeof data?.detail === 'string' && data.detail) || `Errore temporaneo HTTP ${res.status}`,
      )
    } catch (err) {
      const message =
        err instanceof Error ? err.message : 'Server non raggiungibile, modifiche solo in locale'
      meta.lastError = {
        kind: 'transient',
        message,
      }
      persistMeta()
      saving = false

      if (retryAttempt < maxRetries) {
        retryAttempt += 1
        const delay = Math.min(maxRetryMs, baseRetryMs * Math.pow(2, retryAttempt - 1))
        setStatus('local_only')
        scheduleFlush(delay)
      } else {
        // Limite retry raggiunto: interrompi ciclo automatico, lascia ritentativo manuale.
        clearTimer()
        setStatus('local_only')
      }
      return false
    }
  }

  async function getItem(_name: string): Promise<string | null> {
    meta = loadMetaFromStorage()
    const store = getStorage()
    let legacyLocal: string | null = null
    try {
      legacyLocal = store ? store.getItem(STORAGE_KEY) : null
    } catch {
      legacyLocal = null
    }

    const remote = await fetchRemoteState()
    const hasUnsavedDraft = meta.draftState !== null && meta.draftSeq > meta.confirmedSeq

    if (hasUnsavedDraft) {
      const draft = meta.draftState!
      if (remote.status === 'loaded') {
        if (remote.state === draft) {
          meta.confirmedState = remote.state
          meta.confirmedRevision = remote.revision
          meta.confirmedSeq = meta.draftSeq
          meta.draftState = null
          meta.conflict = null
          meta.lastError = null
          meta.lastSyncedAt = remote.updatedAt ?? new Date().toISOString()
          persistActiveState(remote.state)
          persistMeta()
          setStatus(meta.storageQuotaExceeded ? 'needs_attention' : 'saved')
          return remote.state
        }

        const baseRev = meta.confirmedRevision
        if (baseRev !== null && remote.revision !== baseRev) {
          // Conflitto rilevato al rientro da offline: conserva entrambi gli stati.
          meta.conflict = {
            localState: draft,
            remoteState: remote.state,
            remoteRevision: remote.revision,
            remoteUpdatedAt: remote.updatedAt,
            detectedAt: new Date().toISOString(),
          }
          meta.lastError = {
            kind: 'conflict',
            status: 409,
            code: 'revision_conflict',
            message:
              'Sono presenti modifiche locali non sincronizzate e una versione remota più recente.',
          }
          persistMeta()
          setStatus('needs_attention')
          return draft
        }

        // Remoto ancora alla revisione attesa (o prima sincronizzazione senza conflitto):
        // conserva la bozza B e programma il push, MAI sovrascrivere con A!
        if (meta.confirmedRevision === null) {
          meta.confirmedRevision = remote.revision
        }
        persistMeta()
        setStatus('local_only')
        scheduleFlush(debounceMs)
        return draft
      }

      if (remote.status === 'absent') {
        meta.confirmedRevision = 0
        persistMeta()
        setStatus('local_only')
        scheduleFlush(debounceMs)
        return draft
      }

      // Remoto non disponibile: mantieni la bozza locale, NON avviare PUT ciechi.
      meta.lastError = {
        kind: 'transient',
        status: remote.httpStatus,
        message: `Server non disponibile (${remote.reason}). Le modifiche restano su questo dispositivo.`,
      }
      persistMeta()
      setStatus('local_only')
      return draft
    }

    // Nessuna bozza locale non confermata
    if (remote.status === 'loaded') {
      meta.confirmedState = remote.state
      meta.confirmedRevision = remote.revision
      meta.conflict = null
      meta.lastError = null
      meta.lastSyncedAt = remote.updatedAt ?? new Date().toISOString()
      persistActiveState(remote.state)
      persistMeta()
      setStatus(meta.storageQuotaExceeded ? 'needs_attention' : 'saved')
      return remote.state
    }

    if (remote.status === 'absent') {
      if (legacyLocal) {
        // Migrazione iniziale da sola cache locale (chiave storica conservata leggibile)
        meta.confirmedRevision = 0
        meta.draftSeq += 1
        meta.draftState = legacyLocal
        persistMeta()
        setStatus('local_only')
        scheduleFlush(debounceMs)
        return legacyLocal
      }
      meta.confirmedRevision = 0
      meta.confirmedState = null
      persistMeta()
      setStatus('saved')
      return null
    }

    // Remoto non disponibile (GET fallito): MAI trattare come stato remoto vuoto,
    // NON scatenare PUT di uno stato obsoleto.
    meta.lastError = {
      kind: 'transient',
      status: remote.httpStatus,
      message: `Server non disponibile (${remote.reason}). In uso la copia locale.`,
    }
    persistMeta()
    setStatus('local_only')
    return meta.confirmedState ?? legacyLocal
  }

  function setItem(_name: string, value: string): void {
    meta.draftSeq += 1
    meta.draftState = value
    // Se l'utente modifica di nuovo dopo un errore 413/permanente, rimuoviamo l'errore precedente
    // così può ritentare con il nuovo contenuto.
    if (meta.lastError && meta.lastError.kind !== 'conflict') {
      meta.lastError = null
    }
    const savedActive = persistActiveState(value)
    const savedMeta = persistMeta()
    retryAttempt = 0

    if (meta.conflict) {
      meta.conflict = { ...meta.conflict, localState: value }
      persistMeta()
      setStatus('needs_attention')
      return
    }

    if (!savedActive || !savedMeta) {
      // Quota esaurita: segnala esplicitamente senza promettere persistenza locale,
      // prova comunque a sincronizzare con il server.
      setStatus('needs_attention')
      scheduleFlush(debounceMs)
      return
    }

    setStatus('local_only')
    scheduleFlush(debounceMs)
  }

  function removeItem(_name: string): void {
    clearTimer()
    const store = getStorage()
    try {
      store?.removeItem(STORAGE_KEY)
      store?.removeItem(SYNC_META_KEY)
    } catch {
      // ignora
    }
    meta = defaultMeta()
    retryAttempt = 0
    setStatus('local_only')
  }

  async function acceptRemoteConflict(): Promise<string | null> {
    if (!meta.conflict) return null
    const remoteState = meta.conflict.remoteState
    const remoteRevision = meta.conflict.remoteRevision
    const remoteUpdatedAt = meta.conflict.remoteUpdatedAt

    meta.confirmedState = remoteState
    meta.confirmedRevision = remoteRevision
    meta.draftState = null
    meta.confirmedSeq = meta.draftSeq
    meta.conflict = null
    meta.lastError = null
    meta.lastSyncedAt = remoteUpdatedAt ?? new Date().toISOString()
    persistActiveState(remoteState)
    persistMeta()
    retryAttempt = 0
    setStatus(meta.storageQuotaExceeded ? 'needs_attention' : 'saved')
    deps.onRemoteStateAccepted?.(remoteState)
    return remoteState
  }

  async function keepLocalConflict(): Promise<boolean> {
    if (!meta.conflict) return false
    const targetRev = meta.conflict.remoteRevision
    const localState = meta.conflict.localState
    meta.draftState = localState
    if (meta.draftSeq <= meta.confirmedSeq) {
      meta.draftSeq = meta.confirmedSeq + 1
    }
    meta.conflict = null
    meta.lastError = null
    persistMeta()
    return flush({ manual: true, forceRevision: targetRev })
  }

  function retryNow(): Promise<boolean> {
    clearTimer()
    return flush({ manual: true })
  }

  function flushNow(): void {
    clearTimer()
    void flush()
  }

  function getSnapshot(): SyncSnapshot {
    if (!cachedSnapshot) {
      cachedSnapshot = {
        status: currentStatus,
        label: SYNC_STATUS_LABELS[currentStatus],
        hasUnsavedDraft: meta.draftState !== null && meta.draftSeq > meta.confirmedSeq,
        confirmedRevision: meta.confirmedRevision,
        conflict: meta.conflict,
        lastError: meta.lastError,
        storageQuotaExceeded: meta.storageQuotaExceeded,
        lastSyncedAt: meta.lastSyncedAt,
        retryAttempt,
        maxRetries,
      }
    }
    return cachedSnapshot
  }

  function subscribe(listener: () => void): () => void {
    listeners.add(listener)
    return () => {
      listeners.delete(listener)
    }
  }

  function dispose(): void {
    clearTimer()
    listeners.clear()
  }

  return {
    storage: { getItem, setItem, removeItem },
    flush,
    flushNow,
    retryNow,
    acceptRemoteConflict,
    keepLocalConflict,
    getSnapshot,
    subscribe,
    dispose,
    /** Esposto per diagnostica e test */
    _getMeta: (): SyncMeta => ({ ...meta }),
  }
}

export const omniLocalSync = createOmniLocalSyncAdapter()
export const omnilocalStorage = omniLocalSync.storage
export const flushOmniLocalSync = () => omniLocalSync.flushNow()
export const retryOmniLocalSync = () => omniLocalSync.retryNow()
export const getOmniLocalSyncSnapshot = () => omniLocalSync.getSnapshot()
export const subscribeOmniLocalSync = (listener: () => void) => omniLocalSync.subscribe(listener)

if (typeof window !== 'undefined') {
  window.addEventListener('pagehide', flushOmniLocalSync)
  window.addEventListener('beforeunload', flushOmniLocalSync)
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'hidden') flushOmniLocalSync()
  })
  window.addEventListener('online', () => {
    const snap = getOmniLocalSyncSnapshot()
    if (snap.hasUnsavedDraft && !snap.conflict && snap.lastError?.kind !== 'too_large' && snap.lastError?.kind !== 'permanent') {
      void retryOmniLocalSync()
    }
  })
}
