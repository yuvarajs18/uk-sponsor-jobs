import { ArrowRight } from 'lucide-react'
import type { ReactNode } from 'react'
import { linkProps } from '../router'
import { EMAIL, GUIDES, type Guide } from '../site'
import { Frame } from './Frame'

const Out = ({ to, children }: { to: string; children: ReactNode }) => <a href={`https://www.gov.uk/${to}`}>{children}</a>

function Hero({ title, text, children }: { title: string; text: string; children?: ReactNode }) {
  return (
    <section className="passport-cover text-white">
      <div className="mx-auto max-w-6xl px-5 pb-16 pt-14 sm:pb-20 sm:pt-20">
        {children}
        <h1 className="line-in max-w-[20ch] font-display text-[38px] font-extrabold leading-[1.05] tracking-[-0.035em] text-balance sm:text-[56px]">{title}</h1>
        <p className="rise mt-6 max-w-[56ch] text-[18px] leading-relaxed text-white/75" style={{ animationDelay: '200ms' }}>{text}</p>
      </div>
    </section>
  )
}

function Closing() {
  return (
    <section className="bg-paper">
      <div className="mx-auto flex max-w-6xl flex-col items-start gap-6 px-5 py-16 md:flex-row md:items-center md:justify-between">
        <h2 className="max-w-[24ch] font-display text-[30px] font-bold leading-[1.1] tracking-[-0.03em] text-balance sm:text-[36px]">See open jobs at licensed sponsors.</h2>
        <a {...linkProps('/signup')} className="group inline-flex h-13 shrink-0 items-center gap-2 rounded-xl bg-accent px-6 text-[16px] font-semibold text-white hover:brightness-110">Create free account<ArrowRight className="size-5 transition group-hover:translate-x-1" aria-hidden /></a>
      </div>
    </section>
  )
}

export function GuideList({ guides = GUIDES }: { guides?: Guide[] }) {
  return (
    <ul>
      {guides.map(g => (
        <li key={g.slug} className="border-b border-line-strong">
          <a href={`/guides/${g.slug}`} className="group grid gap-x-12 gap-y-2 py-7 md:grid-cols-[1fr_1.3fr_auto] md:items-center">
            <span className="font-display text-[23px] font-bold leading-tight tracking-[-0.02em] text-balance group-hover:text-accent">{g.short}</span>
            <span className="leading-relaxed text-muted">{g.description}</span>
            <ArrowRight className="hidden size-6 text-line-strong transition group-hover:translate-x-1 group-hover:text-accent md:block" aria-hidden />
          </a>
        </li>
      ))}
    </ul>
  )
}

export function GuidesPage() {
  return (
    <Frame>
      <Hero title="Guides to sponsored work in the UK" text="The questions to settle before you spend an evening on an application, answered from the current GOV.UK rules." />
      <section className="mx-auto max-w-6xl px-5 py-14"><GuideList /></section>
      <Closing />
    </Frame>
  )
}

export function AboutPage() {
  return (
    <Frame>
      <Hero title="About Sponsor Jobs" text="A job search for people who need a UK employer to sponsor their visa." />
      <div className="prose mx-auto max-w-6xl px-5 py-14">
        <h2>Why it exists</h2>
        <p>Plenty of UK adverts never mention visas, so it’s easy to put hours into an application and then learn the employer can’t sponsor anyone. Sponsor Jobs only lists employers on the Home Office register, and shows what each advert says about sponsorship before you apply.</p>
        <h2>Where the jobs come from</h2>
        <p>We read employers’ own career boards every six hours and match each employer against the <Out to="government/publications/register-of-licensed-sponsors-workers">register of licensed sponsors</Out>. Jobs that have been taken down are marked closed. You always apply with the employer, not through us.</p>
        <h2>What it can’t tell you</h2>
        <ul>
          <li>We don’t cover every licensed sponsor. A job missing from here may still be sponsored.</li>
          <li>Adverts are read automatically, so check the wording on the employer’s site before you rely on it.</li>
          <li>A licence means an employer can sponsor someone. Whether it will for a particular job is its decision.</li>
          <li>Nothing here is immigration advice. For that, use GOV.UK or <Out to="find-an-immigration-adviser">find a registered immigration adviser</Out>.</li>
        </ul>
        <p>Sponsor Jobs is independent and isn’t connected to the Home Office.</p>
        <h2 id="contact">Contact</h2>
        <p>Found a wrong stamp, a missing employer or a problem with your account? Email <a href={`mailto:${EMAIL}`}>{EMAIL}</a>. If it’s about a job, include the link to the advert.</p>
      </div>
      <Closing />
    </Frame>
  )
}

const BODY: Record<string, ReactNode> = {
  'check-uk-visa-sponsor': <>
    <p className="lead">An employer needs a sponsor licence before it can sponsor you. The Home Office publishes a list of everyone who has one, so you can check in a couple of minutes.</p>
    <h2>1. Find the employer on the register</h2>
    <p>Open the <Out to="government/publications/register-of-licensed-sponsors-workers">register of licensed sponsors for workers</Out>, download the list and search for the employer’s name. It’s updated often, so use a fresh copy.</p>
    <p>Employers are listed under their legal name, which may not be the brand you know. If nothing comes up, look for the company name in the footer or privacy policy of its website and search for that. Check the town too, as different companies can have very similar names.</p>
    <h2>2. Read the route and rating</h2>
    <ul>
      <li><strong>Route</strong> is the type of visa the employer is licensed for. For most permanent jobs you’re looking for Skilled Worker.</li>
      <li><strong>A rating</strong> is a full licence. The employer can issue new certificates of sponsorship.</li>
      <li><strong>B rating</strong> means the licence has been downgraded. The employer can’t issue new certificates until it’s back to an A, except to extend the stay of people it already employs.</li>
    </ul>
    <h2>3. Check what the advert says</h2>
    <p>A licence shows an employer <em>can</em> sponsor someone. It doesn’t promise it will for every job. Look for a line about sponsorship or the right to work, often near the end of the advert.</p>
    <p>Be careful with “you must have the right to work in the UK”. Some employers mean they won’t sponsor. Others put it on every advert. If that’s all it says, ask.</p>
    <h2>4. Ask before you apply</h2>
    <p>Keep it short and specific, so it’s easy to answer:</p>
    <blockquote>Hello, I’m interested in the [job title] role. I’d need Skilled Worker sponsorship. Is that available for this position, and does the salary meet the going rate for its occupation code?</blockquote>
    <h2>What happens if you get the job</h2>
    <p>The employer assigns you a certificate of sponsorship. It’s an electronic record with a reference number, and you use that number to apply for your visa within 3 months of getting it. Being sponsored doesn’t guarantee the visa: you still have to meet the <a href="/guides/skilled-worker-visa-salary">salary</a> and other rules yourself.</p>
    <Sources items={[['government/publications/register-of-licensed-sponsors-workers', 'Register of licensed sponsors: workers'], ['uk-visa-sponsorship-employers/your-licence-rating', 'Sponsor licence ratings'], ['uk-visa-sponsorship-employers/certificates-of-sponsorship', 'Certificates of sponsorship']]} />
  </>,
  'skilled-worker-visa-salary': <>
    <p className="lead">For most people the job must pay at least £41,700 a year or the going rate for that type of work, whichever is higher. Some people can qualify from £33,400.</p>
    <h2>The two numbers to check</h2>
    <p>The first is the general minimum, £41,700 a year. The second is the <strong>going rate</strong>, which is set separately for each occupation. You have to meet the higher one.</p>
    <p>So a job paying £42,000 isn’t enough if the going rate for that work is £45,000.</p>
    <h2>How to find the going rate</h2>
    <ol>
      <li>Find the job’s 4-digit occupation code. If you have an offer, ask the employer. Otherwise, search by job title, and go by the description of the work, because similar titles can have different codes.</li>
      <li>Check the code in the <Out to="government/publications/skilled-worker-visa-eligible-occupations">list of eligible jobs</Out>. “Higher skilled” jobs qualify. “Medium skilled” ones usually qualify only if they’re on the immigration salary list or the temporary shortage list.</li>
      <li>Look up the code in the <Out to="government/publications/skilled-worker-visa-going-rates-for-eligible-occupations">going rates table</Out>.</li>
    </ol>
    <h2>When you can be paid less</h2>
    <div className="table-wrap"><table>
      <thead><tr><th scope="col">Your situation</th><th scope="col">Least you can be paid</th><th scope="col">Share of the going rate</th></tr></thead>
      <tbody>
        <tr><td>Under 26, a student or recent graduate, or in professional training</td><td>£33,400</td><td>70%</td></tr>
        <tr><td>Relevant PhD in a science, technology, engineering or maths subject</td><td>£33,400</td><td>80%</td></tr>
        <tr><td>Relevant PhD in another subject</td><td>£37,500</td><td>90%</td></tr>
        <tr><td>Job on the immigration salary list</td><td>£33,400</td><td>100%</td></tr>
      </tbody>
    </table></div>
    <p>You need to meet both columns. Take a recent graduate offered a job with a going rate of £45,000. 70% of that is £31,500, which is below the £33,400 floor, so the job has to pay at least £33,400.</p>
    <p>The student and graduate rate covers people in the UK on a Student visa at degree level or above, or on a Graduate visa, and people who were within the last 2 years. If you use it, your total stay is limited to 4 years, including any time already spent on a Graduate visa. The PhD rates only apply to certain jobs.</p>
    <h2>If your case is different</h2>
    <p>Some healthcare and education jobs follow national pay scales instead. There are also different rules if you’re extending a Skilled Worker visa or changing employer. Start from the <Out to="skilled-worker-visa/your-job">GOV.UK page on your job</Out>.</p>
    <Sources items={[['skilled-worker-visa/your-job', 'Skilled Worker visa: your job'], ['skilled-worker-visa/when-you-can-be-paid-less', 'Skilled Worker visa: when you can be paid less']]} />
  </>,
  'graduate-visa-to-skilled-worker': <>
    <p className="lead">A Graduate visa lets you work without a sponsor, but you can’t extend it. To stay on in a job, most people switch to a Skilled Worker visa, so it pays to look for a sponsor early.</p>
    <h2>How long you have</h2>
    <ul>
      <li><strong>2 years</strong> if you apply for the Graduate visa on or before 31 December 2026.</li>
      <li><strong>18 months</strong> if you apply on or after 1 January 2027.</li>
      <li><strong>3 years</strong> if you have a PhD or other doctoral qualification.</li>
    </ul>
    <p>It runs from the day your application is approved, not from graduation.</p>
    <h2>What you need to switch</h2>
    <ul>
      <li>A confirmed job offer from a <a href="/guides/check-uk-visa-sponsor">licensed sponsor</a>, and a certificate of sponsorship from them.</li>
      <li>A job on the eligible occupations list.</li>
      <li>A salary that meets the rules. Graduates can often use the <a href="/guides/skilled-worker-visa-salary">lower rate</a>, from £33,400 a year.</li>
      <li>English at level B2. A degree taught in English and awarded by a UK institution proves this.</li>
    </ul>
    <h2>The 4-year limit</h2>
    <p>If you use the lower graduate salary, your total stay is capped at 4 years, and time on your Graduate visa counts. After 18 months on a Graduate visa, that leaves up to two and a half years as a Skilled Worker at the lower rate. Ask the employer how pay progresses, because you’ll need to meet a different salary rule to stay longer.</p>
    <h2>What it costs from inside the UK</h2>
    <ul>
      <li>Application fee: £943 for up to 3 years, or £1,865 for longer. It’s lower for jobs on the immigration salary list.</li>
      <li>Healthcare surcharge: usually £1,035 for each year.</li>
    </ul>
    <p>Ask whether the employer covers any of this. Some do, and it’s a normal question once you have an offer.</p>
    <h2>When to start</h2>
    <p>You have to apply before your Graduate visa runs out, and you can apply up to 3 months before the job starts. Decisions usually take up to 8 weeks from inside the UK, and hiring can take months before that. Starting your search in the first half of your visa leaves room for a slow process or a second try.</p>
    <Sources items={[['graduate-visa', 'Graduate visa'], ['skilled-worker-visa/switch-to-this-visa', 'Skilled Worker visa: switch to this visa'], ['skilled-worker-visa/how-much-it-costs', 'Skilled Worker visa: how much it costs'], ['skilled-worker-visa/when-you-can-be-paid-less', 'Skilled Worker visa: when you can be paid less']]} />
  </>,
}

function Sources({ items }: { items: [string, string][] }) {
  return (
    <aside className="mt-14 border-t border-line-strong pt-6 text-[15px]">
      <p>Checked against GOV.UK on 30 December 2026. Rules and fees change, so confirm them there before you apply. This is general information, not immigration advice.</p>
      <ul>{items.map(([to, label]) => <li key={to}><Out to={to}>{label}</Out></li>)}</ul>
    </aside>
  )
}

export function GuidePage({ guide }: { guide: Guide }) {
  return (
    <Frame>
      <article>
        <Hero title={guide.title} text={guide.description}>
          <nav aria-label="Breadcrumb" className="mb-6 text-[15px] text-white/75"><a href="/guides" className="inline-block py-2 underline decoration-white/40 underline-offset-4 hover:text-white">Guides</a></nav>
        </Hero>
        <div className="prose mx-auto max-w-6xl px-5 py-14">{BODY[guide.slug]}</div>
      </article>
      <section className="mx-auto max-w-6xl px-5 pb-16">
        <h2 className="border-b border-line-strong pb-5 font-display text-[28px] font-bold tracking-[-0.03em]">Read next</h2>
        <GuideList guides={GUIDES.filter(g => g !== guide)} />
      </section>
      <Closing />
    </Frame>
  )
}
