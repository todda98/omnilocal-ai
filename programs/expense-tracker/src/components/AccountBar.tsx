import { useState } from 'react'
import { useAuth } from '../auth'
import { isCloudEnabled } from '../lib/supabase'
import { useSyncStatus } from '../useCloudSync'
import { AuthModal } from './AuthModal'
import { Button } from './ui'

export function AccountBar() {
  const user = useAuth((s) => s.user)
  const loading = useAuth((s) => s.loading)
  const signOut = useAuth((s) => s.signOut)
  const syncState = useSyncStatus((s) => s.state)
  const [showAuth, setShowAuth] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)

  if (!isCloudEnabled) {
    return (
      <span className="hidden text-xs text-faint sm:inline" title="Configura Supabase per abilitare login e sync">
        offline
      </span>
    )
  }

  if (loading) return <span className="text-xs text-faint">…</span>

  if (!user) {
    return (
      <>
        <Button onClick={() => setShowAuth(true)}>Accedi</Button>
        {showAuth && <AuthModal onClose={() => setShowAuth(false)} />}
      </>
    )
  }

  return (
    <div className="relative flex items-center gap-2">
      <SyncBadge state={syncState} />
      <button
        onClick={() => setMenuOpen((o) => !o)}
        className="flex h-8 w-8 items-center justify-center rounded-md bg-fg text-canvas text-sm font-semibold"
        title={user.email ?? undefined}
      >
        {(user.email ?? '?')[0]?.toUpperCase()}
      </button>
      {menuOpen && (
        <>
          <div className="fixed inset-0 z-20" onClick={() => setMenuOpen(false)} />
          <div className="absolute right-0 top-full z-30 mt-2 w-52 overflow-hidden rounded-md border border-line bg-surface shadow-lg">
            <div className="border-b border-line px-3 py-2.5">
              <p className="truncate text-sm font-medium">{user.email}</p>
              <p className="text-xs text-faint">Dati sincronizzati</p>
            </div>
            <button
              onClick={() => {
                setMenuOpen(false)
                signOut()
              }}
              className="block w-full px-3 py-2.5 text-left text-sm hover:bg-surface2"
            >
              Esci
            </button>
          </div>
        </>
      )}
    </div>
  )
}

function SyncBadge({ state }: { state: string }) {
  const map: Record<string, { label: string; cls: string }> = {
    syncing: { label: 'Salvataggio…', cls: 'text-faint' },
    saved: { label: 'Sincronizzato', cls: 'text-positive' },
    error: { label: 'Errore sync', cls: 'text-negative' },
    idle: { label: '', cls: '' },
    offline: { label: '', cls: '' },
  }
  const s = map[state] ?? map.idle
  if (!s.label) return null
  return <span className={`hidden text-xs sm:inline ${s.cls}`}>{s.label}</span>
}
