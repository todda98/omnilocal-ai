import { useEffect, useRef } from 'react'
import { create } from 'zustand'
import { useAuth } from './auth'
import { useStore } from './store'
import { pullAll, pushAll } from './lib/sync'
import { isCloudEnabled } from './lib/supabase'

export type SyncState = 'idle' | 'syncing' | 'saved' | 'error' | 'offline'

interface SyncStatus {
  state: SyncState
  lastError: string | null
  set: (state: SyncState, err?: string | null) => void
}

export const useSyncStatus = create<SyncStatus>((set) => ({
  state: isCloudEnabled ? 'idle' : 'offline',
  lastError: null,
  set: (state, err = null) => set({ state, lastError: err }),
}))

/**
 * Keeps the local store and the cloud in sync (local-first):
 *  - on login: pull cloud data, or seed the cloud from local for new accounts
 *  - on local changes: debounced mirror push to the cloud
 *  - on logout: reset to defaults
 * Mounted once, near the app root.
 */
export function useCloudSync() {
  const userId = useAuth((s) => s.user?.id ?? null)
  const setStatus = useSyncStatus((s) => s.set)

  const hydratingRef = useRef(false)
  const prevUserRef = useRef<string | null>(null)
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  // Handle login / logout transitions.
  useEffect(() => {
    if (!isCloudEnabled) return

    const prev = prevUserRef.current
    prevUserRef.current = userId

    if (userId && userId !== prev) {
      // Logged in: load cloud data (or seed from local if the account is empty).
      hydratingRef.current = true
      setStatus('syncing')
      pullAll(userId)
        .then(async (snap) => {
          if (snap) {
            useStore.getState().hydrate(snap)
          } else {
            const s = useStore.getState()
            await pushAll(userId, {
              transactions: s.transactions,
              categories: s.categories,
              budgets: s.budgets,
              investments: s.investments,
            })
          }
          setStatus('saved')
        })
        .catch((e) => setStatus('error', String(e?.message ?? e)))
        .finally(() => {
          hydratingRef.current = false
        })
    } else if (!userId && prev) {
      // Logged out: clear local data.
      useStore.getState().resetLocal()
      setStatus('idle')
    }
  }, [userId, setStatus])

  // Debounced push on any local data change while logged in.
  useEffect(() => {
    if (!isCloudEnabled) return

    const unsub = useStore.subscribe((state, prevState) => {
      if (!useAuth.getState().user) return
      if (hydratingRef.current) return
      const changed =
        state.transactions !== prevState.transactions ||
        state.categories !== prevState.categories ||
        state.budgets !== prevState.budgets ||
        state.investments !== prevState.investments
      if (!changed) return

      if (timerRef.current) clearTimeout(timerRef.current)
      setStatus('syncing')
      timerRef.current = setTimeout(() => {
        const uid = useAuth.getState().user?.id
        if (!uid) return
        const s = useStore.getState()
        pushAll(uid, {
          transactions: s.transactions,
          categories: s.categories,
          budgets: s.budgets,
          investments: s.investments,
        })
          .then(() => setStatus('saved'))
          .catch((e) => setStatus('error', String(e?.message ?? e)))
      }, 1200)
    })

    return () => {
      unsub()
      if (timerRef.current) clearTimeout(timerRef.current)
    }
  }, [setStatus])
}
