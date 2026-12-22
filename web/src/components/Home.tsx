import { ArrowRight, BellRing, Briefcase, Lightbulb, RefreshCw, Sparkles, UserRound } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, type Alert, type Job, type Stage, type TrackItem } from '../api'
import { JobCard, Monogram } from './JobCard'
import { RichText } from './RichText'

export type HomeData = {
  since: string | null; first_visit: boolean; new_total: number; new_all: number; new_jobs: Job[]
  best_matches: Job[]; has_profile: boolean; alerts: (Alert & { new: number })[]
  stages: Record<Stage, number>; applications: number; nudges: string[]; recent_apps: TrackItem[]
  stats: { open_jobs: number; employers: number; sponsor_yes: number; last_run: string | null; schedule?: { every_hours: number; next: string | null } }
}

const STAGE_LABEL: Record<Stage, string> = { saved: 'Saved', applied: 'Applied', interview: 'Interview', offer: 'Offer', rejected: 'Closed' }

function ago(iso: string | null) {
  if (!iso) return ''
  const m = Math.round((Date.now() - new Date(iso).getTime()) / 60000)
  if (m < 60) return `${Math.max(m, 1)} minute${m === 1 ? '' : 's'} ago`
  const h = Math.round(m / 60)
  if (h < 48) return `${h} hour${h === 1 ? '' : 's'} ago`
  return `${Math.round(h / 24)} days ago`
}
const greet = () => { const h = new Date().getHours(); return h < 5 ? 'Up late' : h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening' }

/** The signed-in Home: what changed, where you're strongest, and what to do next. */
export function Home({ name, stages, refreshKey, openId, onOpen, onSave, onAsk, onProfile, onApps, onAlert }: {
  name: string; stages: Record<string, Stage>; refreshKey: number; openId: string | null
  onOpen: (id: string) => void; onSave: (j: Job) => void; onAsk: (t: string) => void; onProfile: () => void
  onApps: () => void; onAlert: (a: Alert) => void
}) {
  const [d, setD] = useState<HomeData | null>(null)
  const [err, setErr] = useState('')
  useEffect(() => { api.home().then(x => { setD(x); setErr('') }).catch(e => setErr(e.message)) }, [refreshKey])

  if (err) return <p className="p-8 text-[14px] text-no">{err}</p>
  if (!d) return (
    <div className="mx-auto max-w-5xl space-y-4 px-6 py-8" aria-busy="true" aria-label="Loading your home page">
      <div className="h-10 w-72 animate-pulse rounded-lg bg-line" />
      <div className="grid gap-3 sm:grid-cols-3">{[0, 1, 2].map(i => <div key={i} className="h-24 animate-pulse rounded-2xl bg-line/70" />)}</div>
      <div className="h-64 animate-pulse rounded-2xl bg-line/60" />
    </div>
  )

  const active = d.stages.saved + d.stages.applied + d.stages.interview + d.stages.offer
  const newLine = d.first_visit
    ? `${d.new_all.toLocaleString('en-GB')} jobs arrived in the last week.`
    : d.new_total
      ? `${d.new_total.toLocaleString('en-GB')} new ${d.alerts.length ? 'matching your saved searches' : 'jobs'} since your last visit ${ago(d.since)}.`
      : `Nothing new ${d.alerts.length ? 'for your saved searches ' : ''}since your last visit ${ago(d.since)}. I’ll keep checking.`

  return (
    <div className="mx-auto max-w-5xl px-5 pb-14 pt-7 lg:px-8">
      {/* ---------------- greeting */}
      <h1 className="font-display text-[30px] font-extrabold leading-tight tracking-[-0.03em]">{greet()}{name ? `, ${name}` : ''}.</h1>
      <p className="mt-1.5 text-[15.5px] text-muted">{newLine}</p>

      {/* ---------------- numbers that matter to you */}
      <div className="mt-6 grid gap-3 sm:grid-cols-3">
        <Stat label="New for you" value={d.first_visit ? d.new_all : d.new_total} hint={d.stats.last_run ? `Last checked ${ago(d.stats.last_run)}` : ''} />
        <Stat label="Say they sponsor visas" value={d.stats.sponsor_yes} hint={`of ${d.stats.open_jobs.toLocaleString('en-GB')} open jobs`} />
        <button onClick={onApps} className="rounded-2xl bg-surface p-4 text-left ring-1 ring-line transition hover:ring-accent">
          <p className="text-[13px] text-muted">Applications in progress</p>
          <p className="mt-0.5 font-display text-[28px] font-bold tabular-nums">{active}</p>
          <p className="text-[12.5px] text-muted">{d.stages.interview ? `${d.stages.interview} at interview` : d.stages.applied ? `${d.stages.applied} applied` : 'Save jobs to track them'}</p>
        </button>
      </div>

      {/* ---------------- nudges */}
      {d.nudges.length > 0 && (
        <section className="mt-5 rounded-2xl border border-warn/30 bg-warn-soft/60 p-4" aria-label="Reminders">
          {d.nudges.map((n, i) => (
            <div key={i} className={`flex gap-2.5 text-[14px] leading-relaxed ${i ? 'mt-2' : ''}`}>
              <Lightbulb className="mt-0.5 size-4 shrink-0 text-warn" aria-hidden /><RichText text={n} />
            </div>
          ))}
        </section>
      )}

      {/* ---------------- CV prompt */}
      {!d.has_profile && (
        <button onClick={onProfile} className="mt-5 flex w-full items-center gap-4 rounded-2xl bg-navy p-5 text-left text-white transition hover:bg-navy-2">
          <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-white/10"><UserRound className="size-5" aria-hidden /></span>
          <span className="flex-1"><span className="block font-display text-[17px] font-bold">Add your CV to see your best matches</span>
            <span className="text-[14px] text-white/70">I’ll score every job against your skills and show which ones to mention.</span></span>
          <ArrowRight className="size-5 shrink-0" aria-hidden />
        </button>
      )}

      {/* ---------------- best matches */}
      {d.best_matches.length > 0 && (
        <Section title="Your best matches" icon={Sparkles} hint="Jobs where your CV covers the most skills, sponsorship first. Ones that say they can’t sponsor are left out."
          action={<button onClick={() => onAsk('Which jobs fit my CV best?')} className="text-[13.5px] font-semibold text-accent hover:underline">See all</button>}>
          <div className="grid gap-3 xl:grid-cols-2">
            {d.best_matches.slice(0, 4).map((j, i) => <JobCard key={j.id} job={j} index={i} stage={stages[j.id]} active={openId === j.id} onOpen={() => onOpen(j.id)} onSave={() => onSave(j)} />)}
          </div>
        </Section>
      )}

      {/* ---------------- new since last visit */}
      <Section title={d.first_visit ? 'New this week' : 'New since your last visit'} icon={RefreshCw}
        hint={d.alerts.length ? 'Matching your saved searches, best matches first.' : 'Save a search to narrow this down to what you want.'}>
        {d.new_jobs.length ? (
          <div className="grid gap-3 xl:grid-cols-2">
            {d.new_jobs.slice(0, 4).map((j, i) => <JobCard key={j.id} job={j} index={i} stage={stages[j.id]} active={openId === j.id} onOpen={() => onOpen(j.id)} onSave={() => onSave(j)} />)}
          </div>
        ) : <Empty text="No new jobs yet. Updates run every few hours, and anything that matches will be here." />}
      </Section>

      <div className="mt-10 grid gap-6 lg:grid-cols-2">
        {/* ---------------- saved searches */}
        <section>
          <h2 className="flex items-center gap-2 font-display text-[18px] font-bold"><BellRing className="size-4 text-accent" aria-hidden />Saved searches</h2>
          {d.alerts.length ? (
            <ul className="mt-3 divide-y divide-line rounded-2xl bg-surface ring-1 ring-line">
              {d.alerts.map(a => (
                <li key={a.id}>
                  <button onClick={() => onAlert(a)} className="flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-paper">
                    <span className="min-w-0 flex-1 truncate text-[14px] font-medium">{a.label}</span>
                    {a.new > 0 ? <span className="rounded-full bg-accent px-2 py-0.5 text-[12px] font-bold text-white">{a.new} new</span>
                      : <span className="text-[12.5px] text-muted">Nothing new</span>}
                  </button>
                </li>
              ))}
            </ul>
          ) : <Empty text="Search for something, then press “Notify me about new ones” to be told when matching jobs appear." />}
        </section>

        {/* ---------------- applications */}
        <section>
          <h2 className="flex items-center gap-2 font-display text-[18px] font-bold"><Briefcase className="size-4 text-accent" aria-hidden />Recent applications</h2>
          {d.recent_apps.length ? (
            <ul className="mt-3 divide-y divide-line rounded-2xl bg-surface ring-1 ring-line">
              {d.recent_apps.map(a => (
                <li key={a.id}>
                  <button onClick={() => onOpen(a.id)} className="flex w-full items-center gap-3 px-4 py-3 text-left hover:bg-paper">
                    <Monogram name={a.company} size={30} />
                    <span className="min-w-0 flex-1"><span className="block truncate text-[14px] font-medium">{a.title}</span>
                      <span className="block truncate text-[12.5px] text-muted">{a.company}</span></span>
                    <span className="rounded-md bg-paper px-2 py-0.5 text-[12px] font-semibold">{STAGE_LABEL[a.stage]}</span>
                  </button>
                </li>
              ))}
            </ul>
          ) : <Empty text="Press Save on any job to start tracking it here." />}
        </section>
      </div>
    </div>
  )
}

function Stat({ label, value, hint }: { label: string; value: number; hint: string }) {
  return (
    <div className="rounded-2xl bg-surface p-4 ring-1 ring-line">
      <p className="text-[13px] text-muted">{label}</p>
      <p className="mt-0.5 font-display text-[28px] font-bold tabular-nums">{value.toLocaleString('en-GB')}</p>
      <p className="text-[12.5px] text-muted">{hint}</p>
    </div>
  )
}

function Section({ title, icon: Icon, hint, action, children }: { title: string; icon: typeof Sparkles; hint: string; action?: React.ReactNode; children: React.ReactNode }) {
  return (
    <section className="mt-10">
      <div className="flex items-end justify-between gap-4">
        <div>
          <h2 className="flex items-center gap-2 font-display text-[20px] font-bold tracking-[-0.01em]"><Icon className="size-4 text-accent" aria-hidden />{title}</h2>
          <p className="mt-0.5 text-[13.5px] text-muted">{hint}</p>
        </div>
        {action}
      </div>
      <div className="mt-4">{children}</div>
    </section>
  )
}

function Empty({ text }: { text: string }) {
  return <p className="mt-3 rounded-2xl border border-dashed border-line-strong px-4 py-6 text-center text-[14px] text-muted">{text}</p>
}
