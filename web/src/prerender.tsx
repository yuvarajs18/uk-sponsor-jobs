/** Build step only: turns the public pages into HTML that works without JavaScript. Run by prerender.mjs. */
import { renderToString } from 'react-dom/server'
import { publicPage } from './pages/publicPage'
import { PAGES, SITE, type PageMeta } from './site'

const esc = (s: string) => s.replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;')

function head(p: PageMeta) {
  const url = SITE + p.path
  const metas: [string, string, string][] = [
    ['name', 'description', p.description],
    ['property', 'og:site_name', 'Sponsor Jobs'], ['property', 'og:locale', 'en_GB'], ['property', 'og:type', p.type],
    ['property', 'og:title', p.title], ['property', 'og:description', p.description], ['property', 'og:url', url],
    ['property', 'og:image', `${SITE}/og.png`], ['property', 'og:image:width', '1200'], ['property', 'og:image:height', '630'],
    ['property', 'og:image:alt', 'Sponsor Jobs: UK jobs at employers who can sponsor your visa'],
    ['name', 'twitter:card', 'summary_large_image'], ['name', 'twitter:title', p.title], ['name', 'twitter:description', p.description], ['name', 'twitter:image', `${SITE}/og.png`],
  ]
  return [
    `<title>${esc(p.title)}</title>`, `<link rel="canonical" href="${url}" />`,
    ...metas.map(([k, n, v]) => `<meta ${k}="${n}" content="${esc(v)}" />`),
    `<script type="application/ld+json">${JSON.stringify({ '@context': 'https://schema.org', '@graph': p.data }).replace(/</g, '\\u003c')}</script>`,
    '<noscript><style>.reveal,.skill{opacity:1!important;transform:none!important}</style></noscript>',
  ].join('\n    ')
}

export const pages = () => PAGES.map(p => ({ path: p.path, head: head(p), html: renderToString(publicPage(p.path)) }))
export const sitemap = () => `<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${PAGES.map(p => `  <url><loc>${SITE}${p.path}</loc><lastmod>${p.updated}</lastmod></url>`).join('\n')}
</urlset>
`
