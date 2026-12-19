import { StrictMode, Component, type ErrorInfo, type ReactNode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import 'katex/dist/katex.min.css'
import App from './App.tsx'
import { installApiTokenFetch, getApiToken, setApiToken } from './lib/token'
import { isCapacitorNative } from './lib/server'
import { I18nProvider } from './lib/i18n'
import { initTheme } from './lib/theme'

initTheme()

installApiTokenFetch()

// Spec Fase 2: al primo avvio la web UI servita dal server stesso recupera
// automaticamente il token API auto-generato (endpoint /api/local-token,
// visibile solo dal loopback del server). L'APK Capacitor e i client remoti
// usano QR pairing o inserimento manuale.
async function bootstrapLocalApiToken(): Promise<void> {
  if (
    isCapacitorNative() ||
    typeof window === 'undefined' ||
    (window.location.hostname !== 'localhost' && window.location.hostname !== '127.0.0.1')
  ) {
    return
  }
  const ctrl = new AbortController()
  const timer = window.setTimeout(() => ctrl.abort(), 2500)
  try {
    const r = await fetch('/api/local-token', { signal: ctrl.signal })
    if (r.ok) {
      const data = await r.json().catch(() => null)
      if (data && typeof data.token === 'string' && data.token && data.token !== getApiToken()) {
        setApiToken(data.token)
      }
    }
  } catch {
    /* server offline o nessun token locale */
  } finally {
    window.clearTimeout(timer)
  }
}

// PWA: su loopback locale (127.0.0.1 / localhost / OmniLocal.exe WebView2)
// disabilita e rimuove il Service Worker per evitare cache UI stantie dopo gli aggiornamenti.
if (import.meta.env.PROD && 'serviceWorker' in navigator) {
  const isLoopback =
    typeof window !== 'undefined' &&
    (window.location.hostname === '127.0.0.1' || window.location.hostname === 'localhost');
  window.addEventListener('load', () => {
    if (isLoopback) {
      navigator.serviceWorker
        .getRegistrations()
        .then(regs => Promise.all(regs.map(r => r.unregister())))
        .catch(() => {})
      if ('caches' in window) {
        caches
          .keys()
          .then(keys => Promise.all(keys.filter(k => k.startsWith('omnilocal-')).map(k => caches.delete(k))))
          .catch(() => {})
      }
      return
    }
    navigator.serviceWorker
      .register(`${import.meta.env.BASE_URL}sw.js`)
      .then(reg => { void reg.update().catch(() => {}) })
      .catch(() => {})
  })
}

interface Props {
  children: ReactNode
}

interface State {
  hasError: boolean
  error: Error | null
}

class ErrorBoundary extends Component<Props, State> {
  public state: State = {
    hasError: false,
    error: null
  }

  public static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error }
  }

  public componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    console.error('OmniLocal Uncaught Error:', error, errorInfo)
  }

  public render() {
    if (this.state.hasError) {
      return (
        <div className="min-h-screen bg-zinc-950 text-zinc-100 flex items-center justify-center p-6">
          <div className="max-w-md w-full rounded-2xl border border-white/[0.08] bg-zinc-900/90 p-6 shadow-2xl backdrop-blur-xl space-y-5 text-center">
            <div className="h-12 w-12 rounded-2xl bg-amber-500/10 border border-amber-500/20 text-amber-400 mx-auto flex items-center justify-center text-xl font-bold">
              !
            </div>
            <div className="space-y-1">
              <h2 className="text-lg font-bold text-zinc-100">Centro di Ripristino OmniLocal</h2>
              <p className="text-xs text-zinc-400">
                Si è verificato un errore imprevisto durante il rendering dell'interfaccia.
              </p>
            </div>

            {this.state.error && (
              <div className="p-3 rounded-xl bg-black/60 border border-zinc-800 text-[11px] font-mono text-red-300 text-left overflow-x-auto max-h-32">
                {this.state.error.message}
              </div>
            )}

            <div className="flex flex-col gap-2 pt-2">
              <button
                type="button"
                onClick={() => window.location.reload()}
                className="w-full py-2.5 px-4 rounded-xl bg-purple-600 hover:bg-purple-500 text-white text-xs font-semibold shadow-md active:scale-95 transition-all"
              >
                Ricarica Applicazione
              </button>
              <button
                type="button"
                onClick={() => {
                  localStorage.clear();
                  window.location.reload();
                }}
                className="w-full py-2.5 px-4 rounded-xl bg-zinc-800 hover:bg-zinc-700 text-zinc-300 text-xs font-medium active:scale-95 transition-all"
              >
                Ripristina Impostazioni Predefinite & Cache
              </button>
            </div>
          </div>
        </div>
      )
    }

    return this.props.children
  }
}

void bootstrapLocalApiToken().finally(() => {
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <ErrorBoundary>
        <I18nProvider>
          <App />
        </I18nProvider>
      </ErrorBoundary>
    </StrictMode>,
  )
})
