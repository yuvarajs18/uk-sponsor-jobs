import { ArrowUpRight, ChevronDown, FileText, LoaderCircle, Mail, MapPin, Navigation, Sparkles, Wifi } from 'lucide-react'
import { Fragment, useEffect, useState, type ReactNode } from 'react'
import { api, type Job, type JobsBlock as JB, type PlacesBlock as PB, type RunStatus } from '../api'
import { Stamp } from './Stamp'
import { UkMap } from './UkMap'

/* ------------------------------------------------------------------ jobs */
function highlight(text: string, words: string[]): ReactNode {
  if (!words.length) return text
  const rx = new RegExp(`(${words.map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|')})`, 'gi')
  return text.split(rx).map((p, i) =>
    i % 2 ? <mark key={i} className="rounded bg-accent-soft px-0.5 font-semibold text-ink">{p}</mark> : <Fragment key={i}>{p}</Fragment>)
}

export function JobRow({ job, onOpen, index }: { job: Job; onOpen: (id: string) => void; index?: number }) {
  const place = (job.place || job.location || '').replace(" (employer's office)", '')
  const early = job.job_type === 'Internship' || job.job_type === 'Graduate' || job.job_type === 'Apprenticeship'
  return (
    <li className="group relative flex gap-4 border-b border-line px-4 py-3.5 last:border-b-0 hover:bg-paper/70">
      <div className="min-w-0 flex-1">
        <h4 className="text-[15px] font-semibold leading-snug">
          <button onClick={() => onOpen(job.id)} className="text-left after:absolute after:inset-0 hover:text-accent">
            {job.title}
          </button>
        </h4>
        <p className="mt-0.5 flex flex-wrap items-center gap-x-1.5 text-[14px]">
          <span className="font-medium">{job.company}</span>
          {place && <span className="text-muted">· {place}</span>}
          {job.distance_km != null && job.distance_km > 3 && (
            <span className="inline-flex items-center gap-0.5 rounded-full bg-paper px-1.5 text-[11.5px] font-semibold text-muted">
              <Navigation className="size-2.5" />{job.distance_km} km away
            </span>
          )}
          {job.is_new && <span className="rounded-full bg-yes/15 px-1.5 text-[11px] font-bold text-yes">New</span>}
        </p>
        {job.snippet && (
          <p className={`mt-1.5 line-clamp-2 text-[13px] leading-snug ${job.matched?.length ? 'text-ink/80' : 'text-muted'}`}>
            {job.matched?.length ? <FileText className="mr-1 inline size-3 -translate-y-px text-accent" /> : null}
            {highlight(job.snippet, job.matched ?? [])}
          </p>
        )}
        <p className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-[12.5px] text-muted">
          <span className={early ? 'font-semibold text-accent' : ''}>{job.job_type}</span>
          <span>{job.category}</span>
          {job.remote ? <span className="inline-flex items-center gap-1"><Wifi className="size-3" />Remote option</span> : null}
          {job.salary && <span>{job.salary}</span>}
          {job.emails.length > 0 && <span className="inline-flex items-center gap-1"><Mail className="size-3" />Email to apply</span>}
        </p>
      </div>
      <div className="relative z-10 flex flex-col items-end justify-between gap-2">
        <Stamp signal={job.sponsorship_signal} size="sm" index={index} />
        <a href={job.url} target="_blank" rel="noopener noreferrer"
          className="inline-flex items-center gap-0.5 text-[12.5px] font-semibold text-accent hover:underline">
          Apply<ArrowUpRight className="size-3.5" />
        </a>
      </div>
    </li>
  )
}

export function JobsBlock({ block, onOpen }: { block: JB; onOpen: (id: string) => void }) {
  const [jobs, setJobs] = useState(block.jobs)
  const [expanded, setExpanded] = useState(false)
  const [loading, setLoading] = useState(false)
  const shown = expanded ? jobs : jobs.slice(0, 5)
  const c = block.counts

  const more = async () => {
    if (!block.kind && jobs.length < block.total && jobs.length < 200) {
      setLoading(true)
      try { setJobs((await api.jobs(block.filters, 200, block.text || '')).jobs) } finally { setLoading(false) }
    }
    setExpanded(true)
  }

  if (!block.total) return null
  return (
    <section className="mt-3 overflow-hidden rounded-2xl border border-line bg-surface shadow-[0_1px_0_var(--color-line)]">
      <header className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 border-b border-line px-4 py-2.5">
        <h3 className="inline-flex items-center gap-1.5 text-[14px] font-bold">
          {block.kind === 'nearest' && <><Navigation className="size-3.5 text-accent" />Closest {block.total}, nearest first</>}
          {block.kind === 'related' && <><Sparkles className="size-3.5 text-accent" />Found by reading the descriptions</>}
          {block.kind === 'new' && <><Sparkles className="size-3.5 text-yes" />New since the last update</>}
          {!block.kind && `${block.total.toLocaleString('en-GB')} ${block.total === 1 ? 'job' : 'jobs'}`}
        </h3>
        <p className="text-[12.5px] text-muted">
          {c.companies} {c.companies === 1 ? 'employer' : 'employers'}
          {c.sponsor_yes ? `, ${c.sponsor_yes} ${c.sponsor_yes === 1 ? 'says it sponsors' : 'say they sponsor'}` : ''}
          {c.sponsor_no ? `, ${c.sponsor_no} ${c.sponsor_no === 1 ? 'says it won’t sponsor' : 'say they won’t sponsor'}` : ''}
        </p>
      </header>
      <ul>{shown.map((j, i) => <JobRow key={j.id} job={j} onOpen={onOpen} index={i < 8 ? i : undefined} />)}</ul>
      {block.total > 5 && (
        <button onClick={expanded ? () => setExpanded(false) : more}
          className="flex w-full items-center justify-center gap-1.5 border-t border-line py-2.5 text-[13px] font-semibold text-accent hover:bg-paper/70">
          {loading ? <LoaderCircle className="size-4 animate-spin" /> : <ChevronDown className={`size-4 transition ${expanded ? 'rotate-180' : ''}`} />}
          {expanded ? 'Show fewer' : `Show all ${block.total.toLocaleString('en-GB')}`}
        </button>
      )}
      {expanded && block.total > jobs.length && (
        <p className="border-t border-line px-4 py-2 text-[12.5px] text-muted">Showing the first {jobs.length}. Ask me to narrow it down.</p>
      )}
    </section>
  )
}

/* ------------------------------------------------------------------ places */
export function PlacesBlock({ block, onPick }: { block: PB; onPick: (place: string) => void }) {
  const max = Math.max(1, ...block.cities.map(c => c.count))
  return (
    <section className="mt-3 overflow-hidden rounded-2xl border border-line bg-surface">
      <div className="grid gap-0 md:grid-cols-[1.3fr_1fr]">
        <UkMap points={block.points} onPick={onPick} className="h-72 rounded-none border-0 md:h-80" />
        <div className="border-t border-line p-4 md:border-l md:border-t-0">
          <h3 className="text-[14px] font-bold">Where the {block.total.toLocaleString('en-GB')} jobs are</h3>
          <ul className="mt-3 space-y-1.5">
            {block.cities.slice(0, 9).map(c => (
              <li key={c.name}>
                <button onClick={() => onPick(c.name)} className="group w-full text-left" title={`Show the jobs in ${c.name}`}>
                  <span className="flex items-baseline justify-between text-[13px]">
                    <span className="inline-flex items-center gap-1 group-hover:text-accent">
                      {c.name.startsWith('Remote') ? <Wifi className="size-3" /> : <MapPin className="size-3" />}{c.name}
                    </span>
                    <span className="tabular-nums text-muted">{c.count}</span>
                  </span>
                  <span className="mt-0.5 block h-1.5 rounded-full bg-line">
                    <span className="block h-1.5 rounded-full bg-accent/70 group-hover:bg-accent" style={{ width: `${(c.count / max) * 100}%` }} />
                  </span>
                </button>
              </li>
            ))}
          </ul>
          {block.regions.length > 1 && (
            <p className="mt-4 text-[12.5px] leading-relaxed text-muted">
              By region: {block.regions.slice(0, 6).map(r => `${r.name} ${r.count}`).join(', ')}
            </p>
          )}
        </div>
      </div>
    </section>
  )
}

/* ------------------------------------------------------------------ live search */
/** Live progress of a search. Only the newest one reports back; older ones (or ones from before the
    server restarted) just disappear once nothing is running. */
export function RefreshBlock({ runId, onDone, live }: { runId: number; onDone: (s: RunStatus) => void; live: boolean }) {
  const [s, setS] = useState<RunStatus | null>(null)
  const [finished, setFinished] = useState(false)
  useEffect(() => {
    if (finished) return
    let alive = true
    const tick = async () => {
      try {
        const st = await api.status()
        if (!alive) return
        setS(st)
        if (!st.running && (st.run_id >= runId || !live)) { setFinished(true); if (live && st.run_id === runId) onDone(st); return }
        if (!st.running && st.run_id < runId) { setFinished(true); return }  // server restarted mid-search
      } catch { /* server restarting; keep trying */ }
      if (alive) setTimeout(tick, 1500)
    }
    tick()
    return () => { alive = false }
  }, [runId, finished, onDone])

  if (finished) return null
  return (
    <div className="mt-3 rounded-2xl border border-dashed border-line-strong bg-surface px-4 py-3" aria-live="polite">
      <p className="flex items-center gap-2 text-[13.5px] font-semibold">
        <LoaderCircle className="size-4 animate-spin text-accent" />Searching career pages and job sites
      </p>
      <ul className="mt-2 space-y-0.5 text-[12px] text-muted">
        {(s?.log ?? []).slice(-4).map((l, i) => <li key={i} className="truncate">{l}</li>)}
      </ul>
    </div>
  )
}

/* ------------------------------------------------------------------ quick replies */
export function Suggestions({ items, onPick }: { items: string[]; onPick: (t: string) => void }) {
  return (
    <div className="mt-4 flex flex-wrap gap-2" aria-label="Suggested replies">
      {items.map(s => (
        <button key={s} onClick={() => onPick(s)}
          className="rounded-full border border-line-strong bg-surface px-3.5 py-1.5 text-[13px] font-medium transition hover:border-accent hover:bg-accent-soft hover:text-accent">
          {s}
        </button>
      ))}
    </div>
  )
}
