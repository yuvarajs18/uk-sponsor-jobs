/** Facts about the site that search engines, share previews and the public pages all use. */
export const SITE = 'https://jobs.ydreams.co.uk'
export const EMAIL = 'jobs@ydreams.co.uk'
export const SUMMARY = 'Search UK jobs at employers on the Home Office register of licensed sponsors, and see what each advert says about visa sponsorship.'

export type Guide = { slug: string; title: string; short: string; description: string; published: string }

export const GUIDES: Guide[] = [
  {
    slug: 'check-uk-visa-sponsor', short: 'Can this employer sponsor me?', published: '2026-12-30',
    title: 'How to check if a UK employer can sponsor your visa',
    description: 'Find an employer on the Home Office register, read its rating and route, and ask the recruiter the right question before you apply.',
  },
  {
    slug: 'skilled-worker-visa-salary', short: 'Is the salary high enough?', published: '2026-12-30',
    title: 'Skilled Worker visa salary: how much a job needs to pay',
    description: 'The £41,700 minimum, how going rates work, and when graduates, under-26s and PhD holders can be paid less.',
  },
  {
    slug: 'graduate-visa-to-skilled-worker', short: 'What comes after a Graduate visa?', published: '2026-12-30',
    title: 'Moving from a Graduate visa to a Skilled Worker visa',
    description: 'How long a Graduate visa lasts from January 2027, what you need to switch, what it costs, and when to start looking for a sponsor.',
  },
]

export const FAQ = [
  { q: 'Does a licensed employer have to sponsor me?', a: 'No. A licence means the employer is able to sponsor workers, not that it will for every role. That’s why each job also shows what its own advert says.' },
  { q: 'Where do the jobs come from?', a: 'From employers’ own career boards. We match each employer against the Home Office register of licensed sponsors and leave out the ones that aren’t on it.' },
  { q: 'How do I apply?', a: 'On the employer’s own site. Each job links to the original advert, and shows an application email if the advert gives one.' },
  { q: 'What happens to my CV?', a: 'It’s kept in your account and used to work out your match scores. Only you can see it, and you can delete your account at any time.' },
]

export type PageMeta = { path: string; title: string; description: string; type: 'website' | 'article'; updated: string; data: object[] }

const ORG = {
  '@type': 'Organization', '@id': `${SITE}/#organization`, name: 'Sponsor Jobs', url: `${SITE}/`, description: SUMMARY, email: EMAIL,
  logo: { '@type': 'ImageObject', url: `${SITE}/logo.png`, width: 512, height: 512 },
  contactPoint: { '@type': 'ContactPoint', contactType: 'customer support', email: EMAIL, availableLanguage: 'en' },
}
const WEBSITE = { '@type': 'WebSite', '@id': `${SITE}/#website`, name: 'Sponsor Jobs', url: `${SITE}/`, inLanguage: 'en-GB', publisher: { '@id': ORG['@id'] } }
const crumbs = (...items: [string, string][]) => ({
  '@type': 'BreadcrumbList', itemListElement: items.map(([name, path], i) => ({ '@type': 'ListItem', position: i + 1, name, item: SITE + path })),
})

/** Every page that's built as real HTML and listed in the sitemap. */
export const PAGES: PageMeta[] = [
  {
    path: '/', title: 'Sponsor Jobs: UK jobs from licensed visa sponsors', description: SUMMARY, type: 'website', updated: '2026-12-30',
    data: [ORG, WEBSITE, { '@type': 'FAQPage', '@id': `${SITE}/#questions`, mainEntity: FAQ.map(f => ({ '@type': 'Question', name: f.q, acceptedAnswer: { '@type': 'Answer', text: f.a } })) }],
  },
  {
    path: '/about', title: 'About and contact | Sponsor Jobs', type: 'website', updated: '2026-12-30',
    description: 'What Sponsor Jobs does, where its jobs come from, what it can’t tell you, and how to get in touch.',
    data: [ORG, WEBSITE, { '@type': 'AboutPage', url: `${SITE}/about`, name: 'About Sponsor Jobs', about: { '@id': ORG['@id'] } }, crumbs(['Home', '/'], ['About', '/about'])],
  },
  {
    path: '/guides', title: 'UK visa sponsorship guides for job seekers | Sponsor Jobs', type: 'website', updated: '2026-12-30',
    description: 'Short guides to finding sponsored work in the UK: checking an employer, checking a salary, and moving on from a Graduate visa.',
    data: [ORG, WEBSITE, { '@type': 'CollectionPage', url: `${SITE}/guides`, name: 'Guides', hasPart: GUIDES.map(g => ({ '@type': 'Article', headline: g.title, url: `${SITE}/guides/${g.slug}` })) }, crumbs(['Home', '/'], ['Guides', '/guides'])],
  },
  ...GUIDES.map((g): PageMeta => ({
    path: `/guides/${g.slug}`, title: `${g.title} | Sponsor Jobs`, description: g.description, type: 'article', updated: g.published,
    data: [ORG, WEBSITE, {
      '@type': 'Article', headline: g.title, description: g.description, url: `${SITE}/guides/${g.slug}`, mainEntityOfPage: `${SITE}/guides/${g.slug}`,
      image: `${SITE}/og.png`, datePublished: g.published, dateModified: g.published, inLanguage: 'en-GB', author: { '@id': ORG['@id'] }, publisher: { '@id': ORG['@id'] },
    }, crumbs(['Home', '/'], ['Guides', '/guides'], [g.title, `/guides/${g.slug}`])],
  })),
]

export const pageFor = (path: string) => PAGES.find(p => p.path === (path.replace(/\/+$/, '') || '/'))
