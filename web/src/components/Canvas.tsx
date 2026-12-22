import { House, ArrowUpDown, Bell, BellRing, Briefcase, ChevronDown, LoaderCircle, Map as MapIcon, MapPin, Sparkles, UserRound, Wifi, X } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import {
  api, describe, EMPTY_FILTERS, isFiltered, placeOf,
  type Alert, type Filters, type Job, type JobsBlock, type Overview, type PlacesBlock, type Stage, type TrackItem,
} from '../api'
import { Home } from './Home'
import { JobCard, Monogram } from './JobCard'
import { UkMap } from './UkMap'

export type Tab = 'home' | 'jobs' | 'map' | 'apps'
type Sort = 'best' | 'fit' | 'new' | 'near'

export function Canvas({
  tab, setTab, blocks, filters, places, overview, stages, tracker, openId, hasProfile, watching,
  onOpen, onSave, onStage, onRemoveFilter, onWatch, onAsk, onProfile, onClose, name, refreshKey, onAlert,
}: {
  name: string; refreshKey: number; onAlert: (a: Alert) => void
  tab: Tab; setTab: (t: Tab) => void; blocks: JobsBlock[]; filters: Filters; places: PlacesBlock | null
  overview: Overview | null; stages: Record<string, Stage>; tracker: TrackItem[]; openId: string | null
  hasProfile: boolean; watching: boolean
  onOpen: (id: string) => void; onSave: (j: Job) => void; onStage: (i: TrackItem, s: Stage | '') => void
  onRemoveFilter: (k: keyof Filters, v?: string) => void; onWatch: () => void; onAsk: (t: string) => void
  onProfile: () => void; onClose?: () => void
}) {
  const total = blocks.reduce((n, b) => n + b.total, 0)
  const tabs: { id: Tab; label: string; icon: typeof Briefcase; count?: number }[] = [
    { id: 'home', label: 'Home', icon: House },
    { id: 'jobs', label: 'Jobs', icon: Briefcase, count: blocks.length ? total : undefined },
    { id: 'map', label: 'Map', icon: MapIcon },
    { id: 'apps', label: 'My applications', icon: BellRing, count: tracker.length || undefined },
  ]
  return (
    <div className="flex h-full min-w-0 flex-col">
      <div className="flex items-center gap-1 border-b border-line bg-surface px-4 pt-2 lg:px-6">
        {tabs.map(t => (
          <button key={t.id} onClick={() => setTab(t.id)} aria-current={tab === t.id}
            className={`relative flex items-center gap-1.5 px-3 pb-2.5 pt-2 text-[14px] font-semibold transition ${tab === t.id ? 'text-ink' : 'text-muted hover:text-ink'}`}>
            <t.icon className="size-4" />{t.label}
            {t.count !== undefined && <span className={`rounded-full px-1.5 text-[11.5px] ${tab === t.id ? 'bg-accent text-white' : 'bg-paper text-muted'}`}>{t.count.toLocaleString('en-GB')}</span>}
            {tab === t.id && <span className="absolute inset-x-2 -bottom-px h-0.5 rounded-full bg-accent" />}
          </button>
        ))}
        <span className="flex-1" />
        {onClose && <button onClick={onClose} className="mb-1.5 rounded-lg p-1.5 hover:bg-paper lg:hidden" aria-label="Back to chat"><X className="size-5" /></button>}
      </div>

      <div className="scroll-thin min-h-0 flex-1 overflow-y-auto">
        {tab === 'home' && <Home name={name} stages={stages} refreshKey={refreshKey} openId={openId} onOpen={onOpen} onSave={onSave}
          onAsk={onAsk} onProfile={onProfile} onApps={() => setTab('apps')} onAlert={onAlert} />}
        {tab === 'jobs' && (blocks.length
          ? <JobsView blocks={blocks} filters={filters} stages={stages} openId={openId} hasProfile={hasProfile} watching={watching}
              onOpen={onOpen} onSave={onSave} onRemoveFilter={onRemoveFilter} onWatch={onWatch} onProfile={onProfile} />
          : <Start overview={overview} hasProfile={hasProfile} onAsk={onAsk} onProfile={onProfile} />)}
        {tab === 'map' && <MapView places={places} filters={filters} onAsk={onAsk} />}
        {tab === 'apps' && <AppsView items={tracker} onOpen={onOpen} onStage={onStage} onAsk={onAsk} />}
      </div>
    </div>
  )
}

/* ------------------------------------------------------------------ jobs */
function JobsView({ blocks, filters, stages, openId, hasProfile, watching, onOpen, onSave, onRemoveFilter, onWatch, onProfile }: {
  blocks: JobsBlock[]; filters: Filters; stages: Record<string, Stage>; openId: string | null; hasProfile: boolean; watching: boolean
  onOpen: (id: string) => void; onSave: (j: Job) => void; onRemoveFilter: (k: keyof Filters, v?: string) => void
  onWatch: () => void; onProfile: () => void
}) {
  const main = blocks[0]
  const [jobs, setJobs] = useState<Job[]>(main.jobs)
  const [loading, setLoading] = useState(false)
  const [sort, setSort] = useState<Sort>('best')
  useEffect(() => { setJobs(main.jobs); setSort(main.sort === 'fit' ? 'fit' : 'best') }, [main])

  const loadAll = async () => {
    setLoading(true)
    try { setJobs((await api.jobs(main.filters, 400, main.text || '', main.sort || '')).jobs) } finally { setLoading(false) }
  }
  const sorted = useMemo(() => sortJobs(jobs, sort), [jobs, sort])
  const hasDistance = jobs.some(j => j.distance_km != null)
  const title = main.kind === 'nearest' ? `Nearest ${describe({ ...main.filters, locations: [], near_km: 0 })}`
    : main.kind === 'new' ? 'New since the last update' : isFiltered(filters) ? cap(describe(filters)) : 'All jobs'

  return (
    <div className="px-4 pb-10 pt-5 lg:px-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="font-display text-[22px] font-bold tracking-[-0.02em]">{title}</h2>
          <p className="mt-0.5 text-[13.5px] text-muted">
            {main.total.toLocaleString('en-GB')} {main.total === 1 ? 'job' : 'jobs'} at {main.counts.companies} licensed {main.counts.companies === 1 ? 'sponsor' : 'sponsors'}
            {main.counts.sponsor_yes ? ` · ${main.counts.sponsor_yes} say they sponsor` : ''}
          </p>
        </div>
        <label className="inline-flex items-center gap-1.5 rounded-xl border border-line bg-surface px-2.5 py-1.5 text-[13px] font-semibold">
          <ArrowUpDown className="size-3.5 text-muted" /><span className="sr-only">Sort by</span>
          <select value={sort} onChange={e => setSort(e.target.value as Sort)} className="bg-transparent outline-none">
            <option value="best">Sponsorship first</option>
            {hasProfile && <option value="fit">Best match for my CV</option>}
            <option value="new">Newest first</option>
            {hasDistance && <option value="near">Nearest first</option>}
          </select>
        </label>
      </div>

      {(isFiltered(filters)) && (
        <div className="mt-3 flex flex-wrap items-center gap-1.5">
          <FilterChips filters={filters} onRemove={onRemoveFilter} />
          <button onClick={onWatch} disabled={watching}
            className="ml-auto inline-flex items-center gap-1.5 rounded-full bg-navy px-3 py-1 text-[12.5px] font-semibold text-white transition hover:bg-navy-2 disabled:bg-yes-soft disabled:text-yes">
            {watching ? <><BellRing className="size-3.5" />Watching for new ones</> : <><Bell className="size-3.5" />Notify me about new ones</>}
          </button>
        </div>
      )}

      {!hasProfile && (
        <button onClick={onProfile} className="mt-4 flex w-full items-center gap-3 rounded-2xl border border-dashed border-accent/40 bg-accent-soft/60 px-4 py-3 text-left transition hover:border-accent">
          <UserRound className="size-5 shrink-0 text-accent" />
          <span className="text-[13.5px]"><strong>Add your CV</strong> to see your match score on every job and which skills to mention.</span>
        </button>
      )}

      <div className="mt-4 grid gap-3 2xl:grid-cols-2">
        {sorted.map((j, i) => <JobCard key={j.id} job={j} index={i} stage={stages[j.id]} active={openId === j.id} onOpen={() => onOpen(j.id)} onSave={() => onSave(j)} />)}
      </div>
      {!main.kind && main.total > jobs.length && (
        <button onClick={loadAll} className="mx-auto mt-4 flex items-center gap-1.5 rounded-xl border border-line bg-surface px-4 py-2 text-[13.5px] font-semibold hover:border-accent hover:text-accent">
          {loading ? <LoaderCircle className="size-4 animate-spin" /> : <ChevronDown className="size-4" />}
          Show all {main.total.toLocaleString('en-GB')}
        </button>
      )}

      {blocks.slice(1).map((b, k) => (
        <section key={k} className="mt-8">
          <h3 className="flex items-center gap-2 font-display text-[17px] font-bold"><Sparkles className="size-4 text-accent" />
            {b.kind === 'related' ? 'Found by reading the descriptions' : b.kind === 'nearest' ? 'Closest alternatives' : 'More'}</h3>
          <p className="mt-0.5 text-[13px] text-muted">{b.kind === 'related' ? 'The job title doesn’t say it, but the description is clearly about this field.' : ''}</p>
          <div className="mt-3 grid gap-3 2xl:grid-cols-2">
            {sortJobs(b.jobs, sort).map((j, i) => <JobCard key={j.id} job={j} index={i} stage={stages[j.id]} active={openId === j.id} onOpen={() => onOpen(j.id)} onSave={() => onSave(j)} />)}
          </div>
        </section>
      ))}
    </div>
  )
}

function sortJobs(jobs: Job[], sort: Sort) {
  const s = [...jobs]
  if (sort === 'fit') s.sort((a, b) => (b.fit?.score ?? -1) - (a.fit?.score ?? -1))
  if (sort === 'new') s.sort((a, b) => (b.first_seen || '').localeCompare(a.first_seen || ''))
  if (sort === 'near') s.sort((a, b) => (a.distance_km ?? 1e9) - (b.distance_km ?? 1e9))
  return s
}
const cap = (s: string) => s[0].toUpperCase() + s.slice(1)

function FilterChips({ filters, onRemove }: { filters: Filters; onRemove: (k: keyof Filters, v?: string) => void }) {
  const f = { ...EMPTY_FILTERS, ...filters }
  const chips: { key: keyof Filters; value?: string; label: string }[] = []
  f.categories.forEach(v => chips.push({ key: 'categories', value: v, label: v }))
  f.job_types.forEach(v => chips.push({ key: 'job_types', value: v, label: v }))
  f.locations.forEach(v => chips.push({ key: 'locations', value: v, label: cap(v) }))
  if (f.near_km && f.locations.length) chips.push({ key: 'near_km', label: `Within ${f.near_km} km` })
  f.keywords.forEach(v => chips.push({ key: 'keywords', value: v, label: `Mentions “${v}”` }))
  f.exclude.forEach(v => chips.push({ key: 'exclude', value: v, label: `No ${v} roles` }))
  if (f.hide_no_sponsorship) chips.push({ key: 'hide_no_sponsorship', label: 'Hide “no sponsorship”' })
  return (
    <>
      {chips.map(c => (
        <span key={c.key + (c.value ?? '')} className="inline-flex items-center gap-1 rounded-full border border-line bg-surface py-0.5 pl-2.5 pr-1 text-[12.5px] font-medium">
          {c.label}
          <button onClick={() => onRemove(c.key, c.value)} className="rounded-full p-0.5 text-muted hover:bg-paper hover:text-ink" aria-label={`Remove ${c.label}`}><X className="size-3" /></button>
        </span>
      ))}
    </>
  )
}

/* ------------------------------------------------------------------ before the first search */
function Start({ overview, hasProfile, onAsk, onProfile }: {
  overview: Overview | null; hasProfile: boolean; onAsk: (t: string) => void; onProfile: () => void
}) {
  const cats = (overview?.categories ?? []).filter(c => c.name !== 'Other').slice(0, 10)
  const types = (overview?.job_types ?? []).filter(t => ['Internship', 'Graduate', 'Apprenticeship'].includes(t.name))
  return (
    <div className="mx-auto max-w-3xl px-6 pb-12 pt-10">
      <div className="rounded-3xl bg-navy p-7 text-white">
        <p className="text-[13px] font-semibold text-white/60">Right now</p>
        <p className="mt-1 font-display text-[30px] font-bold leading-tight tracking-[-0.02em]">
          {overview ? overview.open_jobs.toLocaleString('en-GB') : '…'} open jobs at {overview?.employers ?? '…'} employers who can sponsor a visa
        </p>
        <p className="mt-2 max-w-[56ch] text-[14px] text-white/70">Every employer here is on the Home Office register of licensed sponsors. I check for new jobs every few hours.</p>
        {!hasProfile && (
          <button onClick={onProfile} className="mt-5 inline-flex items-center gap-2 rounded-xl bg-white px-4 py-2.5 text-[14px] font-semibold text-navy hover:bg-accent-soft">
            <UserRound className="size-4" />Add your CV for personal matches
          </button>
        )}
      </div>
      {types.length > 0 && (
        <>
          <h3 className="mt-8 font-display text-[17px] font-bold">Early-career roles</h3>
          <div className="mt-3 grid gap-2 sm:grid-cols-3">
            {types.map(t => (
              <button key={t.name} onClick={() => onAsk(`Show me ${t.name.toLowerCase()} roles`)}
                className="rounded-2xl border border-line bg-surface p-4 text-left shadow-[var(--shadow-card)] transition hover:-translate-y-0.5 hover:border-accent">
                <span className="block font-display text-[26px] font-bold">{t.count}</span>
                <span className="text-[13.5px] text-muted">{t.name === 'Internship' ? 'Internships' : t.name === 'Graduate' ? 'Graduate roles' : 'Apprenticeships'}</span>
              </button>
            ))}
          </div>
        </>
      )}
      <h3 className="mt-8 font-display text-[17px] font-bold">Browse by field</h3>
      <div className="mt-3 flex flex-wrap gap-2">
        {cats.map(c => (
          <button key={c.name} onClick={() => onAsk(`Show me ${c.name.split(' / ')[0]} jobs`)}
            className="rounded-full border border-line bg-surface px-3.5 py-1.5 text-[13.5px] font-medium transition hover:border-accent hover:text-accent">
            {c.name.split(' / ')[0]} <span className="text-muted">{c.count}</span>
          </button>
        ))}
      </div>
    </div>
  )
}

/* ------------------------------------------------------------------ map */
function MapView({ places, filters, onAsk }: { places: PlacesBlock | null; filters: Filters; onAsk: (t: string) => void }) {
  const pick = (p: string) => onAsk(p.startsWith('Remote') ? 'Show those jobs that can be done remotely' : `Show those jobs in ${p}`)
  const max = Math.max(1, ...(places?.cities ?? []).map(c => c.count))
  return (
    <div className="grid h-full min-h-[560px] grid-rows-[minmax(320px,1fr)_auto] xl:grid-cols-[1fr_300px] xl:grid-rows-1">
      <UkMap points={places?.points ?? []} onPick={pick} className="h-full rounded-none border-0" />
      <div className="scroll-thin overflow-y-auto border-t border-line bg-surface p-5 xl:border-l xl:border-t-0">
        <h2 className="font-display text-[18px] font-bold leading-tight">Where {isFiltered(filters) ? `the ${describe(filters)} are` : 'the jobs are'}</h2>
        <p className="mt-1 text-[13px] text-muted">
          {places?.total ? `${places.total.toLocaleString('en-GB')} jobs${places.remote ? `, ${places.remote} with a remote option` : ''}. Click a place to see its jobs.` : 'No jobs match here yet.'}
        </p>
        <ul className="mt-4 space-y-2">
          {(places?.cities ?? []).map(c => (
            <li key={c.name}>
              <button onClick={() => pick(c.name)} className="group w-full text-left">
                <span className="flex items-baseline justify-between text-[13.5px]">
                  <span className="inline-flex items-center gap-1.5 font-medium group-hover:text-accent">
                    {c.name.startsWith('Remote') ? <Wifi className="size-3.5 text-muted" /> : <MapPin className="size-3.5 text-muted" />}{c.name}
                  </span>
                  <span className="tabular-nums text-muted">{c.count}</span>
                </span>
                <span className="mt-1 block h-1.5 rounded-full bg-paper">
                  <span className="block h-1.5 rounded-full bg-accent/60 group-hover:bg-accent" style={{ width: `${(c.count / max) * 100}%` }} />
                </span>
              </button>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}

/* ------------------------------------------------------------------ applications */
const COLS: { id: Stage; label: string; hint: string }[] = [
  { id: 'saved', label: 'Saved', hint: 'Apply while they’re fresh' },
  { id: 'applied', label: 'Applied', hint: 'Follow up after two weeks' },
  { id: 'interview', label: 'Interview', hint: 'Prepare your stories' },
  { id: 'offer', label: 'Offer', hint: 'Check sponsorship in writing' },
]

function AppsView({ items, onOpen, onStage, onAsk }: {
  items: TrackItem[]; onOpen: (id: string) => void; onStage: (i: TrackItem, s: Stage | '') => void; onAsk: (t: string) => void
}) {
  if (!items.length) return (
    <div className="mx-auto max-w-md px-6 py-20 text-center">
      <span className="mx-auto grid size-14 place-items-center rounded-2xl bg-accent-soft text-accent"><Briefcase className="size-6" /></span>
      <h2 className="mt-4 font-display text-[20px] font-bold">Your applications live here</h2>
      <p className="mt-2 text-[14px] leading-relaxed text-muted">Press <strong>Save</strong> on any job, then move it along as you apply and hear back. I’ll remind you about saved jobs you haven’t applied to yet.</p>
      <button onClick={() => onAsk('Show me internships')} className="mt-5 rounded-xl bg-accent px-4 py-2 text-[14px] font-semibold text-white hover:brightness-110">Find jobs to save</button>
    </div>
  )
  const closed = items.filter(i => i.stage === 'rejected')
  return (
    <div className="px-4 pb-10 pt-5 lg:px-6">
      <h2 className="font-display text-[22px] font-bold tracking-[-0.02em]">My applications</h2>
      <p className="mt-0.5 text-[13.5px] text-muted">Most people send many applications for each offer. Keep going. Every one counts.</p>
      <div className="mt-4 grid gap-3 md:grid-cols-2 2xl:grid-cols-4">
        {COLS.map(c => {
          const list = items.filter(i => i.stage === c.id)
          return (
            <section key={c.id} className="rounded-2xl bg-surface/60 p-2 ring-1 ring-line">
              <h3 className="flex items-baseline justify-between px-2 pt-1 text-[14px] font-bold">{c.label}<span className="text-[12.5px] font-semibold text-muted">{list.length}</span></h3>
              <p className="px-2 text-[12px] text-muted">{c.hint}</p>
              <div className="mt-2 space-y-2">
                {list.map(i => <TrackCard key={i.id} item={i} onOpen={onOpen} onStage={onStage} />)}
              </div>
            </section>
          )
        })}
      </div>
      {closed.length > 0 && (
        <details className="mt-6">
          <summary className="cursor-pointer text-[13.5px] font-semibold text-muted">Closed ({closed.length})</summary>
          <div className="mt-2 grid gap-2 md:grid-cols-2 2xl:grid-cols-4">{closed.map(i => <TrackCard key={i.id} item={i} onOpen={onOpen} onStage={onStage} />)}</div>
        </details>
      )}
    </div>
  )
}

function TrackCard({ item, onOpen, onStage }: { item: TrackItem; onOpen: (id: string) => void; onStage: (i: TrackItem, s: Stage | '') => void }) {
  const days = Math.floor((Date.now() - new Date(item.history.at(-1)?.at ?? item.updated).getTime()) / 86400000)
  return (
    <div className="rounded-xl border border-line bg-surface p-3 shadow-[var(--shadow-card)]">
      <div className="flex gap-2.5">
        <Monogram name={item.company} size={32} />
        <div className="min-w-0">
          <button onClick={() => onOpen(item.id)} className="text-left text-[13.5px] font-semibold leading-snug hover:text-accent">{item.title}</button>
          <p className="truncate text-[12.5px] text-muted">{item.company}{item.place ? ` · ${placeOf({ place: item.place })}` : ''}</p>
        </div>
      </div>
      <div className="mt-2 flex items-center justify-between gap-2">
        <span className="text-[11.5px] text-muted">{days <= 0 ? 'Today' : `${days} day${days === 1 ? '' : 's'} ago`}</span>
        <select value={item.stage} onChange={e => onStage(item, e.target.value as Stage | '')} aria-label={`Stage for ${item.title}`}
          className="rounded-lg border border-line bg-paper px-1.5 py-1 text-[12px] font-semibold outline-none">
          <option value="saved">Saved</option><option value="applied">Applied</option><option value="interview">Interview</option>
          <option value="offer">Offer</option><option value="rejected">Closed</option><option value="">Remove</option>
        </select>
      </div>
    </div>
  )
}
