import { ArrowUpRight, Bookmark, BookmarkCheck, CircleCheck, CircleSlash, Mail, Navigation, ShieldCheck, Wifi } from 'lucide-react'
import { Fragment, type ReactNode } from 'react'
import { hue, placeOf, type Fit, type Job, type Stage } from '../api'

export function Monogram({ name, size = 40 }: { name: string; size?: number }) {
  const h = hue(name)
  const letters = name.replace(/[^A-Za-z0-9 ]/g, '').split(/\s+/).filter(Boolean).slice(0, 2).map(w => w[0]).join('').toUpperCase() || '?'
  return (
    <span aria-hidden="true" className="grid shrink-0 place-items-center rounded-xl font-display font-bold"
      style={{ width: size, height: size, fontSize: size * 0.38, background: `hsl(${h} 70% 94%)`, color: `hsl(${h} 55% 32%)` }}>
      {letters}
    </span>
  )
}

/** What the advert says about sponsorship, as a plain label. */
export function SponsorPill({ signal, long = false }: { signal: string; long?: boolean }) {
  if (signal === 'Mentions sponsorship')
    return <span className="inline-flex items-center gap-1 rounded-full bg-yes-soft px-2 py-0.5 text-[12px] font-semibold text-yes"><CircleCheck className="size-3.5" />{long ? 'The advert says it sponsors visas' : 'Sponsors visas'}</span>
  if (signal === 'Says NO sponsorship')
    return <span className="inline-flex items-center gap-1 rounded-full bg-no-soft px-2 py-0.5 text-[12px] font-semibold text-no"><CircleSlash className="size-3.5" />{long ? 'The advert says it won’t sponsor' : 'No sponsorship'}</span>
  return <span className="inline-flex items-center gap-1 rounded-full bg-paper px-2 py-0.5 text-[12px] font-semibold text-muted" title="The employer holds a sponsor licence. The advert doesn’t say whether this role is sponsored."><ShieldCheck className="size-3.5" />{long ? 'Licensed sponsor, advert doesn’t say' : 'Licensed sponsor'}</span>
}

export function FitMeter({ fit, compact = false }: { fit: Fit; compact?: boolean }) {
  const tone = fit.score >= 70 ? 'var(--color-yes)' : fit.score >= 40 ? 'var(--color-accent)' : 'var(--color-warn)'
  const r = 15, c = 2 * Math.PI * r
  return (
    <span className="inline-flex items-center gap-1.5" title={`Your CV covers ${fit.score}% of the skills this advert mentions`}>
      <svg width={compact ? 30 : 38} height={compact ? 30 : 38} viewBox="0 0 38 38" aria-hidden="true">
        <circle cx="19" cy="19" r={r} fill="none" stroke="var(--color-line)" strokeWidth="4" />
        <circle cx="19" cy="19" r={r} fill="none" stroke={tone} strokeWidth="4" strokeLinecap="round"
          strokeDasharray={`${(fit.score / 100) * c} ${c}`} transform="rotate(-90 19 19)" />
        <text x="19" y="23" textAnchor="middle" fontSize="11" fontWeight="700" fill="var(--color-ink)">{fit.score}</text>
      </svg>
      {!compact && <span className="text-[12px] font-semibold leading-tight text-muted">match</span>}
    </span>
  )
}

export function highlight(text: string, words: string[]): ReactNode {
  if (!words.length) return text
  const rx = new RegExp(`(${words.map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`, 'gi')
  return text.split(rx).map((p, i) =>
    i % 2 ? <mark key={i} className="rounded bg-mark px-0.5 text-ink">{p}</mark> : <Fragment key={i}>{p}</Fragment>)
}

const STAGE_LABEL: Record<Stage, string> = { saved: 'Saved', applied: 'Applied', interview: 'Interview', offer: 'Offer', rejected: 'Closed' }

export function JobCard({ job, stage, onOpen, onSave, active, index = 0 }: {
  job: Job; stage?: Stage; onOpen: () => void; onSave: () => void; active?: boolean; index?: number
}) {
  const place = placeOf(job)
  const early = ['Internship', 'Graduate', 'Apprenticeship'].includes(job.job_type)
  return (
    <article style={{ animationDelay: `${Math.min(index, 8) * 35}ms` }}
      className={`rise group relative flex flex-col rounded-2xl border bg-surface p-4 shadow-[var(--shadow-card)] transition hover:-translate-y-0.5 hover:border-accent/50 ${active ? 'border-accent ring-2 ring-accent/20' : 'border-line'}`}>
      <div className="flex items-start gap-3">
        <Monogram name={job.company} />
        <div className="min-w-0 flex-1">
          <p className="flex flex-wrap items-center gap-x-1.5 text-[13px] text-muted">
            <span className="font-semibold text-ink">{job.company}</span>
            {place && <span>· {place}</span>}
            {job.is_new && <span className="rounded-full bg-accent px-1.5 text-[10.5px] font-bold uppercase tracking-wide text-white">New</span>}
          </p>
          <h3 className="mt-0.5 font-display text-[16.5px] font-bold leading-snug tracking-[-0.01em]">
            <button onClick={onOpen} className="text-left after:absolute after:inset-0 after:rounded-2xl group-hover:text-accent">{job.title}</button>
          </h3>
        </div>
        {job.fit && <div className="relative z-10"><FitMeter fit={job.fit} compact /></div>}
      </div>

      <div className="mt-2.5 flex flex-wrap items-center gap-1.5 text-[12px]">
        <span className={`rounded-md px-1.5 py-0.5 font-semibold ${early ? 'bg-accent-soft text-accent' : 'bg-paper text-muted'}`}>{job.job_type}</span>
        <span className="rounded-md bg-paper px-1.5 py-0.5 text-muted">{job.category}</span>
        {job.distance_km != null && job.distance_km > 3 && <span className="inline-flex items-center gap-0.5 rounded-md bg-paper px-1.5 py-0.5 text-muted"><Navigation className="size-3" />{job.distance_km} km</span>}
        {job.remote ? <span className="inline-flex items-center gap-1 rounded-md bg-paper px-1.5 py-0.5 text-muted"><Wifi className="size-3" />Remote option</span> : null}
        {job.salary && <span className="rounded-md bg-paper px-1.5 py-0.5 text-muted">{job.salary}</span>}
        {job.emails.length > 0 && <span className="inline-flex items-center gap-1 rounded-md bg-paper px-1.5 py-0.5 text-muted"><Mail className="size-3" />Apply by email</span>}
      </div>

      {job.snippet && (
        <p className="mt-2.5 line-clamp-2 text-[13.5px] leading-relaxed text-muted">{highlight(job.snippet, job.matched ?? [])}</p>
      )}

      <div className="relative z-10 mt-auto flex items-center gap-2 pt-3.5">
        <SponsorPill signal={job.sponsorship_signal} />
        <span className="flex-1" />
        <button onClick={onSave} aria-pressed={!!stage}
          className={`inline-flex items-center gap-1 rounded-lg px-2.5 py-1.5 text-[13px] font-semibold transition ${stage ? 'bg-accent-soft text-accent' : 'text-muted hover:bg-paper hover:text-ink'}`}>
          {stage ? <BookmarkCheck className="size-4" /> : <Bookmark className="size-4" />}{stage ? STAGE_LABEL[stage] : 'Save'}
        </button>
        <a href={job.url} target="_blank" rel="noopener noreferrer"
          className="inline-flex items-center gap-1 rounded-lg bg-ink px-3 py-1.5 text-[13px] font-semibold text-white transition hover:bg-navy-2">
          Apply<ArrowUpRight className="size-3.5" />
        </a>
      </div>
    </article>
  )
}
