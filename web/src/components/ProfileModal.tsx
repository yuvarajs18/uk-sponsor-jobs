import { FileUp, LoaderCircle, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api, type Profile } from '../api'

const VISAS = [
  { id: 'student', label: 'Student visa' }, { id: 'graduate', label: 'Graduate visa' },
  { id: 'skilled_worker', label: 'Skilled Worker visa' }, { id: 'other', label: 'Something else' },
]

/** Your CV and situation, so jobs can be ranked by how well they fit you. Stays on this computer. */
export function ProfileModal({ onClose, onSaved }: { onClose: () => void; onSaved: (p: Profile) => void }) {
  const [p, setP] = useState<Profile | null>(null)
  const [saving, setSaving] = useState(false)
  const [err, setErr] = useState('')
  const file = useRef<HTMLInputElement>(null)
  useEffect(() => { api.profile().then(x => setP({ ...({ name: '', cv: '', visa: '', goal: '', extra_skills: [], skills: [] } as Profile), ...x })) }, [])
  useEffect(() => {
    const k = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k)
  }, [onClose])

  const readFile = async (f: File) => {
    setErr('')
    if (!/\.(txt|md|text)$/i.test(f.name)) { setErr('Upload a .txt file, or open your CV, select all, and paste it below.'); return }
    const t = await f.text()
    setP(x => x && { ...x, cv: t })
  }
  const save = async () => {
    if (!p) return
    setSaving(true)
    try { const saved = await api.saveProfile(p); onSaved(saved) } catch (e) { setErr((e as Error).message) } finally { setSaving(false) }
  }

  return (
    <div className="fixed inset-0 z-50 grid place-items-center bg-navy/40 p-4 backdrop-blur-sm" onClick={onClose}>
      <div role="dialog" aria-modal="true" aria-labelledby="profile-title" onClick={e => e.stopPropagation()}
        className="rise flex max-h-[92dvh] w-full max-w-2xl flex-col overflow-hidden rounded-3xl bg-surface shadow-[var(--shadow-pop)]">
        <div className="flex items-start justify-between gap-4 px-7 pb-2 pt-6">
          <div>
            <h2 id="profile-title" className="font-display text-[24px] font-bold tracking-[-0.02em]">Your profile</h2>
            <p className="mt-1 text-[14px] text-muted">I use it to rank jobs by how well they fit you and to point out skills worth mentioning. It stays on this computer.</p>
          </div>
          <button onClick={onClose} className="rounded-lg p-1.5 hover:bg-paper" aria-label="Close"><X className="size-5" /></button>
        </div>
        {!p ? <div className="grid h-60 place-items-center"><LoaderCircle className="size-5 animate-spin text-muted" /></div> : (
          <div className="scroll-thin overflow-y-auto px-7 pb-6 pt-3">
            <div className="grid gap-4 sm:grid-cols-2">
              <label className="block text-[13px] font-semibold">First name <span className="font-normal text-muted">(optional)</span>
                <input value={p.name} onChange={e => setP({ ...p, name: e.target.value })}
                  className="mt-1.5 w-full rounded-xl border border-line-strong px-3 py-2 text-[14.5px] font-normal outline-none focus:border-accent" />
              </label>
              <label className="block text-[13px] font-semibold">Your visa now
                <select value={p.visa} onChange={e => setP({ ...p, visa: e.target.value })}
                  className="mt-1.5 w-full rounded-xl border border-line-strong bg-surface px-3 py-2 text-[14.5px] font-normal outline-none focus:border-accent">
                  <option value="">Choose…</option>
                  {VISAS.map(v => <option key={v.id} value={v.id}>{v.label}</option>)}
                </select>
              </label>
            </div>
            <label className="mt-4 block text-[13px] font-semibold">What you’re looking for <span className="font-normal text-muted">(optional)</span>
              <input value={p.goal} onChange={e => setP({ ...p, goal: e.target.value })} placeholder="e.g. a summer ML internship near Sheffield or Manchester"
                className="mt-1.5 w-full rounded-xl border border-line-strong px-3 py-2 text-[14.5px] font-normal outline-none focus:border-accent" />
            </label>
            <div className="mt-4">
              <div className="flex items-end justify-between">
                <label htmlFor="cv" className="text-[13px] font-semibold">Your CV</label>
                <button onClick={() => file.current?.click()} className="inline-flex items-center gap-1 text-[13px] font-semibold text-accent hover:underline"><FileUp className="size-3.5" />Upload a .txt</button>
                <input ref={file} type="file" accept=".txt,.md,text/plain" className="hidden" onChange={e => e.target.files?.[0] && readFile(e.target.files[0])} />
              </div>
              <textarea id="cv" value={p.cv} onChange={e => setP({ ...p, cv: e.target.value })} rows={10}
                placeholder="Open your CV, select all (⌘A), copy and paste it here."
                className="scroll-thin mt-1.5 w-full resize-y rounded-xl border border-line-strong px-3 py-2.5 text-[13.5px] leading-relaxed outline-none focus:border-accent" />
            </div>
            <label className="mt-3 block text-[13px] font-semibold">Other skills <span className="font-normal text-muted">(comma-separated, for anything your CV leaves out)</span>
              <input value={p.extra_skills.join(', ')} onChange={e => setP({ ...p, extra_skills: e.target.value.split(',').map(s => s.trimStart()) })}
                className="mt-1.5 w-full rounded-xl border border-line-strong px-3 py-2 text-[14.5px] font-normal outline-none focus:border-accent" />
            </label>
            {p.skills.length > 0 && (
              <div className="mt-4">
                <p className="text-[13px] font-semibold">Skills I found <span className="font-normal text-muted">({p.skills.length})</span></p>
                <div className="mt-1.5 flex flex-wrap gap-1.5">{p.skills.map(s => <span key={s} className="rounded-md bg-accent-soft px-2 py-0.5 text-[12.5px] font-semibold text-accent">{s}</span>)}</div>
              </div>
            )}
            {err && <p className="mt-3 text-[13px] text-no">{err}</p>}
          </div>
        )}
        <div className="flex items-center justify-end gap-2 border-t border-line bg-paper px-7 py-4">
          <button onClick={onClose} className="rounded-xl px-4 py-2 text-[14px] font-semibold text-muted hover:text-ink">Cancel</button>
          <button onClick={save} disabled={saving || !p}
            className="inline-flex items-center gap-2 rounded-xl bg-accent px-5 py-2 text-[14px] font-semibold text-white hover:brightness-110 disabled:opacity-50">
            {saving && <LoaderCircle className="size-4 animate-spin" />}Save and match jobs
          </button>
        </div>
      </div>
    </div>
  )
}
