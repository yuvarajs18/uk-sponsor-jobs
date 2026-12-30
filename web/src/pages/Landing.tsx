import { ArrowRight, BellRing, Check, ChevronDown, FileText, MapPin, MousePointer2, Search, ShieldCheck } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { api, auth, placeOf, type Overview } from '../api'
import { Monogram } from '../components/JobCard'
import { InkFilter, Stamp } from '../components/Stamp'
import { linkProps, navigate } from '../router'
import { BrandMark } from './Brand'

type Preview = Awaited<ReturnType<typeof auth.preview>>

const EXAMPLES = ['AI internships near Sheffield', 'Graduate software roles', 'DevOps jobs in London']

/** Questions typed out in the demo, and what the search picks up from each. */
const ASKS = [
  { q: 'I’m doing a master’s and want a data internship near Sheffield', got: ['Data', 'Internship', 'Near Sheffield'] },
  { q: 'Graduate software roles in London that mention sponsorship', got: ['Software', 'Graduate', 'London', 'Mentions sponsorship'] },
  { q: 'Roles mentioning PyTorch, anywhere in the UK', got: ['“PyTorch” in the description', 'All of the UK'] },
]

const STAMPS = [
  { s: 'Mentions sponsorship', t: 'The advert mentions sponsorship', d: 'It says visa sponsorship is available. Start with these.' },
  { s: 'Not mentioned', t: 'The advert doesn’t say', d: 'The employer holds a licence, but the advert is silent. It’s fine to ask the recruiter before you apply.' },
  { s: 'Says NO sponsorship', t: 'The advert rules it out', d: 'It says this role can’t be sponsored. Hide these and save yourself the application.' },
]

const FAQ = [
  { q: 'Does a licensed employer have to sponsor me?', a: 'No. A licence means the employer is able to sponsor workers, not that it will for every role. That’s why each job also shows what its own advert says.' },
  { q: 'Where do the jobs come from?', a: 'From employers’ own career boards. We match each employer against the Home Office register of licensed sponsors and leave out the ones that aren’t on it.' },
  { q: 'How do I apply?', a: 'On the employer’s own site. Each job links to the original advert, and shows an application email if the advert gives one.' },
  { q: 'What happens to my CV?', a: 'It’s kept in your account and used to work out your match scores. Only you can see it, and you can delete your account at any time.' },
]

const still = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches

/** True once the element has scrolled into view. */
function useSeen<T extends HTMLElement>() {
  const ref = useRef<T>(null)
  const [seen, setSeen] = useState(false)
  useEffect(() => {
    if (!ref.current) return
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) { setSeen(true); io.disconnect() } }, { threshold: 0.2 })
    io.observe(ref.current)
    return () => io.disconnect()
  }, [])
  return [ref, seen] as const
}

function Reveal({ children, delay = 0, className = '' }: { children: ReactNode; delay?: number; className?: string }) {
  const [ref, seen] = useSeen<HTMLDivElement>()
  return <div ref={ref} className={`reveal ${seen ? 'is-seen' : ''} ${className}`} style={{ transitionDelay: `${delay}ms` }}>{children}</div>
}

/** A figure that counts up the first time it's seen. */
function Count({ to }: { to?: number | null }) {
  const [ref, seen] = useSeen<HTMLSpanElement>()
  const [n, setN] = useState(0)
  useEffect(() => {
    if (!seen || to == null) return
    if (still()) { setN(to); return }
    let id = 0
    const t0 = performance.now()
    const step = (t: number) => {
      const p = Math.min(1, (t - t0) / 1200)
      setN(Math.round(to * (1 - (1 - p) ** 4)))
      if (p < 1) id = requestAnimationFrame(step)
    }
    id = requestAnimationFrame(step)
    return () => cancelAnimationFrame(id)
  }, [seen, to])
  return <span ref={ref}>{to == null ? '…' : <><span aria-hidden>{n.toLocaleString('en-GB')}</span><span className="sr-only">{to.toLocaleString('en-GB')}</span></>}</span>
}

const signupFor = (q = '') => `/signup${q ? `?next=${encodeURIComponent(`/app?q=${encodeURIComponent(q)}`)}` : ''}`

export function Landing() {
  const [ov, setOv] = useState<Overview | null>(null)
  const [preview, setPreview] = useState<Preview | null>(null)
  const [failed, setFailed] = useState(false)
  const [q, setQ] = useState('')
  useEffect(() => {
    let on = true
    api.overview().then(o => on && setOv(o)).catch(() => {})
    const load = (tries: number) => { auth.preview().then(p => on && setPreview(p)).catch(() => {
      if (!on) return
      if (tries > 0) setTimeout(() => on && load(tries - 1), 3000); else setFailed(true)
    }) }
    load(2)
    return () => { on = false }
  }, [])
  const start = (text: string) => navigate(signupFor(text.trim()))
  const fields = (ov?.categories ?? []).filter(c => c.name !== 'Other').slice(0, 8)

  return (
    <div className="h-dvh overflow-y-auto overflow-x-hidden scroll-smooth bg-surface text-[16px]">
      <InkFilter />
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-surface focus:px-3 focus:py-2">Skip to content</a>

      <header className="sticky top-0 z-30 bg-navy text-white">
        <div className="mx-auto flex max-w-6xl items-center gap-2 px-5 py-3.5">
          <a {...linkProps('/')} className="flex items-center gap-2.5" aria-label="Sponsor Jobs home"><BrandMark light /><span className="font-display text-[17px] font-bold tracking-[-0.01em]">Sponsor Jobs</span></a>
          <nav className="ml-8 hidden gap-7 text-[15px] text-white/75 md:flex" aria-label="Page sections">
            <a href="#stamps" className="py-2.5 hover:text-white">The stamps</a>
            <a href="#tools" className="py-2.5 hover:text-white">What you get</a>
            <a href="#questions" className="py-2.5 hover:text-white">Questions</a>
          </nav>
          <span className="flex-1" />
          <a {...linkProps('/login')} className="rounded-xl px-3 py-2.5 text-[15px] font-semibold hover:bg-white/10">Sign in</a>
          <a {...linkProps('/signup')} className="hidden rounded-xl bg-white px-4 py-2.5 text-[15px] font-semibold text-navy hover:bg-accent-soft sm:block">Create account</a>
        </div>
      </header>

      <main id="main">
        <section className="passport-cover relative overflow-hidden text-white">
          <div className="mx-auto grid max-w-6xl items-center gap-14 px-5 pb-24 pt-14 lg:grid-cols-[1.08fr_1fr] lg:pb-32 lg:pt-20">
            <div className="min-w-0">
              <h1 className="font-display text-[42px] font-extrabold leading-[1.02] tracking-[-0.035em] text-balance sm:text-[60px]">
                {['UK jobs at', 'employers who can', 'sponsor your visa.'].map((l, i) => <span key={l} className="line-in block" style={{ animationDelay: `${i * 110}ms` }}>{l} </span>)}
              </h1>
              <p className="rise mt-6 max-w-[50ch] text-[18px] leading-relaxed text-white/75" style={{ animationDelay: '380ms' }}>
                Every employer here is on the Home Office register of licensed sponsors. We read each advert too, so you know what it says about sponsorship before you apply.
              </p>
              <form onSubmit={e => { e.preventDefault(); start(q) }} className="rise mt-8 flex max-w-xl flex-col gap-2 rounded-2xl bg-surface p-2 text-ink shadow-[var(--shadow-pop)] focus-within:shadow-[0_0_0_4px_rgb(61_99_255/0.55)] sm:flex-row sm:items-center" style={{ animationDelay: '480ms' }}>
                <label htmlFor="hero-q" className="sr-only">What kind of job are you looking for?</label>
                <span className="flex min-w-0 flex-1 items-center gap-3 pl-3"><Search className="size-5 shrink-0 text-muted" aria-hidden />
                  <input id="hero-q" value={q} onChange={e => setQ(e.target.value)} placeholder="Describe the job you want" className="h-12 min-w-0 flex-1 bg-transparent text-[17px] outline-none placeholder:text-muted" /></span>
                <button className="h-12 rounded-xl bg-accent px-6 text-[16px] font-semibold text-white transition hover:brightness-110">Search jobs</button>
              </form>
              <div className="rise mt-4 flex flex-wrap gap-2" style={{ animationDelay: '580ms' }}>
                {EXAMPLES.map(e => <button key={e} onClick={() => start(e)} className="min-h-10 rounded-full border border-white/25 px-4 text-[14px] text-white/85 transition hover:border-white hover:bg-white/10">{e}</button>)}
              </div>
              <p className="rise mt-4 text-[14px] text-white/65" style={{ animationDelay: '640ms' }}>You’ll create a free account to see your results.</p>
            </div>
            <VisaPage preview={preview} failed={failed} />
          </div>
        </section>

        <section aria-label="Live figures" className="relative z-10 mx-auto -mt-12 max-w-6xl px-5">
          <dl className="grid divide-y divide-line rounded-2xl bg-surface px-6 shadow-[var(--shadow-pop)] sm:grid-cols-3 sm:divide-x sm:divide-y-0 sm:px-0">
            {[['Licensed sponsors on the register', <Count to={ov?.register_sponsors} />], ['Jobs open now', <Count to={ov?.open_jobs} />], ['Between job updates', '6 hours']].map(([k, v], i) => (
              <div key={i} className="flex flex-col-reverse py-5 sm:px-8 sm:py-7"><dt className="text-[15px] text-muted">{k}</dt><dd className="font-display text-[34px] font-bold tabular-nums tracking-[-0.02em]">{v}</dd></div>
            ))}
          </dl>
        </section>

        <section id="stamps" className="mx-auto max-w-6xl scroll-mt-16 px-5 py-24">
          <Reveal><h2 className="max-w-[20ch] font-display text-[36px] font-bold leading-[1.08] tracking-[-0.03em] text-balance sm:text-[46px]">Every job is stamped with what its advert says.</h2></Reveal>
          <StampPicker />
        </section>

        <section className="bg-paper">
          <div className="mx-auto grid max-w-6xl items-center gap-12 px-5 py-24 lg:grid-cols-[1fr_1.15fr]">
            <Reveal>
              <h2 className="font-display text-[36px] font-bold leading-[1.08] tracking-[-0.03em] text-balance sm:text-[46px]">Ask for it the way you’d say it.</h2>
              <p className="mt-5 max-w-[46ch] text-[17px] leading-relaxed text-muted">No filters to learn. It reads full descriptions as well as titles, copes with typos in town names, and shows you the nearest openings when nothing is close by.</p>
            </Reveal>
            <Reveal delay={120}><AskDemo /></Reveal>
          </div>
        </section>

        <section id="tools" className="mx-auto max-w-6xl scroll-mt-16 px-5 py-24">
          <Reveal><h2 className="max-w-[22ch] font-display text-[36px] font-bold leading-[1.08] tracking-[-0.03em] text-balance sm:text-[46px]">Then stay on top of every application.</h2></Reveal>
          <div className="mt-12 grid gap-5 lg:grid-cols-[1.35fr_1fr]">
            <Tool title="Follow each job from saved to offer" text="Move jobs along as you hear back, with reminders to apply while a role is fresh and to follow up later."><Board /></Tool>
            <Tool title="See how well you match" text="Add your CV once. Each job shows the skills you already have and the ones worth mentioning." delay={100}><Match /></Tool>
            <div className="grid gap-5 sm:grid-cols-2 lg:col-span-2">
              <Row icon={<MapPin className="size-6" aria-hidden />} title="Search by distance" text="Ask for jobs near your university and see them on a map of the UK." />
              <Row icon={<BellRing className="size-6" aria-hidden />} title="Hear about new ones" text="Save a search and matching jobs appear in your notifications after each update." />
            </div>
          </div>
        </section>

        {fields.length > 0 && (
          <section className="border-t border-line">
            <div className="mx-auto max-w-6xl px-5 py-24">
              <Reveal><h2 className="font-display text-[36px] font-bold leading-[1.08] tracking-[-0.03em] sm:text-[46px]">Open now, by field</h2></Reveal>
              <ul className="mt-10 grid gap-x-12 sm:grid-cols-2">
                {fields.map(c => (
                  <li key={c.name} className="border-b border-line">
                    <a {...linkProps(signupFor(`${c.name} jobs`))} className="group flex min-h-16 items-center gap-4 py-3">
                      <span className="flex-1 text-[18px] font-semibold group-hover:text-accent">{c.name}</span>
                      <span className="tabular-nums text-muted">{c.count.toLocaleString('en-GB')}<span className="sr-only"> jobs</span></span>
                      <ArrowRight className="size-5 text-line-strong transition group-hover:translate-x-1 group-hover:text-accent" aria-hidden />
                    </a>
                  </li>
                ))}
              </ul>
            </div>
          </section>
        )}

        <section id="questions" className="scroll-mt-16 bg-paper">
          <div className="mx-auto grid max-w-6xl gap-10 px-5 py-24 lg:grid-cols-[1fr_1.6fr]">
            <h2 className="font-display text-[36px] font-bold leading-[1.08] tracking-[-0.03em] text-balance sm:text-[46px]">Good to know</h2>
            <div>
              {FAQ.map(f => (
                <details key={f.q} className="group border-b border-line-strong">
                  <summary className="flex min-h-16 cursor-pointer list-none items-center gap-4 py-4 text-[18px] font-semibold [&::-webkit-details-marker]:hidden"><span className="flex-1">{f.q}</span><ChevronDown className="size-5 shrink-0 text-muted transition group-open:rotate-180" aria-hidden /></summary>
                  <p className="max-w-[62ch] pb-6 leading-relaxed text-muted">{f.a}</p>
                </details>
              ))}
            </div>
          </div>
        </section>

        <section className="passport-cover text-white">
          <div className="mx-auto flex max-w-6xl flex-col items-start gap-8 px-5 py-24 md:flex-row md:items-end md:justify-between">
            <h2 className="max-w-[16ch] font-display text-[42px] font-extrabold leading-[1.03] tracking-[-0.035em] text-balance sm:text-[58px]">Apply where sponsorship is possible.</h2>
            <a {...linkProps('/signup')} className="group inline-flex h-14 shrink-0 items-center gap-2 rounded-xl bg-accent px-7 text-[17px] font-semibold hover:brightness-110">Create free account<ArrowRight className="size-5 transition group-hover:translate-x-1" aria-hidden /></a>
          </div>
        </section>
      </main>

      <footer className="bg-navy text-white/65">
        <div className="mx-auto flex max-w-6xl flex-col gap-2 border-t border-white/15 px-5 py-8 text-[14px] md:flex-row md:justify-between">
          <p className="flex items-center gap-2"><ShieldCheck className="size-4 shrink-0" aria-hidden />Uses the public register of licensed sponsors{ov?.register_release ? `, published ${new Date(ov.register_release).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })}` : ''}.</p>
          <p>Independent tool. Not affiliated with the Home Office.</p>
        </div>
      </footer>
    </div>
  )
}

/** Real open jobs on a visa page, each stamped in turn. */
function VisaPage({ preview, failed }: { preview: Preview | null; failed: boolean }) {
  const card = useRef<HTMLDivElement>(null)
  const jobs = preview?.jobs.slice(0, 4) ?? []
  const tilt = (e: React.PointerEvent) => {
    if (e.pointerType !== 'mouse' || still() || !card.current) return
    const r = e.currentTarget.getBoundingClientRect()
    card.current.style.transform = `rotateY(${((e.clientX - r.left) / r.width - 0.5) * 10}deg) rotateX(${(0.5 - (e.clientY - r.top) / r.height) * 8}deg)`
  }
  return (
    <div className="visa-in min-w-0 [perspective:1200px]" onPointerMove={tilt} onPointerLeave={() => { if (card.current) card.current.style.transform = '' }}>
      <div ref={card} className="visa-paper rounded-[26px] p-6 text-ink shadow-[0_40px_90px_-30px_rgb(0_0_0/0.7)] transition-transform duration-300 ease-out sm:p-7">
        <div className="flex items-baseline justify-between border-b border-dashed border-navy/25 pb-3">
          <h2 className="font-display text-[18px] font-bold text-navy">Open right now</h2>
          <p className="text-[14px] tabular-nums text-muted">{preview ? `${preview.total.toLocaleString('en-GB')} jobs` : ''}</p>
        </div>
        {failed && !preview ? <p className="py-12 text-center leading-relaxed text-muted">Jobs couldn’t load just now. Refresh the page to try again.</p>
          : preview && !jobs.length ? <p className="py-12 text-center text-muted">The first job search is still running. Check back in a few minutes.</p>
          : <ul>
            {(jobs.length ? jobs : [null, null, null, null]).map((j, i) => (
              <li key={j?.id ?? i} className="flex min-h-[76px] items-center gap-3 border-b border-dashed border-navy/20 py-3 last:border-0">
                {j ? <>
                  <Monogram name={j.company} size={42} />
                  <div className="min-w-0 flex-1"><p className="line-clamp-2 font-semibold leading-snug">{j.title}</p><p className="truncate text-[14px] text-muted">{j.company}, {placeOf(j) || 'UK'}</p></div>
                  <div className="stamp-land shrink-0" style={{ animationDelay: `${700 + i * 380}ms` }}><Stamp signal={j.sponsorship_signal} size="sm" /></div>
                </> : <div className="h-11 w-full animate-pulse rounded-lg bg-navy/5" />}
              </li>
            ))}
          </ul>}
      </div>
    </div>
  )
}

/** Pick a stamp to see it land on an advert, and what to do about it. */
function StampPicker() {
  const [i, setI] = useState(0)
  const [ref, seen] = useSeen<HTMLDivElement>()
  const x = STAMPS[i]
  return (
    <div ref={ref} className="mt-12 grid gap-8 lg:grid-cols-[1fr_1.1fr]">
      <div className="flex flex-col gap-2" role="group" aria-label="Choose a stamp">
        {STAMPS.map((s, k) => (
          <button key={s.s} onClick={() => setI(k)} aria-pressed={k === i} className={`rounded-2xl p-5 text-left transition ${k === i ? 'bg-accent-soft' : 'hover:bg-paper'}`}>
            <span className="font-display text-[21px] font-bold tracking-[-0.01em]">{s.t}</span>
            <span className="mt-1.5 block leading-relaxed text-muted">{s.d}</span>
          </button>
        ))}
      </div>
      <div className="visa-paper relative grid min-h-[320px] place-items-center overflow-hidden rounded-[26px] ring-1 ring-line" aria-hidden>
        <div className="absolute inset-x-8 top-8 space-y-4 sm:inset-x-10 sm:top-10">{[62, 94, 88, 91, 70, 84, 46].map((w, k) => <span key={k} className={`block rounded-full bg-navy/10 ${k ? 'h-2.5' : 'h-5'}`} style={{ width: `${w}%` }} />)}</div>
        {seen && <div key={i} className="relative scale-[1.9] sm:scale-[2.4]"><div className="stamp-land rounded-md bg-[#fffdf8]"><Stamp signal={x.s} /></div></div>}
      </div>
    </div>
  )
}

/** Types a question, then shows what the search picked up from it. */
function AskDemo() {
  const [i, setI] = useState(0)
  const [n, setN] = useState(0)
  const [ref, seen] = useSeen<HTMLDivElement>()
  const ask = ASKS[i]
  const done = n >= ask.q.length
  useEffect(() => {
    if (!seen) return
    if (still()) { setN(ask.q.length); return }
    const t = setTimeout(() => { if (done) { setN(0); setI(v => (v + 1) % ASKS.length) } else setN(v => v + 1) }, done ? 3600 : 34)
    return () => clearTimeout(t)
  }, [seen, n, done, ask])
  return (
    <div ref={ref} className="rounded-[26px] bg-surface p-6 shadow-[var(--shadow-card)] ring-1 ring-line sm:p-8">
      <p className="sr-only">For example: {ASKS.map(a => a.q).join('. ')}.</p>
      <div aria-hidden>
        <p className="ml-auto min-h-[104px] max-w-[400px] rounded-2xl rounded-br-md bg-navy px-5 py-4 text-[18px] leading-relaxed text-white sm:min-h-[92px]">{ask.q.slice(0, n)}{!done && <span className="ml-0.5 inline-block h-[1.1em] w-0.5 translate-y-0.5 bg-white/80" />}</p>
        <p className={`mt-7 text-[15px] text-muted transition-opacity ${done ? '' : 'opacity-0'}`}>Searching for</p>
        <div className="mt-2.5 flex min-h-[96px] flex-wrap content-start gap-2">
          {done && ask.got.map((g, k) => <span key={g} className="rise inline-flex h-10 items-center gap-2 rounded-full bg-accent-soft px-4 text-[15px] font-semibold text-accent" style={{ animationDelay: `${k * 110}ms` }}><Check className="size-4" />{g}</span>)}
        </div>
      </div>
    </div>
  )
}

function Tool({ title, text, children, delay = 0 }: { title: string; text: string; children: ReactNode; delay?: number }) {
  return (
    <Reveal delay={delay} className="flex flex-col overflow-hidden rounded-[26px] bg-paper">
      <div className="grid min-h-[270px] flex-1 place-items-center p-6 sm:p-8" aria-hidden>{children}</div>
      <div className="px-7 pb-8 sm:px-8"><h3 className="font-display text-[24px] font-bold tracking-[-0.02em]">{title}</h3><p className="mt-2 max-w-[52ch] leading-relaxed text-muted">{text}</p></div>
    </Reveal>
  )
}

function Row({ icon, title, text }: { icon: ReactNode; title: string; text: string }) {
  return <Reveal className="flex gap-5 rounded-[26px] bg-paper p-7 sm:p-8"><span className="mt-0.5 text-accent">{icon}</span><div><h3 className="font-display text-[21px] font-bold tracking-[-0.01em]">{title}</h3><p className="mt-1.5 leading-relaxed text-muted">{text}</p></div></Reveal>
}

/** Illustration: a card moving across the application board. */
function Board() {
  return (
    <div className="relative grid w-full max-w-[560px] grid-cols-3 gap-3">
      {['Applied', 'Interview', 'Offer'].map((s, k) => (
        <div key={s} className="h-[210px] rounded-2xl bg-surface p-3 ring-1 ring-line"><p className="text-[14px] font-semibold">{s}</p><div className={`mt-3 h-14 rounded-xl border border-dashed border-line-strong ${k ? '' : 'mt-[84px] border-solid bg-paper'}`} /></div>
      ))}
      <div className="board-card absolute left-3 top-[44px] w-[calc(33.333%-32px)] rounded-xl bg-accent p-3 text-white shadow-[var(--shadow-pop)]">
        <span className="block h-2 w-4/5 rounded-full bg-white/90" /><span className="mt-2 block h-2 w-1/2 rounded-full bg-white/50" />
        <MousePointer2 className="absolute -bottom-3 -right-2 size-6 fill-navy text-white" />
      </div>
    </div>
  )
}

/** Illustration: skills found in a CV, ticked off one by one. */
function Match() {
  return (
    <div className="w-full max-w-[300px] rounded-2xl bg-surface p-5 ring-1 ring-line">
      <div className="flex items-center gap-3"><FileText className="size-6 text-accent" /><span className="font-semibold">Your CV</span></div>
      <ul className="mt-4 space-y-2.5">
        {[['Python', true], ['SQL', true], ['Docker', true], ['Kubernetes', false]].map(([s, has], k) => (
          <li key={String(s)} className="skill flex items-center gap-3" style={{ transitionDelay: `${300 + k * 160}ms` }}>
            <span className={`grid size-6 place-items-center rounded-lg ${has ? 'bg-yes text-white' : 'border-2 border-dashed border-line-strong'}`}>{has && <Check className="size-4" />}</span>
            <span className={has ? 'font-semibold' : 'text-muted'}>{s}</span>{!has && <span className="ml-auto text-[14px] text-muted">Worth mentioning</span>}
          </li>
        ))}
      </ul>
    </div>
  )
}
