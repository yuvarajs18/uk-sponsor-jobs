import { GUIDES, pageFor } from '../site'
import { AboutPage, GuidePage, GuidesPage } from './Guides'
import { Landing } from './Landing'

/** The public page at this address, or null if it isn't one. */
export function publicPage(path: string) {
  const page = pageFor(path)
  if (!page) return null
  if (page.path === '/') return <Landing />
  if (page.path === '/about') return <AboutPage />
  if (page.path === '/guides') return <GuidesPage />
  return <GuidePage guide={GUIDES.find(g => page.path === `/guides/${g.slug}`)!} />
}
