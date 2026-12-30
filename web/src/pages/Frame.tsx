import { ShieldCheck } from 'lucide-react'
import type { ReactNode } from 'react'
import { linkProps } from '../router'
import { EMAIL } from '../site'
import { BrandMark } from './Brand'

/** Header and footer shared by the public pages. Links between public pages are full page loads, so each arrives with its own title and tags. */
export function SiteHeader() {
  return (
    <header className="sticky top-0 z-30 bg-navy text-white">
      <div className="mx-auto flex max-w-6xl items-center gap-2 px-5 py-3.5">
        <a href="/" className="flex items-center gap-2.5" aria-label="Sponsor Jobs home"><BrandMark light /><span className="font-display text-[17px] font-bold tracking-[-0.01em]">Sponsor Jobs</span></a>
        <nav className="ml-8 hidden gap-7 text-[15px] text-white/75 md:flex" aria-label="Main">
          <a href="/#stamps" className="py-2.5 hover:text-white">The stamps</a>
          <a href="/#tools" className="py-2.5 hover:text-white">What you get</a>
          <a href="/guides" className="py-2.5 hover:text-white">Guides</a>
          <a href="/about" className="py-2.5 hover:text-white">About</a>
        </nav>
        <span className="flex-1" />
        <a {...linkProps('/login')} className="rounded-xl px-3 py-2.5 text-[15px] font-semibold hover:bg-white/10">Sign in</a>
        <a {...linkProps('/signup')} className="hidden rounded-xl bg-white px-4 py-2.5 text-[15px] font-semibold text-navy hover:bg-accent-soft sm:block">Create account</a>
      </div>
    </header>
  )
}

export function SiteFooter({ release }: { release?: string | null }) {
  return (
    <footer className="bg-navy text-white/70">
      <div className="mx-auto max-w-6xl border-t border-white/15 px-5 py-10 text-[15px]">
        <div className="flex flex-col gap-6 md:flex-row md:items-center md:justify-between">
          <nav className="flex flex-wrap gap-x-7" aria-label="Footer">
            <a href="/guides" className="py-2.5 hover:text-white">Guides</a>
            <a href="/about" className="py-2.5 hover:text-white">About</a>
            <a href="/about#contact" className="py-2.5 hover:text-white">Contact</a>
          </nav>
          <a href={`mailto:${EMAIL}`} className="py-2.5 font-semibold text-white underline decoration-white/40 underline-offset-4 hover:decoration-white">{EMAIL}</a>
        </div>
        <div className="mt-6 flex flex-col gap-2 text-[14px] text-white/65 md:flex-row md:justify-between">
          <p className="flex items-center gap-2"><ShieldCheck className="size-4 shrink-0" aria-hidden />Uses the public register of licensed sponsors{release ? `, published ${new Date(release).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', year: 'numeric' })}` : ''}.</p>
          <p>Independent tool. Not affiliated with the Home Office.</p>
        </div>
      </div>
    </footer>
  )
}

export function Frame({ children }: { children: ReactNode }) {
  return (
    <div className="h-dvh overflow-y-auto overflow-x-hidden scroll-smooth bg-surface text-[16px]">
      <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-surface focus:px-3 focus:py-2">Skip to content</a>
      <SiteHeader />
      <main id="main">{children}</main>
      <SiteFooter />
    </div>
  )
}
