import { Eye, EyeOff, LoaderCircle } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { ApiError, auth, type User } from '../api'
import { supabase } from '../supa'
import { linkProps, navigate } from '../router'
import { BrandMark } from './Brand'

/** Opened from the password-reset email: Supabase signs the person in from the link, then they choose a new password. */
export function ResetPage({ onAuthed }: { onAuthed: (u: User) => void }) {
  const [ready, setReady] = useState<'checking' | 'yes' | 'expired'>('checking')
  const [password, setPassword] = useState('')
  const [show, setShow] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const input = useRef<HTMLInputElement>(null)

  useEffect(() => {
    document.title = 'Choose a new password · Sponsor Jobs'
    let off = () => {}
    supabase().then(async sb => {
      if (!sb) { setReady('expired'); return }
      const { data } = sb.auth.onAuthStateChange(ev => { if (ev === 'PASSWORD_RECOVERY' || ev === 'SIGNED_IN') setReady('yes') })
      off = () => data.subscription.unsubscribe()
      const { data: s } = await sb.auth.getSession()
      if (s.session) setReady('yes')
      else setTimeout(() => setReady(r => (r === 'checking' ? 'expired' : r)), 2500)
    })
    return () => off()
  }, [])
  useEffect(() => { if (ready === 'yes') input.current?.focus() }, [ready])

  const submit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (password.length < 8) { setError('Use at least 8 characters for your password.'); input.current?.focus(); return }
    setBusy(true); setError('')
    try {
      await auth.setPassword(password)
      const { user } = await auth.me()
      if (user) { onAuthed(user); navigate('/app', true) }
    } catch (err) { setError((err as ApiError).message); input.current?.focus() } finally { setBusy(false) }
  }

  return (
    <main className="grid min-h-dvh place-items-center px-6 py-10">
      <div className="w-full max-w-[400px]">
        <a {...linkProps('/login')} aria-label="Sponsor Jobs home"><BrandMark size={40} /></a>
        <h1 className="mt-5 font-display text-[32px] font-extrabold tracking-[-0.03em]">Choose a new password</h1>
        {ready === 'checking' && <p className="mt-4 flex items-center gap-2 text-muted" aria-busy="true"><LoaderCircle className="size-4 animate-spin" aria-hidden />Checking your link…</p>}
        {ready === 'expired' && (
          <div role="alert" className="mt-5 rounded-xl border border-line bg-surface p-5 text-[15px] leading-relaxed">
            This link has expired or was already used. <a {...linkProps('/login')} className="font-semibold text-accent hover:underline">Ask for a new one</a> from the sign-in page.
          </div>
        )}
        {ready === 'yes' && (
          <form onSubmit={submit} noValidate className="mt-7 space-y-5">
            <div>
              <label htmlFor="new-password" className="text-[14px] font-semibold">New password</label>
              <div className="relative">
                <input id="new-password" ref={input} type={show ? 'text' : 'password'} autoComplete="new-password" value={password}
                  onChange={e => { setPassword(e.target.value); setError('') }} aria-invalid={!!error || undefined} aria-describedby={error ? 'pw-error' : 'pw-hint'}
                  className={`mt-1.5 block h-12 w-full rounded-xl border bg-surface px-3.5 pr-12 text-[16px] outline-none transition focus:border-accent focus:shadow-[0_0_0_4px_var(--color-accent-soft)] ${error ? 'border-no' : 'border-line-strong'}`} />
                <button type="button" onClick={() => setShow(s => !s)} aria-label={show ? 'Hide password' : 'Show password'} aria-pressed={show}
                  className="absolute right-1.5 top-[calc(50%+3px)] grid size-9 -translate-y-1/2 place-items-center rounded-lg text-muted hover:bg-paper hover:text-ink">
                  {show ? <EyeOff className="size-[18px]" aria-hidden /> : <Eye className="size-[18px]" aria-hidden />}
                </button>
              </div>
              {error ? <p id="pw-error" role="alert" className="mt-1.5 text-[13.5px] font-medium text-no">{error}</p>
                : <p id="pw-hint" className="mt-1.5 text-[13px] text-muted">At least 8 characters.</p>}
            </div>
            <button type="submit" disabled={busy} className="flex h-12 w-full items-center justify-center gap-2 rounded-xl bg-accent text-[16px] font-semibold text-white transition hover:brightness-110 disabled:opacity-60">
              {busy && <LoaderCircle className="size-5 animate-spin" aria-hidden />}{busy ? 'Saving…' : 'Save new password'}
            </button>
          </form>
        )}
      </div>
    </main>
  )
}
