import { create } from 'zustand'
import type { Session, User } from '@supabase/supabase-js'
import { supabase, isCloudEnabled } from './lib/supabase'

interface AuthState {
  session: Session | null
  user: User | null
  /** True until the initial session check has resolved. */
  loading: boolean
  signInWithPassword: (email: string, password: string) => Promise<{ error?: string }>
  signUp: (email: string, password: string) => Promise<{ error?: string; needsConfirm?: boolean }>
  signInWithMagicLink: (email: string) => Promise<{ error?: string }>
  signInWithGoogle: () => Promise<{ error?: string }>
  signOut: () => Promise<void>
}

export const useAuth = create<AuthState>(() => ({
  session: null,
  user: null,
  loading: isCloudEnabled,

  signInWithPassword: async (email, password) => {
    if (!supabase) return { error: 'Cloud non configurato' }
    const { error } = await supabase.auth.signInWithPassword({ email, password })
    return error ? { error: translateError(error.message) } : {}
  },

  signUp: async (email, password) => {
    if (!supabase) return { error: 'Cloud non configurato' }
    const { data, error } = await supabase.auth.signUp({ email, password })
    if (error) return { error: translateError(error.message) }
    // When email confirmation is on, there is no active session yet.
    return { needsConfirm: !data.session }
  },

  signInWithMagicLink: async (email) => {
    if (!supabase) return { error: 'Cloud non configurato' }
    const { error } = await supabase.auth.signInWithOtp({
      email,
      options: { emailRedirectTo: window.location.origin },
    })
    return error ? { error: translateError(error.message) } : {}
  },

  signInWithGoogle: async () => {
    if (!supabase) return { error: 'Cloud non configurato' }
    const { error } = await supabase.auth.signInWithOAuth({
      provider: 'google',
      options: { redirectTo: window.location.origin },
    })
    return error ? { error: translateError(error.message) } : {}
  },

  signOut: async () => {
    if (!supabase) return
    await supabase.auth.signOut()
  },
}))

// Wire Supabase auth state into the store (runs once at module load).
if (supabase) {
  supabase.auth.getSession().then(({ data }) => {
    useAuth.setState({ session: data.session, user: data.session?.user ?? null, loading: false })
  })
  supabase.auth.onAuthStateChange((_event, session) => {
    useAuth.setState({ session, user: session?.user ?? null, loading: false })
  })
}

function translateError(msg: string): string {
  const m = msg.toLowerCase()
  // Supabase returns this both for a wrong password and for an address that
  // was never registered, so the message has to cover both without implying
  // which — and point at the two ways in that need no password.
  if (m.includes('invalid login credentials'))
    return 'Email o password non corretti. Se non ricordi la password o non hai un account, usa "Continua con Google" oppure il link di accesso via email.'
  if (m.includes('already registered')) return 'Questa email è già registrata.'
  if (m.includes('password should be at least')) return 'La password è troppo corta (min 6 caratteri).'
  if (m.includes('email not confirmed')) return 'Conferma prima la tua email dal link ricevuto.'
  if (m.includes('provider is not enabled')) return 'Accesso Google non ancora attivo (in configurazione).'
  return msg
}
