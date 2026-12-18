import test from 'node:test'
import assert from 'node:assert/strict'
import {
  createOmniLocalSyncAdapter,
  STORAGE_KEY,
  SYNC_META_KEY,
  type StorageLike,
} from '../src/lib/omnilocal.ts'

class MemoryStorage implements StorageLike {
  data = new Map<string, string>()
  quotaExceeded = false

  getItem(key: string): string | null {
    return this.data.has(key) ? this.data.get(key)! : null
  }
  setItem(key: string, value: string): void {
    if (this.quotaExceeded) {
      throw new Error('QuotaExceededError')
    }
    this.data.set(key, value)
  }
  removeItem(key: string): void {
    this.data.delete(key)
  }
}

function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

function wrapState(txCount: number, tag = 'v'): string {
  const transactions = Array.from({ length: txCount }, (_, i) => ({
    id: `${tag}-${i}`,
    date: '2026-12-01',
    description: `Movimento ${tag} #${i}`,
    amount: -10.5,
    currency: 'EUR',
    category: 'groceries',
    account: 'Revolut',
    source: 'manual',
  }))
  return JSON.stringify({ state: { transactions, budgets: [], categories: [], investments: [] }, version: 1 })
}

test('OL-01: remote A, local edit B, PUT 500, reopen with GET A preserves B (never overwritten)', async () => {
  const store = new MemoryStorage()
  const stateA = wrapState(1, 'A')
  const stateB = wrapState(2, 'B')
  let putCount = 0

  const adapter1 = createOmniLocalSyncAdapter({
    storage: store,
    debounceMs: 50,
    maxRetries: 0,
    fetchFn: async (_url, init) => {
      if (!init?.method || init.method === 'GET') {
        return jsonResponse({ state: JSON.parse(stateA), revision: 1, updated_at: '2026-12-18T08:00:00Z' })
      }
      putCount++
      return jsonResponse({ detail: 'Internal error' }, 500)
    },
  })

  const loaded = await adapter1.storage.getItem(STORAGE_KEY)
  assert.equal(loaded, stateA)
  assert.equal(adapter1.getSnapshot().status, 'saved')

  // Local edit B -> PUT fails with 500
  adapter1.storage.setItem(STORAGE_KEY, stateB)
  const ok = await adapter1.flush()
  assert.equal(ok, false)
  assert.equal(putCount, 1)
  assert.equal(adapter1.getSnapshot().status, 'local_only')
  assert.equal(adapter1.getSnapshot().hasUnsavedDraft, true)
  adapter1.dispose()

  // Reopen app: server still returns A (revision 1), local B MUST survive!
  const adapter2 = createOmniLocalSyncAdapter({
    storage: store,
    debounceMs: 50,
    fetchFn: async (_url, init) => {
      if (!init?.method || init.method === 'GET') {
        return jsonResponse({ state: JSON.parse(stateA), revision: 1, updated_at: '2026-12-18T08:00:00Z' })
      }
      return jsonResponse({ state: JSON.parse(stateB), revision: 2, updated_at: '2026-12-18T08:05:00Z' })
    },
  })

  const reopened = await adapter2.storage.getItem(STORAGE_KEY)
  assert.equal(reopened, stateB, 'Local draft B must survive reopen even when GET returns A')
  const synced = await adapter2.flush()
  assert.equal(synced, true)
  assert.equal(adapter2.getSnapshot().status, 'saved')
  assert.equal(adapter2.getSnapshot().confirmedRevision, 2)
  adapter2.dispose()
})

test('OL-01: failed GET is treated as unavailable (never triggers blind PUT of stale local data)', async () => {
  const store = new MemoryStorage()
  const legacy = wrapState(1, 'stale')
  store.setItem(STORAGE_KEY, legacy)
  let putCalls = 0

  const adapter = createOmniLocalSyncAdapter({
    storage: store,
    debounceMs: 10,
    fetchFn: async (_url, init) => {
      if (!init?.method || init.method === 'GET') {
        return jsonResponse({ detail: 'Service unavailable' }, 503)
      }
      putCalls++
      return jsonResponse({ state: JSON.parse(legacy), revision: 1 })
    },
  })

  const loaded = await adapter.storage.getItem(STORAGE_KEY)
  assert.equal(loaded, legacy)
  assert.equal(adapter.getSnapshot().status, 'local_only')
  await adapter.flush()
  assert.equal(putCalls, 0, 'GET failure must not schedule or send a PUT')
  adapter.dispose()
})

test('OL-01: delayed response to B never erases newer local edit C', async () => {
  const store = new MemoryStorage()
  const stateA = wrapState(1, 'A')
  const stateB = wrapState(2, 'B')
  const stateC = wrapState(3, 'C')

  let resolveFirstPut!: (r: Response) => void
  const putPayloads: Array<{ expected_revision: number; count: number }> = []

  const adapter = createOmniLocalSyncAdapter({
    storage: store,
    debounceMs: 10,
    fetchFn: async (_url, init) => {
      if (!init?.method || init.method === 'GET') {
        return jsonResponse({ state: JSON.parse(stateA), revision: 1 })
      }
      const parsed = JSON.parse(String(init.body))
      putPayloads.push({
        expected_revision: parsed.expected_revision,
        count: parsed.state.state.transactions.length,
      })
      if (putPayloads.length === 1) {
        return new Promise<Response>((resolve) => {
          resolveFirstPut = resolve
        })
      }
      return jsonResponse({ state: parsed.state, revision: 3, updated_at: '2026-12-18T09:01:00Z' })
    },
  })

  await adapter.storage.getItem(STORAGE_KEY)
  adapter.storage.setItem(STORAGE_KEY, stateB)
  const flushB = adapter.flush()

  // While B is in flight, user makes edit C
  adapter.storage.setItem(STORAGE_KEY, stateC)

  // Now server responds to B with revision 2
  resolveFirstPut(jsonResponse({ state: JSON.parse(stateB), revision: 2, updated_at: '2026-12-18T09:00:00Z' }))
  await flushB

  assert.equal(adapter.getSnapshot().confirmedRevision, 2)
  assert.equal(adapter.getSnapshot().hasUnsavedDraft, true, 'C must remain queued as unsaved draft')

  // Flush C -> must send expected_revision=2 and C payload
  const okC = await adapter.flush()
  assert.equal(okC, true)
  assert.equal(adapter.getSnapshot().confirmedRevision, 3)
  assert.equal(adapter.getSnapshot().status, 'saved')
  assert.deepEqual(putPayloads, [
    { expected_revision: 1, count: 2 },
    { expected_revision: 2, count: 3 },
  ])
  adapter.dispose()
})

test('OL-01 & OL-13: permanent 400 and 413 stop immediately with needs_attention and preserve draft', async () => {
  for (const status of [400, 413] as const) {
    const store = new MemoryStorage()
    const stateB = wrapState(2, `err-${status}`)
    let putCalls = 0

    const adapter = createOmniLocalSyncAdapter({
      storage: store,
      debounceMs: 10,
      maxRetries: 3,
      fetchFn: async (_url, init) => {
        if (!init?.method || init.method === 'GET') {
          return jsonResponse({ state: null, revision: 0 })
        }
        putCalls++
        if (status === 413) {
          return jsonResponse(
            { detail: 'Stato troppo grande', code: 'state_too_large', size_bytes: 500, max_bytes: 100 },
            413,
          )
        }
        return jsonResponse({ detail: 'Bad request' }, 400)
      },
    })

    await adapter.storage.getItem(STORAGE_KEY)
    adapter.storage.setItem(STORAGE_KEY, stateB)
    const ok = await adapter.flush()
    assert.equal(ok, false)
    assert.equal(putCalls, 1)

    const snap = adapter.getSnapshot()
    assert.equal(snap.status, 'needs_attention')
    assert.equal(snap.label, 'Da risolvere')
    assert.equal(snap.hasUnsavedDraft, true)
    assert.equal(snap.lastError?.kind, status === 413 ? 'too_large' : 'permanent')
    if (status === 413) {
      assert.equal(snap.lastError?.sizeBytes, 500)
      assert.equal(snap.lastError?.maxBytes, 100)
    }
    adapter.dispose()
  }
})

test('OL-01: transient offline errors use bounded backoff and stop after maxRetries (no infinite loop)', async (t) => {
  t.mock.timers.enable({ apis: ['setTimeout'] })
  const store = new MemoryStorage()
  let putCalls = 0

  const adapter = createOmniLocalSyncAdapter({
    storage: store,
    debounceMs: 100,
    baseRetryMs: 1000,
    maxRetryMs: 4000,
    maxRetries: 3,
    fetchFn: async (_url, init) => {
      if (!init?.method || init.method === 'GET') {
        return jsonResponse({ state: null, revision: 0 })
      }
      putCalls++
      throw new Error('Network offline')
    },
  })

  await adapter.storage.getItem(STORAGE_KEY)
  adapter.storage.setItem(STORAGE_KEY, wrapState(1, 'offline'))

  // Initial debounced flush (100ms) -> fail 1 -> retry scheduled in 1000ms
  t.mock.timers.tick(100)
  await Promise.resolve()
  await Promise.resolve()
  assert.equal(putCalls, 1)

  // Retry 1 (1000ms) -> fail 2 -> retry scheduled in 2000ms
  t.mock.timers.tick(1000)
  await Promise.resolve()
  await Promise.resolve()
  assert.equal(putCalls, 2)

  // Retry 2 (2000ms) -> fail 3 -> retry scheduled in 4000ms
  t.mock.timers.tick(2000)
  await Promise.resolve()
  await Promise.resolve()
  assert.equal(putCalls, 3)

  // Retry 3 (4000ms) -> fail 4 -> maxRetries reached, NO further retries!
  t.mock.timers.tick(4000)
  await Promise.resolve()
  await Promise.resolve()
  assert.equal(putCalls, 4)

  // Advance a long time: must stay at 4 (no infinite loop)
  t.mock.timers.tick(60_000)
  await Promise.resolve()
  assert.equal(putCalls, 4)
  assert.equal(adapter.getSnapshot().status, 'local_only')
  adapter.dispose()
})

test('OL-01: localStorage quota exceeded does not promise local persistence and surfaces needs_attention', async () => {
  const store = new MemoryStorage()
  store.quotaExceeded = true

  const adapter = createOmniLocalSyncAdapter({
    storage: store,
    debounceMs: 10,
    fetchFn: async (_url, init) => {
      if (!init?.method || init.method === 'GET') {
        return jsonResponse({ state: null, revision: 0 })
      }
      return jsonResponse({ state: JSON.parse(String(init.body)).state, revision: 1 })
    },
  })

  await adapter.storage.getItem(STORAGE_KEY)
  adapter.storage.setItem(STORAGE_KEY, wrapState(5, 'quota'))
  const snap = adapter.getSnapshot()
  assert.equal(snap.storageQuotaExceeded, true)
  assert.equal(snap.status, 'needs_attention')
  assert.equal(snap.lastError?.kind, 'quota')
  adapter.dispose()
})

test('OL-02: 409 conflict preserves both states, never auto-merges, supports acceptRemote and keepLocal', async () => {
  const store = new MemoryStorage()
  const stateBase = wrapState(1, 'base')
  const stateLocal = wrapState(2, 'local')
  const stateRemote = wrapState(3, 'remote')
  let lastExpectedRev: number | null = null

  const adapter = createOmniLocalSyncAdapter({
    storage: store,
    debounceMs: 10,
    fetchFn: async (_url, init) => {
      if (!init?.method || init.method === 'GET') {
        return jsonResponse({ state: JSON.parse(stateBase), revision: 1 })
      }
      const parsed = JSON.parse(String(init.body))
      lastExpectedRev = parsed.expected_revision
      if (parsed.expected_revision === 1) {
        return jsonResponse(
          {
            detail: 'Conflitto di revisione',
            code: 'revision_conflict',
            expected_revision: 1,
            current_revision: 2,
            updated_at: '2026-12-18T09:10:00Z',
            current_state: JSON.parse(stateRemote),
          },
          409,
        )
      }
      return jsonResponse({ state: parsed.state, revision: 3, updated_at: '2026-12-18T09:11:00Z' })
    },
  })

  await adapter.storage.getItem(STORAGE_KEY)
  adapter.storage.setItem(STORAGE_KEY, stateLocal)
  const ok = await adapter.flush()
  assert.equal(ok, false)

  const snap = adapter.getSnapshot()
  assert.equal(snap.status, 'needs_attention')
  assert.ok(snap.conflict)
  assert.equal(snap.conflict.localState, stateLocal)
  assert.equal(snap.conflict.remoteState, stateRemote)
  assert.equal(snap.conflict.remoteRevision, 2)

  // User chooses to keep local -> sends expected_revision=2 and advances to 3
  const forced = await adapter.keepLocalConflict()
  assert.equal(forced, true)
  assert.equal(lastExpectedRev, 2)
  assert.equal(adapter.getSnapshot().status, 'saved')
  assert.equal(adapter.getSnapshot().confirmedRevision, 3)
  assert.equal(adapter.getSnapshot().conflict, null)
  adapter.dispose()
})

test('OL-01: large synthetic import (2500 transactions) persists, recovers and syncs cleanly', async () => {
  const store = new MemoryStorage()
  const bigState = wrapState(2500, 'big')

  const adapter = createOmniLocalSyncAdapter({
    storage: store,
    debounceMs: 10,
    fetchFn: async (_url, init) => {
      if (!init?.method || init.method === 'GET') {
        return jsonResponse({ state: null, revision: 0 })
      }
      const parsed = JSON.parse(String(init.body))
      return jsonResponse({ state: parsed.state, revision: 1, updated_at: '2026-12-18T09:20:00Z' })
    },
  })

  await adapter.storage.getItem(STORAGE_KEY)
  adapter.storage.setItem(STORAGE_KEY, bigState)
  assert.equal(store.getItem(STORAGE_KEY), bigState, 'Legacy key remains readable')
  assert.ok(store.getItem(SYNC_META_KEY), 'Durable sync metadata persisted')

  const ok = await adapter.flush()
  assert.equal(ok, true)
  assert.equal(adapter.getSnapshot().status, 'saved')
  assert.equal(adapter.getSnapshot().confirmedRevision, 1)
  adapter.dispose()
})

test('OL-02: lost response auto-confirms when 409 current_state matches draft', async () => {
  const store = new MemoryStorage()
  const stateBase = wrapState(1, 'base')
  const stateB = wrapState(2, 'lost-resp')

  const adapter = createOmniLocalSyncAdapter({
    storage: store,
    debounceMs: 10,
    fetchFn: async (_url, init) => {
      if (!init?.method || init.method === 'GET') {
        return jsonResponse({ state: JSON.parse(stateBase), revision: 1 })
      }
      return jsonResponse(
        {
          detail: 'Conflitto di revisione',
          code: 'revision_conflict',
          expected_revision: 1,
          current_revision: 2,
          updated_at: '2026-12-18T09:30:00Z',
          current_state: JSON.parse(stateB),
        },
        409,
      )
    },
  })

  await adapter.storage.getItem(STORAGE_KEY)
  adapter.storage.setItem(STORAGE_KEY, stateB)
  const ok = await adapter.flush()
  assert.equal(ok, true)
  assert.equal(adapter.getSnapshot().status, 'saved')
  assert.equal(adapter.getSnapshot().confirmedRevision, 2)
  assert.equal(adapter.getSnapshot().conflict, null)
  adapter.dispose()
})

test('OL-02: conflict after offline detected on reopen and resolved via acceptRemoteConflict', async () => {
  const store = new MemoryStorage()
  const stateBase = wrapState(1, 'base')
  const stateLocal = wrapState(2, 'offline-local')
  const stateRemote = wrapState(4, 'remote-newer')

  // Session 1: load rev 1, go offline, edit locally
  const adapter1 = createOmniLocalSyncAdapter({
    storage: store,
    debounceMs: 10,
    maxRetries: 0,
    fetchFn: async (_url, init) => {
      if (!init?.method || init.method === 'GET') {
        return jsonResponse({ state: JSON.parse(stateBase), revision: 1 })
      }
      throw new Error('Offline')
    },
  })
  await adapter1.storage.getItem(STORAGE_KEY)
  adapter1.storage.setItem(STORAGE_KEY, stateLocal)
  await adapter1.flush()
  adapter1.dispose()

  // Session 2: reopen online while server is now at rev 2 with stateRemote
  let acceptedRaw = ''
  const adapter2 = createOmniLocalSyncAdapter({
    storage: store,
    debounceMs: 10,
    onRemoteStateAccepted: (s) => {
      acceptedRaw = s
    },
    fetchFn: async () => jsonResponse({ state: JSON.parse(stateRemote), revision: 2, updated_at: '2026-12-18T09:40:00Z' }),
  })

  const reopened = await adapter2.storage.getItem(STORAGE_KEY)
  assert.equal(reopened, stateLocal, 'Local offline draft preserved until user resolves conflict')
  const snap = adapter2.getSnapshot()
  assert.equal(snap.status, 'needs_attention')
  assert.ok(snap.conflict)
  assert.equal(snap.conflict.remoteRevision, 2)
  assert.equal(snap.conflict.remoteState, stateRemote)

  const resolved = await adapter2.acceptRemoteConflict()
  assert.equal(resolved, stateRemote)
  assert.equal(acceptedRaw, stateRemote)
  assert.equal(adapter2.getSnapshot().status, 'saved')
  assert.equal(adapter2.getSnapshot().confirmedRevision, 2)
  assert.equal(adapter2.getSnapshot().conflict, null)
  adapter2.dispose()
})

