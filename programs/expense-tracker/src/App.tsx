import { useState } from 'react'
import { Dashboard } from './components/Dashboard'
import { Transactions } from './components/Transactions'
import { ImportView } from './components/ImportView'
import { Budgets } from './components/Budgets'
import { Settings } from './components/Settings'
import { Investments } from './components/Investments'
import { NetWorth } from './components/NetWorth'
import { AccountBar } from './components/AccountBar'
import { OmniSyncBar } from './components/OmniSyncBar'
import { useCloudSync } from './useCloudSync'
import { useTheme } from './theme'

type View =
  | 'dashboard'
  | 'networth'
  | 'transactions'
  | 'investments'
  | 'import'
  | 'budgets'
  | 'settings'

const NAV: { id: View; label: string; icon: string }[] = [
  { id: 'dashboard', label: 'Panoramica', icon: '◎' },
  { id: 'networth', label: 'Patrimonio', icon: '◆' },
  { id: 'transactions', label: 'Movimenti', icon: '≣' },
  { id: 'investments', label: 'Investimenti', icon: '↗' },
  { id: 'import', label: 'Importa', icon: '↓' },
  { id: 'budgets', label: 'Budget', icon: '◈' },
  { id: 'settings', label: 'Impostazioni', icon: '⚙' },
]

export default function App() {
  const [view, setView] = useState<View>('dashboard')
  useCloudSync()
  const { theme, toggle } = useTheme()

  return (
    <div className="min-h-full pb-20 sm:pb-0">
      <header className="sticky top-0 z-20 border-b border-line bg-canvas/80 backdrop-blur-xl">
        <div className="mx-auto flex max-w-5xl items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-2.5">
            <span className="flex h-7 w-7 items-center justify-center rounded-md bg-fg text-canvas text-sm font-bold">
              €
            </span>
            <h1 className="text-[15px] font-semibold tracking-tight">Spese</h1>
          </div>

          {/* Desktop tabs. The active one is marked by a rule sitting on the
              header's own bottom border, so the chrome adds no extra shapes. */}
          <nav className="hidden items-center gap-5 self-stretch sm:flex">
            {NAV.map((item) => (
              <button
                key={item.id}
                onClick={() => setView(item.id)}
                className={`-mb-3 border-b-2 pb-3 pt-1 text-[13px] font-medium transition ${
                  view === item.id
                    ? 'border-fg text-fg'
                    : 'border-transparent text-muted hover:text-fg'
                }`}
              >
                {item.label}
              </button>
            ))}
          </nav>

          <div className="flex items-center gap-2">
            <OmniSyncBar />
            <button
              onClick={toggle}
              title={theme === 'dark' ? 'Tema chiaro' : 'Tema scuro'}
              className="flex h-8 w-8 items-center justify-center rounded-md border border-line text-muted hover:text-fg"
            >
              {theme === 'dark' ? '☀' : '☾'}
            </button>
            <AccountBar />
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-5xl px-4 py-6">
        {view === 'dashboard' && <Dashboard onGoImport={() => setView('import')} />}
        {view === 'networth' && <NetWorth onGoImport={() => setView('import')} />}
        {view === 'transactions' && <Transactions onGoImport={() => setView('import')} />}
        {view === 'investments' && <Investments onGoImport={() => setView('import')} />}
        {view === 'import' && <ImportView />}
        {view === 'budgets' && <Budgets />}
        {view === 'settings' && <Settings />}
      </main>

      {/* Mobile bottom tab bar */}
      <nav className="fixed inset-x-0 bottom-0 z-20 border-t border-line bg-canvas/90 backdrop-blur-xl sm:hidden">
        <div className="mx-auto flex max-w-5xl items-stretch justify-around">
          {NAV.map((item) => (
            <button
              key={item.id}
              onClick={() => setView(item.id)}
              className={`flex flex-1 flex-col items-center gap-0.5 py-2.5 text-[11px] font-medium transition ${
                view === item.id ? 'text-fg' : 'text-faint'
              }`}
            >
              <span className="text-lg leading-none">{item.icon}</span>
              {item.label}
            </button>
          ))}
        </div>
      </nav>
    </div>
  )
}
