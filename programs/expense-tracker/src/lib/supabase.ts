import { createClient, type SupabaseClient } from '@supabase/supabase-js'

// Read config from Vite env. When absent (e.g. the standalone preview build),
// the app runs in pure local-only mode: no login, data stays in localStorage.
const url = import.meta.env.VITE_SUPABASE_URL as string | undefined
const anonKey = import.meta.env.VITE_SUPABASE_ANON_KEY as string | undefined

export const isCloudEnabled = Boolean(url && anonKey)

export const supabase: SupabaseClient | null = isCloudEnabled
  ? createClient(url as string, anonKey as string, {
      auth: {
        persistSession: true,
        autoRefreshToken: true,
        detectSessionInUrl: true,
      },
    })
  : null
