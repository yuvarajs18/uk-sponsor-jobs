// After `vite build`: write each public page as real HTML, plus app.html (the empty shell for sign-in and the dashboard).
import fs from 'node:fs'
import path from 'node:path'
import { pages, sitemap } from './.prerender/prerender.js'

const out = path.resolve(import.meta.dirname, process.argv[2] ?? '../agent/static/app')
const template = fs.readFileSync(path.join(out, 'index.html'), 'utf8')
const HEAD = /<!--head-->[\s\S]*<!--\/head-->/, ROOT = '<div id="root"></div>'
if (!HEAD.test(template) || !template.includes(ROOT)) throw new Error('index.html has lost its <!--head--> markers or empty #root')

fs.writeFileSync(path.join(out, 'app.html'), template.replace(HEAD, () => '<title>Sponsor Jobs</title>\n    <meta name="robots" content="noindex" />'))
for (const p of pages()) {
  const file = path.join(out, p.path, 'index.html')
  fs.mkdirSync(path.dirname(file), { recursive: true })
  fs.writeFileSync(file, template.replace(HEAD, () => p.head).replace(ROOT, () => `<div id="root">${p.html}</div>`))
  console.log(`prerendered ${p.path}`)
}
fs.writeFileSync(path.join(out, 'sitemap.xml'), sitemap())
