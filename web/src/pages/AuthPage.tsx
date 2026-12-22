import { ArrowLeft, Eye, EyeOff, LoaderCircle, MailCheck } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { ApiError, auth, type User } from '../api'
import { InkFilter, Stamp } from '../components/Stamp'
import { linkProps, navigate } from '../router'
import { BrandMark } from './Brand'

type Mode = 'login' | 'signup'
type Errors = { name?: string; email?: string; password?: string; form?: string }

/** Only same-app paths are allowed as "next", so a link can't send people elsewhere after signing in. */
function safeNext(search: string) {
  const n = new URLSearchParams(search).get('next') || '/app'
  return n.startsWith('/') && !n.startsWith('//') ? n : '/app'
}

export function AuthPage({ mode, search, onAuthed }: { mode: Mode; search: string; onAuthed: (u: User) => void }) {
  const signup = mode === 'signup'
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [show, setShow] = useState(false)
  const [busy, setBusy] = useState(false)
  const [errors, setErrors] = useState<Errors>({})
  const [mode2, setMode2] = useState<'local' | 'supabase'>('local')
  const [sent, setSent] = useState<'' | 'confirm' | 'reset'>('')  // a "check your inbox" screen
  const [forgot, setForgot] = useState(false)
  useEffect(() => { auth.mode().then(setMode2) }, [])
  const refs = { name: useRef<HTMLInputElement>(null), email: useRef<HTMLInputElement>(null), password: useRef<HTMLInputElement>(null) }
  const summary = useRef<HTMLDivElement>(null)
  const next = safeNext(search)
  const other = `${signup ? '/login' : '/signup'}${next !== '/app' ? `?next=${encodeURIComponent(next)}` : ''}`

  useEffect(() => { setErrors({}); setSent(''); setForgot(false); document.title = signup ? 'Create your account · Sponsor Jobs' : 'Sign in · Sponsor Jobs' }, [signup])

  const validate = (): Errors => {
    const e: Errors = {}
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim())) e.email = 'Enter an email address like name@example.com.'
    if (forgot) return e
    if (signup && password.length < 8) e.password = 'Use at least 8 characters for your password.'
    if (!signup && !password) e.password = 'Enter your password.'
    return e
  }

  const submit = async (ev: React.FormEvent) => {
    ev.preventDefault()
    const e = validate()
    setErrors(e)
    if (Object.keys(e).length) { refs[Object.keys(e)[0] as 'email']?.current?.focus(); return }
    setBusy(true)
    try {
      if (forgot) { await auth.sendReset(email); setSent('reset'); return }
      const { user, confirmEmail } = signup ? await auth.signup(name, email, password) : await auth.login(email, password)
      if (confirmEmail || !user) { setSent('confirm'); return }
      onAuthed(user)
      navigate(next, true)
    } catch (err) {
      const a = err as ApiError
      const field = (a.field || 'form') as keyof Errors
      setErrors({ [field]: a.message })
      if (field !== 'form') refs[field as 'email']?.current?.focus(); else summary.current?.focus()
    } finally { setBusy(false) }
  }

  const field = (id: 'name' | 'email' | 'password') => ({
    id, ref: refs[id], 'aria-invalid': !!errors[id] || undefined, 'aria-describedby': errors[id] ? `${id}-error` : id === 'password' && signup ? 'password-hint' : undefined,
    className: `mt-1.5 block h-12 w-full rounded-xl border bg-surface px-3.5 text-[16px] outline-none transition focus:border-accent focus:shadow-[0_0_0_4px_var(--color-accent-soft)] ${errors[id] ? 'border-no' : 'border-line-strong'}`,
  })
  const err = (id: keyof Errors) => errors[id] && <p id={`${id}-error`} className="mt-1.5 text-[13.5px] font-medium text-no" role="alert">{errors[id]}</p>

  return (
    <div className="grid h-dvh overflow-y-auto lg:grid-cols-[1fr_1.1fr]">
      <InkFilter />
      {/* ---------------- left: reassurance */}
      <aside className="relative hidden overflow-hidden bg-navy p-12 text-white lg:flex lg:flex-col">
        <a {...linkProps('/')} className="flex items-center gap-2.5"><BrandMark light /><span className="font-display text-[17px] font-bold">Sponsor Jobs</span></a>
        <div className="my-auto max-w-md">
          <div className="flex flex-wrap gap-4">
            {['Mentions sponsorship', 'Not mentioned', 'Mentions sponsorship'].map((s, i) => (
              <div key={i} className="stamp-land rounded-xl bg-white p-3" style={{ animationDelay: `${300 + i * 350}ms`, rotate: `${[-4, 3, -2][i]}deg` }}><Stamp signal={s} /></div>
            ))}
          </div>
          <p className="mt-10 font-display text-[34px] font-bold leading-[1.1] tracking-[-0.02em]">
            {signup ? 'Every job, checked against the sponsor register.' : 'Welcome back. Let’s see what’s new.'}
          </p>
          <p className="mt-4 text-[16px] leading-relaxed text-white/70">
            {signup ? 'Your account keeps your CV, saved searches and applications in one place, and tells you when new jobs match.'
              : 'New jobs are checked every 6 hours. Anything matching your saved searches is waiting in your notifications.'}
          </p>
        </div>
        <p className="text-[13px] text-white/50">Independent tool. Not affiliated with the Home Office.</p>
      </aside>

      {/* ---------------- right: the form */}
      <main className="flex flex-col px-6 py-8 sm:px-12">
        <a {...linkProps('/')} className="inline-flex items-center gap-1.5 self-start rounded-lg py-1 text-[14px] font-medium text-muted hover:text-ink"><ArrowLeft className="size-4" aria-hidden />Home</a>
        <div className="mx-auto my-auto w-full max-w-[400px] py-10">
          <span className="lg:hidden"><BrandMark size={40} /></span>
          <h1 className="mt-5 font-display text-[32px] font-extrabold tracking-[-0.03em] lg:mt-0">{signup ? 'Create your account' : forgot ? 'Reset your password' : 'Sign in'}</h1>
          <p className="mt-2 text-[15px] text-muted">
            {signup ? 'Already have one? ' : 'New here? '}
            <a {...linkProps(other)} className="font-semibold text-accent hover:underline">{signup ? 'Sign in' : 'Create a free account'}</a>
          </p>

          {sent && (
            <div role="status" className="mt-7 rounded-2xl border border-line bg-surface p-6">
              <MailCheck className="size-7 text-accent" aria-hidden />
              <p className="mt-3 text-[17px] font-semibold">Check your inbox</p>
              <p className="mt-1.5 text-[15px] leading-relaxed text-muted">
                {sent === 'confirm'
                  ? <>We sent a link to <b className="text-ink">{email.trim()}</b>. Open it to confirm your email, and you’ll be signed in.</>
                  : <>If there’s an account for <b className="text-ink">{email.trim()}</b>, we’ve sent it a link to choose a new password.</>}
              </p>
              <p className="mt-3 text-[13.5px] text-muted">Nothing after a few minutes? Check your spam folder.</p>
            </div>
          )}

          {errors.form && (
            <div ref={summary} tabIndex={-1} role="alert" className="mt-6 rounded-xl border border-no/30 bg-no-soft px-4 py-3 text-[14px] font-medium text-no outline-none">{errors.form}</div>
          )}

          {!sent && <form onSubmit={submit} noValidate className="mt-7 space-y-5">
            {signup && (
              <div>
                <label htmlFor="name" className="text-[14px] font-semibold">First name <span className="font-normal text-muted">(optional)</span></label>
                <input {...field('name')} value={name} onChange={e => { setName(e.target.value); setErrors(x => ({ ...x, name: undefined, form: undefined })) }} autoComplete="given-name" />
              </div>
            )}
            <div>
              <label htmlFor="email" className="text-[14px] font-semibold">Email</label>
              <input {...field('email')} type="email" inputMode="email" autoComplete="email" value={email} onChange={e => { setEmail(e.target.value); setErrors(x => ({ ...x, email: undefined, form: undefined })) }}
                onBlur={() => email && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email.trim()) && setErrors(x => ({ ...x, email: 'Enter an email address like name@example.com.' }))}
                required autoFocus={!signup} />
              {err('email')}
            </div>
            {!forgot && <div>
              <div className="flex items-baseline justify-between">
                <label htmlFor="password" className="text-[14px] font-semibold">Password</label>
                {!signup && mode2 === 'supabase' && (
                  <button type="button" onClick={() => { setForgot(true); setErrors({}) }} className="text-[13.5px] font-semibold text-accent hover:underline">Forgot password?</button>
                )}
              </div>
              <div className="relative">
                <input {...field('password')} type={show ? 'text' : 'password'} value={password} onChange={e => { setPassword(e.target.value); setErrors(x => ({ ...x, password: undefined, form: undefined })) }}
                  autoComplete={signup ? 'new-password' : 'current-password'} required minLength={signup ? 8 : undefined} style={{ paddingRight: 48 }} />
                <button type="button" onClick={() => setShow(s => !s)} aria-label={show ? 'Hide password' : 'Show password'} aria-pressed={show}
                  className="absolute right-1.5 top-[calc(50%+3px)] grid size-9 -translate-y-1/2 place-items-center rounded-lg text-muted hover:bg-paper hover:text-ink">
                  {show ? <EyeOff className="size-[18px]" aria-hidden /> : <Eye className="size-[18px]" aria-hidden />}
                </button>
              </div>
              {signup && !errors.password && <p id="password-hint" className="mt-1.5 text-[13px] text-muted">At least 8 characters. A short phrase is easy to remember and hard to guess.</p>}
              {err('password')}
            </div>}
            <button type="submit" disabled={busy}
              className="flex h-12 w-full items-center justify-center gap-2 rounded-xl bg-accent text-[16px] font-semibold text-white transition hover:brightness-110 disabled:opacity-60">
              {busy && <LoaderCircle className="size-5 animate-spin" aria-hidden />}
              {forgot ? (busy ? 'Sending…' : 'Email me a reset link')
                : busy ? (signup ? 'Creating your account…' : 'Signing in…') : signup ? 'Create account' : 'Sign in'}
            </button>
            {forgot && <button type="button" onClick={() => setForgot(false)} className="w-full text-[14px] font-semibold text-muted hover:text-ink">Back to sign in</button>}
          </form>}
          <p className="mt-6 text-[13px] leading-relaxed text-muted">
            {signup ? `Your CV and applications are kept in your account${mode2 === 'local' ? ' on this server' : ''}, visible only to you, and never shared. You can delete your account at any time.`
              : mode2 === 'supabase' ? 'Your password is checked by our sign-in service and never stored by this app.'
                : 'Forgotten your password? Ask whoever runs this server to reset it, or create a new account.'}
          </p>
        </div>
      </main>
    </div>
  )
}
