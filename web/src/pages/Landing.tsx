import { ArrowRight, BellRing, Briefcase, FileText, MapPin, Search, ShieldCheck } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, auth, placeOf, type Overview, type User } from '../api'
import { Monogram } from '../components/JobCard'
import { InkFilter, Stamp } from '../components/Stamp'
import { linkProps, navigate } from '../router'
import { BrandMark } from './Brand'

type Preview = Awaited<ReturnType<typeof auth.preview>>

const EXAMPLES = ['Data internships near Manchester', 'Graduate software roles', 'DevOps jobs in London', 'Roles mentioning PyTorch']

export function Landing({ user }: { user: User | null }) {
  const [ov, setOv] = useState<Overview | null>(null)
  const [preview, setPreview] = useState<Preview | null>(null)
  const [previewFailed, setPreviewFailed] = useState(false)
  const [q, setQ] = useState('')
  useEffect(() => {
    api.overview().then(setOv).catch(() => {})
    const load = (tries: number) => auth.preview().then(setPreview).catch(() => {
      if (tries > 0) setTimeout(() => load(tries - 1), 3000); else setPreviewFailed(true)
    })
    load(2)
  }, [])

  const start = (text: string) => {
    const t = text.trim()
    const next = '/app' + (t ? `?q=${encodeURIComponent(t)}` : '')
    navigate(user ? next : `/signup?next=${encodeURIComponent(next)}`)
  }
  const n = (x?: number | null) => (x == null ? '…' : x.toLocaleString('en-GB'))

  return (
    <div className="h-dvh overflow-y-auto bg-surface">
      <InkFilter />
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-surface focus:px-3 focus:py-2">Skip to content</a>

      <header className="sticky top-0 z-30 border-b border-line/70 bg-surface/90 backdrop-blur">
        <div className="mx-auto flex max-w-6xl items-center gap-6 px-5 py-3.5">
          <a {...linkProps('/')} className="flex items-center gap-2.5" aria-label="Sponsor Jobs home"><BrandMark /><span className="font-display text-[17px] font-bold tracking-[-0.01em]">Sponsor Jobs</span></a>
          <nav className="ml-4 hidden gap-6 text-[14px] font-medium text-muted md:flex" aria-label="Page sections">
            <a href="#how" className="hover:text-ink">How it works</a>
            <a href="#stamps" className="hover:text-ink">Reading the stamps</a>
          </nav>
          <span className="flex-1" />
          {user ? (
            <a {...linkProps('/app')} className="inline-flex items-center gap-1.5 rounded-xl bg-navy px-4 py-2 text-[14px] font-semibold text-white hover:bg-navy-2">Open my dashboard<ArrowRight className="size-4" aria-hidden /></a>
          ) : (
            <>
              <a {...linkProps('/login')} className="rounded-xl px-3 py-2 text-[14px] font-semibold hover:bg-paper">Sign in</a>
              <a {...linkProps('/signup')} className="rounded-xl bg-navy px-4 py-2 text-[14px] font-semibold text-white hover:bg-navy-2">Create free account</a>
            </>
          )}
        </div>
      </header>

      <main id="main">
        {/* ---------------- hero */}
        <section className="mx-auto grid max-w-6xl items-center gap-12 px-5 pb-20 pt-14 lg:grid-cols-[1.05fr_1fr] lg:pt-20">
          <div>
            <h1 className="font-display text-[44px] font-extrabold leading-[1.02] tracking-[-0.035em] text-balance sm:text-[58px]">
              Find UK jobs from employers who can sponsor your visa.
            </h1>
            <p className="mt-5 max-w-[52ch] text-[17px] leading-relaxed text-muted">
              Every job here comes from an organisation on the Home Office register of licensed sponsors. We read each advert and tell you plainly whether it says it sponsors, says it doesn’t, or doesn’t mention it.
            </p>
            <form onSubmit={e => { e.preventDefault(); start(q) }} className="mt-8 flex max-w-xl items-center gap-2 rounded-2xl border border-line-strong bg-surface p-2 pl-4 shadow-[var(--shadow-card)] focus-within:border-accent focus-within:shadow-[0_0_0_4px_var(--color-accent-soft)]">
              <Search className="size-5 shrink-0 text-muted" aria-hidden />
              <label htmlFor="hero-q" className="sr-only">What kind of job are you looking for?</label>
              <input id="hero-q" value={q} onChange={e => setQ(e.target.value)} placeholder="Try “AI internships near Sheffield”"
                className="min-w-0 flex-1 bg-transparent py-2 text-[16px] outline-none placeholder:text-muted" />
              <button className="rounded-xl bg-accent px-5 py-2.5 text-[15px] font-semibold text-white transition hover:brightness-110">Search jobs</button>
            </form>
            <div className="mt-3 flex flex-wrap gap-2" aria-label="Example searches">
              {EXAMPLES.map(e => (
                <button key={e} onClick={() => start(e)} className="rounded-full border border-line px-3 py-1 text-[13px] text-muted transition hover:border-accent hover:text-accent">{e}</button>
              ))}
            </div>
            <dl className="mt-10 grid max-w-lg grid-cols-3 gap-6 border-t border-line pt-6">
              <div><dt className="text-[13px] text-muted">Licensed sponsors</dt><dd className="mt-0.5 font-display text-[26px] font-bold tabular-nums">{n(ov?.register_sponsors)}</dd></div>
              <div><dt className="text-[13px] text-muted">Open jobs today</dt><dd className="mt-0.5 font-display text-[26px] font-bold tabular-nums">{n(ov?.open_jobs)}</dd></div>
              <div><dt className="text-[13px] text-muted">Checked every</dt><dd className="mt-0.5 font-display text-[26px] font-bold">6 hours</dd></div>
            </dl>
          </div>

          <VisaPage preview={preview} failed={previewFailed} />
        </section>

        {/* ---------------- how it works: a real sequence */}
        <section id="how" className="border-t border-line bg-paper">
          <div className="mx-auto max-w-6xl px-5 py-20">
            <h2 className="max-w-[24ch] font-display text-[34px] font-bold leading-tight tracking-[-0.025em]">From the sponsor register to an offer, in one place.</h2>
            <ol className="mt-10 grid gap-5 md:grid-cols-3">
              {[
                { icon: Search, t: 'Tell it what you want', d: 'Write it the way you’d say it: “a master’s placement near Manchester, something with Python”. Typos are fine. It searches job titles and reads the descriptions too.' },
                { icon: FileText, t: 'See where you fit', d: 'Add your CV once. Each job shows a match score, the skills you already have, and the ones worth mentioning in your application.' },
                { icon: Briefcase, t: 'Track every application', d: 'Save jobs, move them from Applied to Interview to Offer, and get reminders to apply while roles are fresh and to follow up after two weeks.' },
              ].map((s, i) => (
                <li key={s.t} className="rounded-2xl bg-surface p-6 ring-1 ring-line">
                  <div className="flex items-center gap-3">
                    <span className="grid size-9 place-items-center rounded-full bg-navy font-display text-[15px] font-bold text-white">{i + 1}</span>
                    <s.icon className="size-5 text-accent" aria-hidden />
                  </div>
                  <h3 className="mt-4 font-display text-[19px] font-bold">{s.t}</h3>
                  <p className="mt-2 text-[15px] leading-relaxed text-muted">{s.d}</p>
                </li>
              ))}
            </ol>
            <div className="mt-6 grid gap-5 md:grid-cols-2">
              <div className="flex gap-4 rounded-2xl bg-surface p-6 ring-1 ring-line">
                <MapPin className="mt-0.5 size-5 shrink-0 text-accent" aria-hidden />
                <p className="text-[15px] leading-relaxed text-muted"><strong className="text-ink">Search by distance.</strong> Ask for jobs near your university, see them on a map, and if nothing is close, find out where the nearest ones are.</p>
              </div>
              <div className="flex gap-4 rounded-2xl bg-surface p-6 ring-1 ring-line">
                <BellRing className="mt-0.5 size-5 shrink-0 text-accent" aria-hidden />
                <p className="text-[15px] leading-relaxed text-muted"><strong className="text-ink">Alerts that do the checking.</strong> Save a search and you’ll hear as soon as a new matching job appears, so you can apply in the first few days.</p>
              </div>
            </div>
          </div>
        </section>

        {/* ---------------- stamps legend */}
        <section id="stamps" className="mx-auto max-w-6xl px-5 py-20">
          <div className="grid gap-12 lg:grid-cols-[1fr_1.2fr]">
            <div>
              <h2 className="font-display text-[34px] font-bold leading-tight tracking-[-0.025em]">Honest about sponsorship.</h2>
              <p className="mt-4 max-w-[50ch] text-[16px] leading-relaxed text-muted">Being on the register means an employer <em>can</em> sponsor a visa, not that it will for every role. So every job carries one of three stamps, based on what its advert actually says.</p>
            </div>
            <ul className="space-y-4">
              {[
                { s: 'Mentions sponsorship', d: 'The advert says it offers visa sponsorship. Apply with confidence.' },
                { s: 'Not mentioned', d: 'A licensed sponsor whose advert doesn’t say either way. Often still worth applying; it’s fine to ask the recruiter.' },
                { s: 'Says NO sponsorship', d: 'The advert says it can’t sponsor. You can hide these with one click.' },
              ].map(x => (
                <li key={x.s} className="flex items-center gap-5 rounded-2xl p-4 ring-1 ring-line">
                  <div className="w-36 shrink-0"><Stamp signal={x.s} /></div>
                  <p className="text-[15px] leading-relaxed text-muted">{x.d}</p>
                </li>
              ))}
            </ul>
          </div>
        </section>

        {/* ---------------- closing CTA */}
        <section className="px-5 pb-20">
          <div className="mx-auto flex max-w-6xl flex-col items-start gap-6 rounded-3xl bg-navy px-8 py-12 text-white md:flex-row md:items-center md:justify-between md:px-12">
            <div>
              <h2 className="font-display text-[30px] font-bold leading-tight tracking-[-0.02em]">Your next application starts here.</h2>
              <p className="mt-2 text-[15px] text-white/70">Free, and your CV stays on this server.</p>
            </div>
            <a {...linkProps(user ? '/app' : '/signup')} className="inline-flex items-center gap-2 rounded-xl bg-white px-5 py-3 text-[15px] font-semibold text-navy hover:bg-accent-soft">
              {user ? 'Open my dashboard' : 'Create free account'}<ArrowRight className="size-4" aria-hidden />
            </a>
          </div>
        </section>
      </main>

      <footer className="border-t border-line">
        <div className="mx-auto flex max-w-6xl flex-col gap-2 px-5 py-8 text-[13px] text-muted md:flex-row md:justify-between">
          <p className="flex items-center gap-1.5"><ShieldCheck className="size-4" aria-hidden />Sponsor data from the public register of licensed sponsors{ov?.register_release ? `, published ${new Date(ov.register_release).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })}` : ''}.</p>
          <p>Independent tool. Not affiliated with the Home Office or UK Visas and Immigration.</p>
        </div>
      </footer>
    </div>
  )
}

/** The signature moment: real jobs on a visa page, each stamped in turn. */
function VisaPage({ preview, failed }: { preview: Preview | null; failed: boolean }) {
  const jobs = preview?.jobs ?? []
  return (
    <div className="relative isolate">
      <div className="visa-paper relative overflow-hidden rounded-[28px] p-6 ring-1 ring-line shadow-[var(--shadow-pop)] sm:p-8" aria-label="Examples of open jobs">
        <div className="flex items-baseline justify-between border-b border-dashed border-navy/20 pb-3">
          <p className="font-display text-[15px] font-bold text-navy">Open right now</p>
          <p className="text-[12.5px] tabular-nums text-muted">{preview ? `${preview.total.toLocaleString('en-GB')} jobs` : ''}</p>
        </div>
        {failed && !preview ? (
          <p className="py-10 text-center text-[14.5px] leading-relaxed text-muted">
            Jobs couldn’t load just now.<br />Refresh the page, or <a href="/login" className="font-semibold text-accent hover:underline">sign in</a> to search them.
          </p>
        ) : preview && !jobs.length ? (
          <p className="py-10 text-center text-[14.5px] text-muted">The first job search is still running. Check back in a few minutes.</p>
        ) : <ul className="mt-2">
          {(jobs.length ? jobs.slice(0, 4) : Array.from({ length: 4 }, () => null)).map((j, i) => (
            <li key={j?.id ?? i} className="flex items-center gap-3 border-b border-dashed border-navy/15 py-3.5 last:border-b-0">
              {j ? <>
                <Monogram name={j.company} size={38} />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-[14.5px] font-semibold">{j.title}</p>
                  <p className="truncate text-[13px] text-muted">{j.company} · {placeOf(j) || 'UK'}</p>
                </div>
                <div className="stamp-land" style={{ animationDelay: `${500 + i * 450}ms` }}><Stamp signal={j.sponsorship_signal} size="sm" /></div>
              </> : <div className="h-[38px] w-full animate-pulse rounded-lg bg-navy/5" />}
            </li>
          ))}
        </ul>}
      </div>
      <div aria-hidden className="absolute -bottom-5 -left-5 -z-10 h-full w-full rounded-[28px] bg-accent-soft" />
    </div>
  )
}
