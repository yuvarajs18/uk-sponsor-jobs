import {
  ArrowUp, Bell, BellRing, Briefcase, ChevronRight, History, Map as MapIcon, MessageSquarePlus, Plug, RefreshCw,
  Home, House, LogOut, Trash2, UserRound, X,
} from 'lucide-react'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { linkProps, navigate } from './router'
import {
  api, auth, describe, EMPTY_FILTERS, type User,
  type Alert, type Block, type Filters, type Job, type JobsBlock, type Message, type Note, type Overview,
  type PlacesBlock as PB, type Profile, type RunStatus, type Stage, type TrackItem,
} from './api'
import { RefreshBlock, Suggestions } from './components/Blocks'
import { Canvas, type Tab } from './components/Canvas'
import { JobPanel } from './components/JobPanel'
import { ProfileModal } from './components/ProfileModal'
import { RichText } from './components/RichText'
import { InkFilter } from './components/Stamp'

type Chat = { id: string; title: string; messages: Message[]; filters: Filters; updated: number }
const noAnim = () => document.hidden || window.matchMedia('(prefers-reduced-motion: reduce)').matches
const uid = () => Math.random().toString(36).slice(2, 10)
const OLD_STORE = 'sponsor-jobs-chats'
/** Chats left in this browser by older versions (they now live in the database, per account). */
const loadLocal = (key: string): Chat[] => {
  try {
    const own = JSON.parse(localStorage.getItem(key) || '[]') as Chat[]
    const old = JSON.parse(localStorage.getItem(OLD_STORE) || '[]') as Chat[]
    return [...own, ...old].filter(c => c?.id && Array.isArray(c.messages) && c.messages.length)
  } catch { return [] }
}
/** What gets saved: long result lists are trimmed so a chat stays small (the page can load more). */
const forSaving = (c: Chat): Chat => ({
  ...c,
  messages: c.messages.map(m => ({
    ...m, blocks: m.blocks?.map(b => (b.type === 'jobs' && b.jobs.length > 30 ? { ...b, jobs: b.jobs.slice(0, 30) } : b)),
  })),
})
const newChat = (): Chat => ({ id: uid(), title: 'New chat', messages: [], filters: EMPTY_FILTERS, updated: Date.now() })
const THINKING = ['Reading job descriptions…', 'Checking the sponsor register…', 'Working out distances…', 'Putting it together…']
const STARTERS = [
  'I’m doing a master’s and want an internship near Manchester',
  'Graduate software roles that sponsor visas',
  'Roles mentioning PyTorch or computer vision',
  'Which jobs fit my CV best?',
]
const greeting = () => { const h = new Date().getHours(); return h < 5 ? 'Up late?' : h < 12 ? 'Good morning' : h < 18 ? 'Good afternoon' : 'Good evening' }
const jobsOf = (m?: Message) => (m?.blocks ?? []).filter((b): b is JobsBlock => b.type === 'jobs' && b.total > 0)

export default function App({ user, onSignedOut }: { user: User; onSignedOut: () => void }) {
  const STORE = `sponsor-jobs-chats:${user.id}`
  // A search typed on the home page arrives as ?q=… and starts a fresh chat.
  const firstQuery = useRef(new URLSearchParams(location.search).get('q'))
  // Chats come from the database once loaded; until then there's one fresh chat to type into.
  const [chats, setChats] = useState<Chat[]>(() => [newChat()])
  const [activeId, setActiveId] = useState(() => chats[0].id)
  const [chatsLoaded, setChatsLoaded] = useState(false)
  const savedAt = useRef<Record<string, number>>({})  // chat id -> the `updated` value last saved
  const [busy, setBusy] = useState(false)
  const [overview, setOverview] = useState<Overview | null>(null)
  const [jobId, setJobId] = useState<string | null>(null)
  const [places, setPlaces] = useState<PB | null>(null)
  const [tab, setTab] = useState<Tab>(() => (new URLSearchParams(location.search).get('q') ? 'jobs' : 'home'))
  const [homeKey, setHomeKey] = useState(0)  // bump to reload Home after saving jobs or a CV
  const [shownMsg, setShownMsg] = useState<string | null>(null)   // whose results the canvas shows
  const [mobileResults, setMobileResults] = useState(false)
  const [menu, setMenu] = useState<'' | 'bell' | 'claude' | 'history' | 'account'>('')
  const [alerts, setAlerts] = useState<Alert[]>([])
  const [notes, setNotes] = useState<Note[]>([])
  const [tracker, setTracker] = useState<TrackItem[]>([])
  const [profile, setProfile] = useState<Profile | null>(null)
  const [profileOpen, setProfileOpen] = useState(false)
  const [toast, setToast] = useState<string | null>(null)
  const scroller = useRef<HTMLDivElement>(null)
  const shownChat = useRef<string | null>(null)
  const seenNotes = useRef<Set<string> | null>(null)

  const chat = chats.find(c => c.id === activeId) ?? chats[0]
  const filters = { ...EMPTY_FILTERS, ...chat.filters }
  const unread = notes.filter(n => !n.read).length
  const stages = useMemo(() => Object.fromEntries(tracker.map(t => [t.id, t.stage])) as Record<string, Stage>, [tracker])
  const hasProfile = !!profile?.skills?.length

  // Canvas shows the chosen message's results, or the latest results in this chat.
  const resultMsg = useMemo(() => {
    const withJobs = chat.messages.filter(m => jobsOf(m).length)
    return withJobs.find(m => m.id === shownMsg) ?? withJobs.at(-1)
  }, [chat.messages, shownMsg])
  const canvasBlocks = jobsOf(resultMsg)

  // Load this account's chats, and move any still kept in this browser into the database (once).
  useEffect(() => {
    let alive = true
    ;(async () => {
      try {
        const server = (await api.chats()).chats as Chat[]
        const local = loadLocal(STORE).filter(l => !server.some(s => s.id === l.id))
        for (const c of local) await api.saveChat(forSaving(c)).catch(() => {})
        if (local.length) { localStorage.removeItem(STORE); localStorage.removeItem(OLD_STORE) }
        if (!alive) return
        const all = [...server, ...local].sort((a, b) => b.updated - a.updated)
        all.forEach(c => { savedAt.current[c.id] = c.updated })
        setChats(cs => {
          const mine = cs.filter(c => c.messages.length || c.id === cs[0].id)
          return [...mine, ...all.filter(s => !mine.some(c => c.id === s.id))]
        })
        // Reopen the latest conversation, unless a search from the home page just started a new one.
        if (!firstQuery.current && !new URLSearchParams(location.search).get('q') && all.length) {
          setActiveId(id => (chatsRef.current.find(c => c.id === id)?.messages.length ? id : all[0].id))
        }
      } catch { /* offline or signed out: keep working, saving resumes on the next change */ }
      finally { if (alive) setChatsLoaded(true) }
    })()
    return () => { alive = false }
  }, [STORE])

  // Save conversations that changed, shortly after they change.
  useEffect(() => {
    if (!chatsLoaded) return
    const t = setTimeout(() => {
      for (const c of chats) {
        if (!c.messages.length || savedAt.current[c.id] === c.updated) continue
        const at = c.updated
        api.saveChat(forSaving(c)).then(() => { savedAt.current[c.id] = at })
          .catch(e => setToast(`Couldn’t save this chat: ${(e as Error).message}`))
      }
    }, 700)
    return () => clearTimeout(t)
  }, [chats, chatsLoaded])
  useEffect(() => { document.title = 'Dashboard · Sponsor Jobs' }, [])
  useEffect(() => {
    api.overview().then(setOverview).catch(() => {})
    api.profile().then(setProfile).catch(() => {})
    api.tracker().then(r => setTracker(r.items)).catch(() => {})
  }, [])
  // eslint-disable-next-line react-hooks/exhaustive-deps
  useEffect(() => { api.places(filters).then(setPlaces).catch(() => {}) }, [JSON.stringify(chat.filters)])

  const refreshAlerts = useCallback(async () => {
    try {
      const r = await api.alerts()
      setAlerts(r.alerts); setNotes(r.notifications)
      const fresh = r.notifications.filter(n => !n.read && seenNotes.current && !seenNotes.current.has(n.id))
      seenNotes.current = new Set(r.notifications.map(n => n.id))
      if (fresh.length) {
        setToast(fresh[0].title)
        if ('Notification' in window && Notification.permission === 'granted')
          fresh.forEach(n => new Notification(n.title, { body: n.body.replace(/ Open http\S+/, '') }))
      }
    } catch { /* server restarting */ }
  }, [])
  useEffect(() => { refreshAlerts(); const t = setInterval(refreshAlerts, 60_000); return () => clearInterval(t) }, [refreshAlerts])
  useEffect(() => { if (!toast) return; const t = setTimeout(() => setToast(null), 6000); return () => clearTimeout(t) }, [toast])

  const lastMsg = chat.messages[chat.messages.length - 1]
  useEffect(() => {
    const box = scroller.current
    if (!box) return
    const el = lastMsg?.role === 'assistant' ? box.querySelector<HTMLElement>(`[data-msg="${lastMsg.id}"]`) : null
    const opening = shownChat.current !== chat.id
    shownChat.current = chat.id
    const go = () => box.scrollTo({ top: el ? el.offsetTop - 16 : box.scrollHeight, behavior: opening || noAnim() ? 'instant' : 'smooth' })
    const t = setTimeout(go, opening ? 120 : 60)
    return () => clearTimeout(t)
  }, [chat.id, lastMsg?.id, lastMsg?.role, busy])

  const update = useCallback((id: string, fn: (c: Chat) => Chat) =>
    setChats(cs => cs.map(c => (c.id === id ? { ...fn(c), updated: Date.now() } : c)).sort((a, b) => b.updated - a.updated)), [])

  /** Adds an assistant message and points the results area at it. */
  const append = useCallback((id: string, m: Omit<Message, 'id'>, f?: Filters) => {
    const mid = uid()
    update(id, c => ({ ...c, messages: [...c.messages, { ...m, id: mid }], filters: f ?? c.filters }))
    const bl = m.blocks ?? []
    if (bl.some(b => b.type === 'jobs' && b.total > 0)) { setShownMsg(mid); setTab('jobs') }
    else if (bl.some(b => b.type === 'places')) setTab('map')
    else if (bl.some(b => b.type === 'tracker')) setTab('apps')
    if (bl.some(b => b.type === 'profile')) setProfileOpen(true)
  }, [update])

  const send = async (text: string) => {
    text = text.trim()
    if (!text || busy) return
    setMenu('')
    const id = chat.id
    const history = [...chat.messages, { id: uid(), role: 'user' as const, text }]
    update(id, c => ({ ...c, title: c.messages.length ? c.title : text.slice(0, 48), messages: history }))
    setBusy(true)
    try {
      const r = await api.chat(history.map(m => ({ role: m.role, text: m.text || textOf(m.blocks) })), filters)
      append(id, { role: 'assistant', text: textOf(r.blocks), blocks: r.blocks }, { ...EMPTY_FILTERS, ...r.filters })
      if (r.engine && overview && r.engine !== overview.engine) setOverview({ ...overview, engine: r.engine as Overview['engine'] })
      if (/notify|alert|keep an eye|remind/i.test(text)) { askBrowserPermission(); refreshAlerts() }
    } catch (e) {
      append(id, { role: 'assistant', text: `Sorry, something went wrong on my side: ${(e as Error).message}`, error: true })
    } finally { setBusy(false) }
  }

  useEffect(() => {
    const q = firstQuery.current
    if (!q) return
    firstQuery.current = null
    navigate('/app', true)
    send(q)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const removeFilter = async (key: keyof Filters, value?: string) => {
    const f: Filters = key === 'hide_no_sponsorship' ? { ...filters, hide_no_sponsorship: false }
      : key === 'near_km' ? { ...filters, near_km: 0 }
      : { ...filters, [key]: (filters[key] as string[]).filter(v => v !== value) }
    if (key === 'locations' && !f.locations.length) f.near_km = 0
    const jb = await api.jobs(f, 60)
    const label = key === 'hide_no_sponsorship' ? 'the “hide no sponsorship” filter' : key === 'near_km' ? 'the distance limit' : `“${value}”`
    append(chat.id, { role: 'assistant', text: '', blocks: [
      { type: 'text', text: jb.total ? `Removed ${label}. **${jb.total.toLocaleString('en-GB')} ${describe(f)}** match now.` : `Removed ${label}. Still nothing for ${describe(f)}, I’m afraid.` }, jb,
    ] }, f)
  }

  const watch = async () => {
    const label = describe(filters)
    const r = await api.addAlert(filters, label)
    askBrowserPermission(); refreshAlerts()
    setToast(r.created ? `Watching for ${label}` : `Already watching for ${label}`)
  }

  const setStage = async (job: { id: string; title: string; company: string; url: string; place?: string | null; location?: string }, s: Stage | '') => {
    await api.track(job, s)
    const r = await api.tracker(); setTracker(r.items); setHomeKey(k => k + 1)
    if (s === 'applied') setToast('Applied! 🎉 Nice work. I’ll nudge you to follow up in two weeks.')
    else if (s === 'interview') setToast('An interview! 💪 That’s real progress.')
    else if (s === 'offer') setToast('An offer! 🎉 Check the sponsorship details in writing before you accept.')
    else if (s === 'saved') setToast('Saved to My applications')
  }
  const toggleSave = (j: Job) => setStage(j, stages[j.id] ? '' : 'saved')

  const openAlert = async (a: Alert) => {
    const f = { ...EMPTY_FILTERS, ...a.filters } as Filters
    const jb = await api.jobs(f, 60)
    append(chat.id, { role: 'assistant', text: '', blocks: [
      { type: 'text', text: jb.total ? `Here are the **${jb.total.toLocaleString('en-GB')} ${a.label}** open right now.` : `No ${a.label} open right now. I’ll tell you when one appears.` }, jb,
    ] }, f)
  }

  const openNote = async (n: Note) => {
    setMenu('')
    const f = { ...EMPTY_FILTERS, ...n.filters } as Filters
    const jb = await api.jobs(f, 100)
    const ids = new Set(n.job_ids)
    const fresh = jb.jobs.filter(j => ids.has(j.id))
    append(chat.id, { role: 'assistant', text: '', blocks: [
      { type: 'text', text: `Here’s what came in: **${n.title}**.${fresh.length < n.count ? ' Some have already closed.' : ''}` },
      { ...jb, kind: 'new', jobs: fresh, total: fresh.length },
    ] }, f)
  }

  const chatsRef = useRef(chats)
  chatsRef.current = chats
  const onRefreshDone = useCallback((s: RunStatus) => {
    const id = activeId
    const f = { ...EMPTY_FILTERS, ...(chatsRef.current.find(x => x.id === id)?.filters ?? {}) }
    api.jobs(f, 60).then(jb => {
      const r = s.result
      let t = s.error ? `The search stopped: ${s.error}` : `All done! I checked ${r?.fetched.toLocaleString('en-GB') ?? 0} listings`
      if (!s.error) t += r?.new ? ` and found **${r.new} new** ${r.new === 1 ? 'job' : 'jobs'} at licensed sponsors. 🎉` : '. Nothing new since the last search, but I’ll keep checking.'
      if (!s.error && !jb.total) t += ' Nothing matches your current filters yet.'
      append(id, { role: 'assistant', text: t, blocks: [{ type: 'text', text: t }, ...(jb.total ? [jb] : [])] })
      api.overview().then(setOverview).catch(() => {})
      api.places(f).then(setPlaces).catch(() => {})
      refreshAlerts()
    })
  }, [activeId, append, refreshAlerts])

  const startNew = () => {
    setMenu(''); setJobId(null); setShownMsg(null); setTab('jobs')
    const empty = chats.find(c => !c.messages.length)
    if (empty) { setActiveId(empty.id); return }
    const c = newChat(); setChats(cs => [c, ...cs]); setActiveId(c.id)
  }
  const removeChat = (id: string) => {
    api.deleteChat(id).catch(() => {})
    delete savedAt.current[id]
    setChats(cs => { const rest = cs.filter(c => c.id !== id); return rest.length ? rest : [newChat()] })
    if (id === activeId) setActiveId(chats.find(c => c.id !== id)?.id ?? '')
  }

  const empty = chat.messages.length === 0
  const lastAssistant = [...chat.messages].reverse().find(m => m.role === 'assistant')
  const watching = alerts.some(a => JSON.stringify(normal({ ...EMPTY_FILTERS, ...a.filters } as Filters)) === JSON.stringify(normal(filters)))
  const resultsCount = canvasBlocks.reduce((n, b) => n + b.total, 0)

  return (
    <div className="flex h-dvh overflow-hidden">
      <InkFilter />

      {/* ---------------- rail ---------------- */}
      <nav className="relative z-40 flex w-[68px] shrink-0 flex-col items-center gap-1 bg-navy py-4 text-white/70" aria-label="Main">
        <Logo />
        <div className="mt-5 flex flex-col items-center gap-1">
          <RailButton label="Home" active={tab === 'home'} onClick={() => { setTab('home'); setJobId(null); setMobileResults(true); setMenu('') }}><House className="size-5" /></RailButton>
          <RailButton label="New chat" onClick={startNew}><MessageSquarePlus className="size-5" /></RailButton>
          <RailButton label="Your chats" active={menu === 'history'} onClick={() => setMenu(menu === 'history' ? '' : 'history')}><History className="size-5" /></RailButton>
          <RailButton label="My applications" active={tab === 'apps'} badge={tracker.filter(t => t.stage === 'saved').length || undefined}
            onClick={() => { setTab('apps'); setMobileResults(true); setJobId(null) }}><Briefcase className="size-5" /></RailButton>
          <RailButton label="Notifications" active={menu === 'bell'} badge={unread || undefined}
            onClick={() => { setMenu(menu === 'bell' ? '' : 'bell'); if (unread) api.readNotes().then(refreshAlerts) }}><Bell className="size-5" /></RailButton>
        </div>
        <span className="flex-1" />
        <RailButton label={overview?.engine === 'claude' ? 'Claude is answering' : 'Connect Claude'} active={menu === 'claude'} onClick={() => setMenu(menu === 'claude' ? '' : 'claude')}>
          <span className="relative"><Plug className="size-5" /><span className={`absolute -right-1 -top-1 size-2 rounded-full ring-2 ring-navy ${overview?.engine === 'claude' ? 'bg-emerald-400' : 'bg-white/40'}`} /></span>
        </RailButton>
        <button onClick={() => setMenu(menu === 'account' ? '' : 'account')} title="Your account" aria-label="Your account" aria-expanded={menu === 'account'}
          className={`mt-2 grid size-10 place-items-center rounded-full font-display text-[15px] font-bold transition ${hasProfile ? 'bg-accent text-white' : 'bg-navy-2 text-white/80 ring-1 ring-white/20 hover:ring-white/50'}`}>
          {(profile?.name || user.name) ? (profile?.name || user.name)[0].toUpperCase() : <UserRound className="size-5" />}
        </button>

        {menu === 'account' && (
          <Popover onClose={() => setMenu('')} title={profile?.name || user.name || 'Your account'} bottom>
            <AccountMenu user={user} hasProfile={hasProfile} onProfile={() => { setMenu(''); setProfileOpen(true) }} onSignedOut={onSignedOut} />
          </Popover>
        )}

        {menu === 'history' && (
          <Popover onClose={() => setMenu('')} title="Your chats">
            {chats.filter(c => c.messages.length).length === 0 && <p className="px-4 py-4 text-[13px] text-muted">No chats yet.</p>}
            {chats.filter(c => c.messages.length).map(c => (
              <div key={c.id} className={`group flex items-center ${c.id === activeId ? 'bg-accent-soft' : 'hover:bg-paper'}`}>
                <button onClick={() => { setActiveId(c.id); setJobId(null); setShownMsg(null); setMenu('') }} className="min-w-0 flex-1 truncate px-4 py-2.5 text-left text-[13.5px]">{c.title}</button>
                <button onClick={() => removeChat(c.id)} className="mr-2 hidden rounded p-1 text-muted hover:text-no group-hover:block" aria-label={`Delete chat ${c.title}`}><Trash2 className="size-3.5" /></button>
              </div>
            ))}
          </Popover>
        )}
        {menu === 'bell' && (
          <Popover onClose={() => setMenu('')} title="Notifications" footer={overview?.schedule?.every_hours
            ? `I check for new jobs every ${overview.schedule.every_hours} hours, even when this page is closed.` : 'Automatic checks are off.'}>
            {notes.length === 0 && <p className="px-4 py-4 text-[13px] leading-relaxed text-muted">Nothing yet. {alerts.length ? 'I’ll tell you here, and on your Mac, when new jobs match what you’re watching.' : 'Press “Notify me about new ones” above any results and I’ll tell you when more appear.'}</p>}
            {notes.map(n => (
              <button key={n.id} onClick={() => openNote(n)} className="flex w-full gap-3 border-b border-line px-4 py-3 text-left last:border-b-0 hover:bg-paper">
                <span className={`mt-1.5 size-2 shrink-0 rounded-full ${n.read ? 'bg-line' : 'bg-accent'}`} />
                <span className="min-w-0"><span className="block text-[13.5px] font-semibold leading-snug">{n.title}</span>
                  <span className="block truncate text-[12.5px] text-muted">{n.body.replace(/ Open http\S+/, '')}</span></span>
              </button>
            ))}
            {alerts.length > 0 && (
              <div className="border-t border-line bg-paper/60 px-4 py-3">
                <p className="text-[12px] font-semibold text-muted">Watching for</p>
                {alerts.map(a => (
                  <div key={a.id} className="group mt-1 flex items-center gap-2 text-[13px]">
                    <BellRing className="size-3.5 shrink-0 text-accent" /><span className="min-w-0 flex-1 truncate">{a.label}</span>
                    <button onClick={async () => { await api.removeAlert(a.id); refreshAlerts() }} className="rounded p-0.5 text-muted hover:text-no" aria-label={`Stop watching ${a.label}`}><X className="size-3.5" /></button>
                  </div>
                ))}
              </div>
            )}
          </Popover>
        )}
        {menu === 'claude' && (
          <Popover onClose={() => setMenu('')} title={overview?.engine === 'claude' ? 'Claude is connected' : 'Let Claude answer'} bottom>
            <div className="px-4 py-3 text-[13.5px] leading-relaxed">
              {overview?.engine === 'claude'
                ? <p className="text-muted">Claude reads your messages, searches jobs and descriptions, and replies. Built-in answers take over if it can’t be reached.</p>
                : <>
                    <p className="text-muted">Built-in answers are on. With Claude, I understand anything you write and remember the whole conversation.</p>
                    <ol className="mt-2 list-decimal space-y-1.5 pl-5">
                      <li>In a terminal run <code className="rounded bg-paper px-1">ant auth login</code> (a Claude Console account; usage is billed to it), or put <code className="rounded bg-paper px-1">ANTHROPIC_API_KEY=…</code> in <code className="rounded bg-paper px-1">.env</code>.</li>
                      <li>Run <code className="rounded bg-paper px-1">scripts/install_schedule.sh 6</code> to restart.</li>
                    </ol>
                  </>}
            </div>
          </Popover>
        )}
      </nav>

      {/* ---------------- chat ---------------- */}
      <section className={`${mobileResults ? 'hidden' : 'flex'} relative w-full min-w-0 flex-col border-r border-line bg-surface lg:flex lg:w-[440px] lg:shrink-0 xl:w-[480px]`} aria-label="Chat">
        <header className="flex items-center gap-2 border-b border-line px-5 py-3">
          <p className="min-w-0 flex-1 truncate font-display text-[15px] font-bold">{empty ? 'Job assistant' : chat.title}</p>
          <button onClick={() => send('Search again for new listings')} disabled={busy} title="Search career pages and job sites again"
            className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1.5 text-[13px] font-semibold text-muted hover:bg-paper hover:text-ink disabled:opacity-50">
            <RefreshCw className="size-3.5" />Refresh
          </button>
        </header>

        <div ref={scroller} className="scroll-thin relative flex-1 overflow-y-auto" onClick={() => menu && setMenu('')}>
          {empty ? (
            <div className="flex min-h-full flex-col justify-end px-5 pb-6 pt-10">
              <p className="text-[14px] font-semibold text-accent">{greeting()}{profile?.name ? `, ${profile.name}` : ''} 👋</p>
              <h1 className="mt-2 font-display text-[30px] font-extrabold leading-[1.08] tracking-[-0.03em]">
                Let’s find you a job that can sponsor your visa.
              </h1>
              <p className="mt-3 text-[15px] leading-relaxed text-muted">
                Tell me what you’re after, and a bit about yourself if you like. I’ll search every advert, read the descriptions and be honest about sponsorship.
              </p>
              <div className="mt-6 space-y-2">
                {STARTERS.map(s => (
                  <button key={s} onClick={() => send(s)}
                    className="flex w-full items-center justify-between gap-3 rounded-xl border border-line px-4 py-3 text-left text-[14px] transition hover:border-accent hover:bg-accent-soft/50">
                    {s}<ChevronRight className="size-4 shrink-0 text-muted" />
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <div className="px-5 pb-6 pt-5">
              {chat.messages.map(m => (
                <MessageView key={m.id} m={m} shownId={resultMsg?.id} tab={tab} lastId={lastMsg?.id}
                  onShow={(mid, t) => { setShownMsg(mid); setTab(t); setJobId(null); setMobileResults(true) }}
                  onProfile={() => setProfileOpen(true)} onRefreshDone={onRefreshDone}
                  onSuggest={m.id === lastAssistant?.id && !busy ? send : undefined} />
              ))}
              {busy && <Thinking />}
            </div>
          )}
        </div>

        {resultsCount > 0 && (
          <button onClick={() => { setMobileResults(true); setTab('jobs') }}
            className="mx-4 mb-2 flex items-center justify-center gap-2 rounded-xl bg-navy py-2.5 text-[14px] font-semibold text-white lg:hidden">
            <Briefcase className="size-4" />See {resultsCount} {resultsCount === 1 ? 'job' : 'jobs'}
          </button>
        )}
        <div className="px-4 pb-4">
          <Composer busy={busy} onSend={send} empty={empty} />
          <p className="mt-2 px-1 text-center text-[11.5px] leading-snug text-muted">Being on the register means an employer can sponsor, not that it will for every role.</p>
        </div>
      </section>

      {/* ---------------- results ---------------- */}
      <main className={`${mobileResults ? 'flex' : 'hidden'} relative min-w-0 flex-1 flex-col bg-paper lg:flex`}>
        <Canvas tab={tab} setTab={t => { setTab(t); setJobId(null) }} blocks={canvasBlocks} filters={filters} places={places} overview={overview}
          stages={stages} tracker={tracker} openId={jobId} hasProfile={hasProfile} watching={watching}
          onOpen={setJobId} onSave={toggleSave} onStage={(i, s) => setStage(i, s)} onRemoveFilter={removeFilter}
          onWatch={watch} onAsk={t => { setMobileResults(false); send(t) }} onProfile={() => setProfileOpen(true)}
          onClose={() => setMobileResults(false)} name={profile?.name || user.name} refreshKey={homeKey} onAlert={openAlert} />
        {jobId && (
          <div className="absolute inset-0 z-30 flex justify-end bg-navy/20" onClick={() => setJobId(null)}>
            <div className="h-full w-full max-w-[620px] shadow-[var(--shadow-pop)]" onClick={e => e.stopPropagation()}>
              <JobPanel id={jobId} stage={stages[jobId]} onStage={(j, s) => setStage(j, s)} onClose={() => setJobId(null)}
                onProfile={() => setProfileOpen(true)} hasProfile={hasProfile} />
            </div>
          </div>
        )}
      </main>

      {toast && (
        <div role="status" className="rise fixed bottom-6 left-1/2 z-50 flex -translate-x-1/2 items-center gap-2 rounded-full bg-navy px-5 py-2.5 text-[14px] font-semibold text-white shadow-[var(--shadow-pop)]">
          <BellRing className="size-4" />{toast}
        </div>
      )}
      {profileOpen && <ProfileModal onClose={() => setProfileOpen(false)} onSaved={p => {
        setProfile(p); setProfileOpen(false); setHomeKey(k => k + 1)
        setToast(p.skills.length ? `Got it: ${p.skills.length} skills from your CV. Match scores are on.` : 'Saved. Add your CV text to get match scores.')
        if (p.skills.length && canvasBlocks.length) send('Which of these fit my CV best?')
      }} />}
    </div>
  )
}

const normal = (f: Filters) => ({ ...f, near_km: 0, categories: [...f.categories].sort(), locations: [...f.locations].sort() })

function askBrowserPermission() {
  if ('Notification' in window && Notification.permission === 'default') Notification.requestPermission().catch(() => {})
}
function textOf(blocks?: Block[]) {
  return (blocks ?? []).filter(b => b.type === 'text').map(b => (b as { text: string }).text).join('\n')
}

function AccountMenu({ user, hasProfile, onProfile, onSignedOut }: { user: User; hasProfile: boolean; onProfile: () => void; onSignedOut: () => void }) {
  const [confirm, setConfirm] = useState(false)
  const [pw, setPw] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const signOut = async () => { await auth.logout().catch(() => {}); onSignedOut() }
  const del = async (e: React.FormEvent) => {
    e.preventDefault(); setBusy(true); setErr('')
    try { await auth.deleteAccount(pw); localStorage.removeItem(`sponsor-jobs-chats:${user.id}`); onSignedOut() }
    catch (x) { setErr((x as Error).message) } finally { setBusy(false) }
  }
  const item = 'flex w-full items-center gap-3 px-4 py-2.5 text-left text-[14px] hover:bg-paper'
  return (
    <div>
      <p className="truncate px-4 pt-3 text-[13px] text-muted">{user.email}</p>
      <div className="py-2">
        <button onClick={onProfile} className={item}><UserRound className="size-4 text-muted" aria-hidden />{hasProfile ? 'Your profile and CV' : 'Add your CV'}</button>
        <a {...linkProps('/')} className={item}><Home className="size-4 text-muted" aria-hidden />Home page</a>
        <button onClick={signOut} className={item}><LogOut className="size-4 text-muted" aria-hidden />Sign out</button>
      </div>
      <div className="border-t border-line px-4 py-3">
        {!confirm ? (
          <button onClick={() => setConfirm(true)} className="text-[13px] font-semibold text-no hover:underline">Delete account…</button>
        ) : (
          <form onSubmit={del}>
            <p className="text-[13px] leading-relaxed">This permanently deletes your account, CV, saved searches and applications. It can’t be undone.</p>
            <label htmlFor="del-pw" className="mt-2 block text-[12.5px] font-semibold">Enter your password to confirm</label>
            <input id="del-pw" type="password" autoComplete="current-password" value={pw} onChange={e => setPw(e.target.value)}
              aria-invalid={!!err || undefined} aria-describedby={err ? 'del-err' : undefined}
              className="mt-1 h-10 w-full rounded-lg border border-line-strong px-3 text-[14px] outline-none focus:border-no" />
            {err && <p id="del-err" role="alert" className="mt-1 text-[12.5px] text-no">{err}</p>}
            <div className="mt-2 flex justify-end gap-2">
              <button type="button" onClick={() => { setConfirm(false); setPw(''); setErr('') }} className="rounded-lg px-3 py-1.5 text-[13px] font-semibold text-muted hover:text-ink">Cancel</button>
              <button disabled={!pw || busy} className="rounded-lg bg-no px-3 py-1.5 text-[13px] font-semibold text-white disabled:opacity-50">Delete for ever</button>
            </div>
          </form>
        )}
      </div>
    </div>
  )
}

function Logo() {
  return (
    <a {...linkProps('/')} className="grid size-10 place-items-center rounded-xl border-2 border-dashed border-white/50 hover:border-white" title="Home page" aria-label="Sponsor Jobs home page">
      <span className="size-3 rounded-[3px] bg-white" />
    </a>
  )
}

function RailButton({ label, onClick, active, badge, children }: { label: string; onClick: () => void; active?: boolean; badge?: number; children: React.ReactNode }) {
  return (
    <button onClick={onClick} title={label} aria-label={badge ? `${label}, ${badge}` : label}
      className={`group relative grid size-11 place-items-center rounded-xl transition ${active ? 'bg-white/15 text-white' : 'hover:bg-white/10 hover:text-white'}`}>
      {children}
      {badge !== undefined && <span className="absolute right-1 top-1 grid min-w-4 place-items-center rounded-full bg-accent px-1 text-[10px] font-bold text-white">{badge}</span>}
      <span className="pointer-events-none absolute left-full ml-3 hidden whitespace-nowrap rounded-lg bg-ink px-2 py-1 text-[12px] font-semibold text-white group-hover:block">{label}</span>
    </button>
  )
}

function Popover({ title, children, onClose, footer, bottom }: { title: string; children: React.ReactNode; onClose: () => void; footer?: string; bottom?: boolean }) {
  return (
    <div className={`rise absolute left-full z-50 ml-2 w-[340px] overflow-hidden rounded-2xl border border-line bg-surface text-ink shadow-[var(--shadow-pop)] ${bottom ? 'bottom-4' : 'top-16'}`} role="dialog" aria-label={title}>
      <div className="flex items-center justify-between border-b border-line px-4 py-2.5">
        <p className="font-display text-[15px] font-bold">{title}</p>
        <button onClick={onClose} className="rounded p-1 hover:bg-paper" aria-label="Close"><X className="size-3.5" /></button>
      </div>
      <div className="scroll-thin max-h-[420px] overflow-y-auto">{children}</div>
      {footer && <p className="border-t border-line bg-paper px-4 py-2 text-[11.5px] text-muted">{footer}</p>}
    </div>
  )
}

function Thinking() {
  const [i, setI] = useState(0)
  useEffect(() => { const t = setInterval(() => setI(x => (x + 1) % THINKING.length), 1400); return () => clearInterval(t) }, [])
  return (
    <div className="mt-5 flex items-center gap-2.5" aria-live="polite">
      <span className="flex items-center gap-1 rounded-2xl bg-paper px-3 py-2.5">
        {[0, 1, 2].map(d => <span key={d} className="size-1.5 animate-bounce rounded-full bg-accent" style={{ animationDelay: `${d * 120}ms` }} />)}
      </span>
      <span className="text-[13px] text-muted">{THINKING[i]}</span>
    </div>
  )
}

function MessageView({ m, shownId, tab, onShow, onProfile, onRefreshDone, onSuggest, lastId }: {
  m: Message; shownId?: string; tab: Tab; lastId?: string; onShow: (mid: string, t: Tab) => void; onProfile: () => void
  onRefreshDone: (s: RunStatus) => void; onSuggest?: (t: string) => void
}) {
  if (m.role === 'user') {
    return (
      <div data-msg={m.id} className="mt-5 flex justify-end first:mt-0">
        <p className="max-w-[85%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-navy px-4 py-2.5 text-[14.5px] leading-relaxed text-white">{m.text}</p>
      </div>
    )
  }
  const blocks: Block[] = m.blocks ?? [{ type: 'text', text: m.text }]
  return (
    <div data-msg={m.id} className="mt-5 first:mt-0">
      {blocks.map((b, i) => {
        if (b.type === 'text') return <div key={i} className={`text-[15px] leading-relaxed ${m.error ? 'text-no' : ''} ${i ? 'mt-2.5' : ''}`}><RichText text={b.text} /></div>
        if (b.type === 'jobs') {
          if (!b.total) return null
          const on = shownId === m.id && tab === 'jobs'
          const top = b.jobs.slice(0, 3).map(j => j.company).filter((c, k, a) => a.indexOf(c) === k).join(', ')
          return (
            <button key={i} onClick={() => onShow(m.id, 'jobs')}
              className={`mt-3 flex w-full items-center gap-3 rounded-xl border px-3.5 py-2.5 text-left transition ${on ? 'border-accent bg-accent-soft' : 'border-line hover:border-accent'}`}>
              <span className="grid size-9 shrink-0 place-items-center rounded-lg bg-surface text-accent ring-1 ring-line"><Briefcase className="size-4" /></span>
              <span className="min-w-0 flex-1">
                <span className="block text-[14px] font-semibold">{b.kind === 'nearest' ? `${b.total} nearest alternatives` : b.kind === 'related' ? `${b.total} more found in descriptions` : b.kind === 'new' ? `${b.total} new jobs` : `${b.total.toLocaleString('en-GB')} ${b.total === 1 ? 'job' : 'jobs'}`}</span>
                <span className="block truncate text-[12.5px] text-muted">{top}</span>
              </span>
              <span className="text-[12.5px] font-semibold text-accent">{on ? 'Showing' : 'View'}</span>
            </button>
          )
        }
        if (b.type === 'places') return (
          <button key={i} onClick={() => onShow(m.id, 'map')} className="mt-3 flex w-full items-center gap-3 rounded-xl border border-line px-3.5 py-2.5 text-left transition hover:border-accent">
            <span className="grid size-9 place-items-center rounded-lg bg-surface text-accent ring-1 ring-line"><MapIcon className="size-4" /></span>
            <span className="flex-1"><span className="block text-[14px] font-semibold">Map of {b.total} jobs</span><span className="block truncate text-[12.5px] text-muted">{b.cities.slice(0, 4).map(c => c.name).join(', ')}</span></span>
            <span className="text-[12.5px] font-semibold text-accent">View</span>
          </button>
        )
        if (b.type === 'tracker') return (
          <button key={i} onClick={() => onShow(m.id, 'apps')} className="mt-3 inline-flex items-center gap-2 rounded-xl border border-line px-3.5 py-2 text-[13.5px] font-semibold hover:border-accent">
            <Briefcase className="size-4 text-accent" />Open My applications
          </button>
        )
        if (b.type === 'profile') return (
          <button key={i} onClick={onProfile} className="mt-3 inline-flex items-center gap-2 rounded-xl bg-accent px-3.5 py-2 text-[13.5px] font-semibold text-white hover:brightness-110">
            <UserRound className="size-4" />Add my CV
          </button>
        )
        if (b.type === 'refresh') return <RefreshBlock key={i} runId={b.run_id} onDone={onRefreshDone} live={!!onSuggest || m.id === lastId} />
        if (b.type === 'suggestions') return onSuggest && b.items.length ? <Suggestions key={i} items={b.items} onPick={onSuggest} /> : null
        return null
      })}
    </div>
  )
}

function Composer({ busy, onSend, empty }: { busy: boolean; onSend: (t: string) => void; empty: boolean }) {
  const [text, setText] = useState('')
  const ref = useRef<HTMLTextAreaElement>(null)
  useEffect(() => {
    const t = ref.current; if (!t) return
    t.style.height = 'auto'; t.style.height = Math.min(t.scrollHeight, 180) + 'px'
  }, [text])
  const submit = () => { if (text.trim() && !busy) { onSend(text); setText('') } }
  return (
    <form onSubmit={e => { e.preventDefault(); submit() }}
      className="flex items-end gap-2 rounded-2xl border border-line-strong bg-surface p-2 pl-4 transition focus-within:border-accent focus-within:shadow-[0_0_0_4px_var(--color-accent-soft)]">
      <label htmlFor="ask" className="sr-only">Message the job assistant</label>
      <textarea id="ask" ref={ref} rows={1} value={text} onChange={e => setText(e.target.value)} autoFocus
        onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); submit() } }}
        placeholder={empty ? 'What kind of job are you looking for?' : 'Reply, or ask something new…'}
        className="max-h-44 flex-1 resize-none bg-transparent py-2 text-[15px] outline-none placeholder:text-muted" />
      <button type="submit" disabled={busy || !text.trim()} aria-label="Send"
        className="grid size-9 place-items-center rounded-xl bg-accent text-white transition hover:brightness-110 disabled:bg-line disabled:text-muted">
        <ArrowUp className="size-4" />
      </button>
    </form>
  )
}
