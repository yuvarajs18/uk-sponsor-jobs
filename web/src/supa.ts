/**
 * Where sign-in happens. The server says which: "local" (its own accounts, a session cookie) or
 * "supabase" (Supabase Auth in the browser; every API call then carries the access token).
 */
import type { SupabaseClient } from '@supabase/supabase-js'

type Config = { auth: 'local' } | { auth: 'supabase'; url: string; key: string }

let ready: Promise<SupabaseClient | null> | null = null

export function supabase(): Promise<SupabaseClient | null> {
  ready ??= (async () => {
    const cfg: Config = await fetch('/api/config', { credentials: 'same-origin' }).then(r => r.json()).catch(() => ({ auth: 'local' }))
    if (cfg.auth !== 'supabase') return null
    const { createClient } = await import('@supabase/supabase-js')
    return createClient(cfg.url, cfg.key, { auth: { persistSession: true, autoRefreshToken: true, detectSessionInUrl: true } })
  })()
  return ready
}

/** The signed-in person's current access token (refreshed automatically), or null. */
export async function accessToken(): Promise<string | null> {
  const sb = await supabase()
  if (!sb) return null
  const { data } = await sb.auth.getSession()
  return data.session?.access_token ?? null
}
