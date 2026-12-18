import { useState } from 'react'
import { createPortal } from 'react-dom'
import { useAuth } from '../auth'
import { Button, Notice, inputCls } from './ui'

type Mode = 'signin' | 'signup' | 'magic'

export function AuthModal({ onClose }: { onClose: () => void }) {
  const { signInWithPassword, signUp, signInWithMagicLink, signInWithGoogle } = useAuth()
  const [mode, setMode] = useState<Mode>('signin')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [info, setInfo] = useState<string | null>(null)

  async function submit(e: React.FormEvent) {
    e.preventDefault()
    setError(null)
    setInfo(null)
    setBusy(true)
    try {
      if (mode === 'magic') {
        const { error } = await signInWithMagicLink(email)
        if (error) setError(error)
        else setInfo('Ti abbiamo inviato un link di accesso via email. Controlla la posta.')
      } else if (mode === 'signup') {
        const { error, needsConfirm } = await signUp(email, password)
        if (error) setError(error)
        else if (needsConfirm) setInfo('Registrazione avvenuta! Conferma la tua email dal link che ti abbiamo inviato.')
        else onClose()
      } else {
        const { error } = await signInWithPassword(email, password)
        if (error) setError(error)
        else onClose()
      }
    } finally {
      setBusy(false)
    }
  }

  // Rendered into <body>. The modal is mounted from the account bar, which
  // lives inside a header carrying backdrop-blur — and a blurred ancestor
  // becomes the containing block for `fixed` children, so `inset-0` would
  // resolve to the 66px-tall header instead of the viewport, centring the
  // panel on the header and pushing its top (with the Google button) off
  // screen. The portal takes it out of that ancestor entirely.
  return createPortal(
    <div
      className="fixed inset-0 z-50 flex items-center justify-center overflow-y-auto bg-black/50 p-4 backdrop-blur-sm"
      onClick={onClose}
    >
      <div
        className="w-full max-w-sm rounded-lg border border-line bg-surface p-6 shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mb-1 flex items-center justify-between">
          <h2 className="text-lg font-semibold">{mode === 'signup' ? 'Crea account' : 'Accedi'}</h2>
          <button onClick={onClose} className="rounded-md px-2 py-1 text-faint hover:text-fg">
            ✕
          </button>
        </div>
        <p className="mb-5 text-sm text-muted">
          Accedi per sincronizzare le tue spese su tutti i dispositivi. Senza account puoi
          comunque usare l'app: i dati restano su questo browser.
        </p>

        <button
          onClick={async () => {
            setError(null)
            const { error } = await signInWithGoogle()
            if (error) setError(error)
          }}
          className="mb-4 flex w-full items-center justify-center gap-2 rounded-md border border-line px-4 py-2.5 text-sm font-medium hover:bg-surface2"
        >
          <span className="font-bold text-[#4285F4]">G</span> Continua con Google
        </button>

        <div className="mb-4 flex items-center gap-3 text-xs text-faint">
          <span className="h-px flex-1 bg-line" />
          oppure
          <span className="h-px flex-1 bg-line" />
        </div>

        <form onSubmit={submit} className="space-y-3">
          <input type="email" required placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} className={`${inputCls} w-full`} />
          {mode !== 'magic' && (
            <input type="password" required placeholder="Password" value={password} onChange={(e) => setPassword(e.target.value)} className={`${inputCls} w-full`} />
          )}

          {error && <Notice tone="error">{error}</Notice>}
          {info && <Notice tone="success">{info}</Notice>}

          <Button type="submit" disabled={busy} className="w-full">
            {busy ? 'Attendere…' : mode === 'signup' ? 'Crea account' : mode === 'magic' ? 'Invia link di accesso' : 'Accedi'}
          </Button>
        </form>

        <div className="mt-4 space-y-1.5 text-center text-sm text-muted">
          {mode === 'signin' && (
            <>
              <button className="hover:text-fg" onClick={() => setMode('signup')}>
                Non hai un account? <span className="font-medium text-fg">Registrati</span>
              </button>
              <br />
              <button className="hover:text-fg" onClick={() => setMode('magic')}>
                Accedi con link via email (senza password)
              </button>
            </>
          )}
          {mode === 'signup' && (
            <button className="hover:text-fg" onClick={() => setMode('signin')}>
              Hai già un account? <span className="font-medium text-fg">Accedi</span>
            </button>
          )}
          {mode === 'magic' && (
            <button className="hover:text-fg" onClick={() => setMode('signin')}>
              ← Torna all'accesso con password
            </button>
          )}
        </div>
      </div>
    </div>,
    document.body,
  )
}
