import { accessToken, supabase } from './supa'
export type Filters = {
  categories: string[]
  job_types: string[]
  locations: string[]
  keywords: string[]
  exclude: string[]
  hide_no_sponsorship: boolean
  near_km?: number
}
export const EMPTY_FILTERS: Filters = {
  categories: [], job_types: [], locations: [], keywords: [], exclude: [], hide_no_sponsorship: false, near_km: 0,
}

export type Job = {
  id: string; title: string; company: string; location: string; place: string | null; region: string | null
  salary: string; url: string; category: string; job_type: string; sponsorship_signal: string
  sponsor_name: string; source: string; first_seen: string; lat: number | null; lon: number | null
  remote: number; emails: string[]; snippet: string
  matched?: string[]; distance_km?: number | null; is_new?: boolean; fit?: Fit | null; posted_at?: string | null
}
export type Fit = { score: number; have: string[]; missing: string[] }
export type Stage = 'saved' | 'applied' | 'interview' | 'offer' | 'rejected'
export type TrackItem = {
  id: string; title: string; company: string; url: string; place: string; stage: Stage; note?: string
  history: { stage: Stage; at: string }[]; updated: string
}
export type Profile = { name: string; cv: string; visa: string; goal: string; extra_skills: string[]; skills: string[]; cv_chars?: number }
export type JobDetail = Job & {
  description: string; sponsor_town: string; sponsor_routes: string; sponsor_rating: string
  ai_skills: string[]; ai_summary: string | null; skills_wanted: string[]; tracker: TrackItem | null
}

export type TextBlock = { type: 'text'; text: string }
export type JobsBlock = {
  type: 'jobs'; kind?: '' | 'nearest' | 'related' | 'new'; sort?: string; title?: string; filters: Filters; text?: string; total: number
  counts: { sponsor_yes: number; sponsor_no: number; companies: number; with_email: number }
  jobs: Job[]
}
export type Point = { lat: number; lon: number; place: string; count: number; top: string[] }
export type PlacesBlock = {
  type: 'places'; filters: Filters; total: number; remote: number
  regions: { name: string; count: number }[]; cities: { name: string; count: number }[]; points: Point[]
}
export type RefreshBlock = { type: 'refresh'; run_id: number; done?: boolean }
export type SuggestionsBlock = { type: 'suggestions'; items: string[] }
export type Block = TextBlock | JobsBlock | PlacesBlock | RefreshBlock | SuggestionsBlock | { type: 'tracker' } | { type: 'profile' }

export type Alert = { id: string; label: string; filters: Partial<Filters>; created: string }
export type Note = {
  id: string; at: string; alert_id: string; title: string; body: string; filters: Partial<Filters>
  count: number; job_ids: string[]; read: boolean
}
export type Schedule = { every_hours: number; next: string | null }

export type Message = { id: string; role: 'user' | 'assistant'; text: string; blocks?: Block[]; error?: boolean }
export type Overview = {
  open_jobs: number; employers: number; last_run: string | null
  categories: { name: string; count: number }[]; job_types: { name: string; count: number }[]
  register_release: string | null; sources: { adzuna: boolean; reed: boolean; boards: number }; engine: 'claude' | 'rules'
  claude_ready?: boolean; schedule?: Schedule; register_sponsors?: number
}
export type RunStatus = {
  running: boolean; run_id: number; log: string[]; error: string | null
  result: null | { fetched: number; at_sponsors: number; new: number; closed: number; errors: number }
}

export type SavedChat = { id: string; title: string; messages: Message[]; filters: Filters; updated: number }
export type User = { id: string; email: string; name: string; created: string }

/** An error from the server, with the form field it's about (for sign-in forms). */
export class ApiError extends Error {
  status: number
  field: string
  constructor(message: string, status: number, field = '') { super(message); this.status = status; this.field = field }
}

async function call<T>(path: string, body?: unknown): Promise<T> {
  let r: Response
  try {
    const token = await accessToken()
    const headers: Record<string, string> = token ? { Authorization: `Bearer ${token}` } : {}
    r = await fetch(path, body === undefined ? { credentials: 'same-origin', headers } : {
      method: 'POST', credentials: 'same-origin', headers: { ...headers, 'Content-Type': 'application/json' }, body: JSON.stringify(body),
    })
  } catch {
    throw new ApiError('Can’t reach the server. Check it’s running, then try again.', 0)
  }
  const data = await r.json().catch(() => ({ error: `The server replied with ${r.status}.` }))
  if (r.status === 401 && !path.startsWith('/api/auth/') && !path.startsWith('/api/account/')) {
    // Session ended: go to sign in, then come back here.
    window.dispatchEvent(new CustomEvent('signedout'))
  }
  if (!r.ok) throw new ApiError(data.error || `The server replied with ${r.status}.`, r.status, data.field || '')
  return data as T
}

/** Supabase's messages, in this app's words, with the form field they're about. */
function authError(e: { message?: string; status?: number; code?: string }): ApiError {
  const m = /[a-z]{3}/i.test(e.message || '') ? e.message! : ''  // network failures arrive as "{}"
  if (!m) return new ApiError('Couldn’t reach the sign-in service. Check your connection and try again in a moment.', e.status || 0, 'form')
  if (/invalid login credentials/i.test(m)) return new ApiError('That email and password don’t match. Check them, or reset your password.', 401, 'password')
  if (/email not confirmed/i.test(m)) return new ApiError('Confirm your email first: open the link we sent you, then sign in.', 401, 'form')
  if (/already registered|already exists/i.test(m)) return new ApiError('There’s already an account with this email. Sign in instead.', 409, 'email')
  if (/password/i.test(m)) return new ApiError(m.endsWith('.') ? m : `${m}.`, 400, 'password')
  if (/email/i.test(m)) return new ApiError('Enter an email address like name@example.com.', 400, 'email')
  if (e.status === 429 || /rate limit|too many/i.test(m)) return new ApiError('Too many tries. Wait a few minutes, then try again.', 429, 'form')
  return new ApiError(m || 'Couldn’t reach the sign-in service. Try again in a moment.', e.status || 0, 'form')
}

export type AuthResult = { user: User | null; confirmEmail?: boolean }

export const auth = {
  /** 'supabase' adds email confirmation and password-reset emails. */
  mode: async () => ((await supabase()) ? 'supabase' : 'local') as 'supabase' | 'local',
  me: () => call<{ user: User | null }>('/api/auth/me'),
  signup: async (name: string, email: string, password: string): Promise<AuthResult> => {
    const sb = await supabase()
    if (!sb) return call<{ user: User }>('/api/auth/signup', { name, email, password })
    const { data, error } = await sb.auth.signUp({
      email: email.trim(), password, options: { data: { name: name.trim().slice(0, 80) }, emailRedirectTo: `${location.origin}/app` },
    })
    if (error) throw authError(error)
    if (!data.session) return { user: null, confirmEmail: true }
    return call<{ user: User }>('/api/auth/me')
  },
  login: async (email: string, password: string): Promise<AuthResult> => {
    const sb = await supabase()
    if (!sb) return call<{ user: User }>('/api/auth/login', { email, password })
    const { error } = await sb.auth.signInWithPassword({ email: email.trim(), password })
    if (error) throw authError(error)
    return call<{ user: User }>('/api/auth/me')
  },
  logout: async () => {
    const sb = await supabase()
    if (sb) { await sb.auth.signOut(); return { ok: true } }
    return call<{ ok: boolean }>('/api/auth/logout', {})
  },
  /** Supabase only: email a link that opens /reset. */
  sendReset: async (email: string) => {
    const sb = await supabase()
    if (!sb) throw new ApiError('Password reset emails aren’t available on this server.', 400, 'form')
    const { error } = await sb.auth.resetPasswordForEmail(email.trim(), { redirectTo: `${location.origin}/reset` })
    if (error) throw authError(error)
  },
  /** Supabase only: set a new password while signed in through a reset link. */
  setPassword: async (password: string) => {
    const sb = await supabase()
    if (!sb) throw new ApiError('Not available on this server.', 400, 'form')
    const { error } = await sb.auth.updateUser({ password })
    if (error) throw authError(error)
  },
  deleteAccount: async (password: string) => {
    const r = await call<{ ok: boolean }>('/api/account/delete', { password })
    const sb = await supabase()
    if (sb) await sb.auth.signOut({ scope: 'local' })
    return r
  },
  preview: () => call<{ total: number; jobs: Pick<Job, 'id' | 'title' | 'company' | 'place' | 'job_type' | 'category' | 'sponsorship_signal'>[] }>('/api/preview'),
}

export const api = {
  overview: () => call<Overview>('/api/overview'),
  chat: (history: { role: string; text: string }[], filters: Filters) =>
    call<{ blocks: Block[]; filters: Filters; engine: string }>('/api/chat', { history, filters }),
  jobs: (filters: Filters, limit = 60, text = '', sort = '') => call<JobsBlock>('/api/jobs', { filters, limit, text, sort }),
  profile: () => call<Profile>('/api/profile'),
  saveProfile: (p: Partial<Profile>) => call<Profile>('/api/profile', p),
  tracker: () => call<{ items: TrackItem[]; stages: Stage[] }>('/api/tracker'),
  track: (job: { id: string; title: string; company: string; url: string; place?: string | null; location?: string }, stage: Stage | '', note?: string) =>
    call<{ item: TrackItem | Record<string, never> }>('/api/tracker', { job, stage, note }),
  places: (filters: Filters) => call<PlacesBlock>('/api/places', { filters }),
  job: (id: string) => call<JobDetail>('/api/job?id=' + encodeURIComponent(id)),
  status: () => call<RunStatus>('/api/status'),
  refresh: (filters: Filters) => call<RunStatus & { started: boolean }>('/api/update', { filters }),
  alerts: () => call<{ alerts: Alert[]; notifications: Note[]; unread: number; schedule: Schedule }>('/api/alerts'),
  addAlert: (filters: Filters, label: string) => call<{ alert: Alert; created: boolean }>('/api/alerts', { filters, label }),
  removeAlert: (id: string) => call<{ removed: boolean }>('/api/alerts/delete', { id }),
  readNotes: () => call<{ ok: boolean }>('/api/notifications/read', {}),
  chats: () => call<{ chats: SavedChat[] }>('/api/chats'),
  saveChat: (chat: SavedChat) => call<{ id: string; saved: boolean }>('/api/chats/save', { chat }),
  deleteChat: (id: string) => call<{ removed: boolean }>('/api/chats/delete', { id }),
  home: () => call<import('./components/Home').HomeData>('/api/home'),
}

export const isFiltered = (f: Filters) =>
  Object.entries(f).some(([k, v]) => k !== 'near_km' && (Array.isArray(v) ? v.length > 0 : v))

export function describe(f: Filters): string {
  const plural: Record<string, string> = {
    Internship: 'internships', Graduate: 'graduate roles', Apprenticeship: 'apprenticeships',
    Contract: 'contract roles', 'Part-time': 'part-time roles', 'Full-time': 'full-time roles',
  }
  const what = f.categories.map(c => c.split(' / ')[0]).join(' or ')
  const kinds = f.job_types.map(t => plural[t] ?? t).join(' and ') || 'jobs'
  let s = what ? `${what} ${kinds}` : kinds
  if (f.locations.length) s += (f.near_km ? ' near ' : ' in ') + f.locations.map(l => l[0].toUpperCase() + l.slice(1)).join(' or ')
  return s
}

export const host = (u: string) => {
  try { return new URL(u).hostname.replace(/^(www|jobs|job-boards|apply)\./, '') } catch { return 'the employer’s site' }
}

/** A stable colour for a company's initial. */
export function hue(name: string) {
  let h = 0
  for (const c of name) h = (h * 31 + c.charCodeAt(0)) % 360
  return h
}
export const placeOf = (j: { place?: string | null; location?: string }) =>
  (j.place || j.location || '').replace(" (employer's office)", '')
