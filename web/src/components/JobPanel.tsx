import { ArrowUpRight, Check, Lightbulb, LoaderCircle, Mail, UserRound, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { api, host, placeOf, type JobDetail, type Stage } from '../api'
import { FitMeter, Monogram, SponsorPill } from './JobCard'
import { Stamp } from './Stamp'

const STAGES: { id: Stage; label: string }[] = [
  { id: 'saved', label: 'Saved' }, { id: 'applied', label: 'Applied' }, { id: 'interview', label: 'Interview' },
  { id: 'offer', label: 'Offer' }, { id: 'rejected', label: 'Closed' },
]

/** Everything about one job, plus where you are with it. */
export function JobPanel({ id, stage, onStage, onClose, onProfile, hasProfile }: {
  id: string; stage?: Stage; onStage: (job: JobDetail, s: Stage | '') => void; onClose: () => void
  onProfile: () => void; hasProfile: boolean
}) {
  const [job, setJob] = useState<JobDetail | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    setJob(null); setError('')
    api.job(id).then(setJob).catch(e => setError(e.message))
  }, [id, hasProfile])

  return (
    <div className="slide-in flex h-full flex-col bg-surface">
      <div className="flex items-center justify-between border-b border-line px-6 py-3">
        <p className="text-[13px] font-semibold text-muted">Job details</p>
        <button onClick={onClose} className="rounded-lg p-1.5 hover:bg-paper" aria-label="Close job details"><X className="size-4" /></button>
      </div>
      {!job && !error && <div className="grid flex-1 place-items-center"><LoaderCircle className="size-5 animate-spin text-muted" /></div>}
      {error && <p className="p-6 text-[14px] text-no">{error}</p>}
      {job && (
        <div className="scroll-thin flex-1 overflow-y-auto px-6 pb-10 pt-6">
          <div className="flex items-start gap-4">
            <Monogram name={job.company} size={52} />
            <div className="min-w-0 flex-1">
              <p className="text-[14px] text-muted"><span className="font-semibold text-ink">{job.company}</span> · {placeOf(job)}</p>
              <h2 className="mt-1 font-display text-[24px] font-bold leading-[1.15] tracking-[-0.02em]">{job.title}</h2>
            </div>
            <div className="hidden shrink-0 pr-2 pt-1 sm:block"><span className="stamp-land inline-block"><Stamp signal={job.sponsorship_signal} /></span></div>
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-2 text-[13px] text-muted">
            <SponsorPill signal={job.sponsorship_signal} long />
            <span>{job.job_type}</span><span>· {job.category}</span>{job.salary && <span>· {job.salary}</span>}
          </div>

          <div className="mt-5 flex flex-wrap gap-2">
            <a href={job.url} target="_blank" rel="noopener noreferrer" onClick={() => !stage && onStage(job, 'saved')}
              className="inline-flex items-center gap-1.5 rounded-xl bg-accent px-4 py-2.5 text-[14px] font-semibold text-white shadow-sm transition hover:brightness-110">
              Apply on {host(job.url)}<ArrowUpRight className="size-4" />
            </a>
            {job.emails.map(e => (
              <a key={e} href={`mailto:${e}?subject=${encodeURIComponent('Application: ' + job.title)}`}
                className="inline-flex items-center gap-1.5 rounded-xl border border-line-strong px-4 py-2.5 text-[14px] font-semibold hover:bg-paper">
                <Mail className="size-4" />Email {e}
              </a>
            ))}
          </div>

          <section className="mt-6">
            <h3 className="text-[13px] font-semibold text-muted">Your progress</h3>
            <div className="mt-2 grid grid-cols-5 gap-1 rounded-xl bg-paper p-1" role="radiogroup" aria-label="Application stage">
              {STAGES.map(s => (
                <button key={s.id} role="radio" aria-checked={stage === s.id} onClick={() => onStage(job, stage === s.id ? '' : s.id)}
                  className={`rounded-lg px-1 py-2 text-[12.5px] font-semibold transition ${stage === s.id ? 'bg-surface text-accent shadow-sm' : 'text-muted hover:text-ink'}`}>
                  {stage === s.id && <Check className="-mt-0.5 mr-0.5 inline size-3.5" />}{s.label}
                </button>
              ))}
            </div>
          </section>

          <section className="mt-6 rounded-2xl border border-line p-4">
            {job.fit ? (
              <>
                <div className="flex items-center gap-3">
                  <FitMeter fit={job.fit} />
                  <p className="text-[14px] leading-snug">Your CV covers <strong>{job.fit.score}%</strong> of the skills this advert mentions.</p>
                </div>
                {job.fit.have.length > 0 && (
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {job.fit.have.map(s => <span key={s} className="rounded-md bg-yes-soft px-2 py-0.5 text-[12.5px] font-semibold text-yes">✓ {s}</span>)}
                  </div>
                )}
                {job.fit.missing.length > 0 && (
                  <>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {job.fit.missing.map(s => <span key={s} className="rounded-md bg-warn-soft px-2 py-0.5 text-[12.5px] font-semibold text-warn">{s}</span>)}
                    </div>
                    <p className="mt-3 flex gap-2 text-[13px] leading-relaxed text-muted">
                      <Lightbulb className="mt-0.5 size-4 shrink-0 text-warn" />
                      If you’ve used any of the ones in amber, even in a course project, say so in your CV and cover letter using the advert’s own words. Screening tools look for them.
                    </p>
                  </>
                )}
              </>
            ) : hasProfile ? (
              <p className="text-[13.5px] text-muted">This advert doesn’t list enough recognisable skills to compare with your CV.</p>
            ) : (
              <button onClick={onProfile} className="flex w-full items-center gap-3 text-left">
                <span className="grid size-10 place-items-center rounded-xl bg-accent-soft text-accent"><UserRound className="size-5" /></span>
                <span className="text-[14px] leading-snug"><strong>See how well you match.</strong><br /><span className="text-muted">Add your CV and I’ll show which skills you have and which this role wants.</span></span>
              </button>
            )}
          </section>

          <dl className="mt-4 grid grid-cols-[max-content_1fr] gap-x-4 gap-y-1.5 rounded-2xl bg-paper p-4 text-[13.5px]">
            <dt className="text-muted">Registered sponsor</dt><dd>{job.sponsor_name}{job.sponsor_town ? `, ${job.sponsor_town}` : ''}</dd>
            <dt className="text-muted">Visa routes</dt><dd>{job.sponsor_routes}</dd>
            <dt className="text-muted">Licence</dt><dd>{job.sponsor_rating}</dd>
          </dl>
          {job.sponsorship_signal === 'Not mentioned' && (
            <p className="mt-3 text-[13px] text-muted">The advert doesn’t say whether this role is sponsored. It’s fine to ask the recruiter before you apply.</p>
          )}

          {job.ai_summary && <p className="mt-6 text-[15px] leading-relaxed">{job.ai_summary}</p>}
          <h3 className="mt-7 font-display text-[17px] font-bold">About the role</h3>
          <div className="mt-2 max-w-[68ch] whitespace-pre-wrap text-[14.5px] leading-[1.7] text-ink/90">{job.description || 'The advert has no description.'}</div>
        </div>
      )}
    </div>
  )
}
