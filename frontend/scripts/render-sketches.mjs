// Render docs/ui-sketches/wireframes.html to one PNG per <section>.
// Run: cd frontend && node scripts/render-sketches.mjs
import { chromium } from '@playwright/test'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))
const dir = path.resolve(here, '../../docs/ui-sketches')
const b = await chromium.launch(process.env.PW_CHROME ? { executablePath: process.env.PW_CHROME } : {})
const p = await b.newPage({ viewport: { width: 1260, height: 900 }, deviceScaleFactor: 1.5 })
await p.goto('file://' + path.join(dir, 'wireframes.html'))
for (const s of await p.locator('section').all()) {
  const id = await s.getAttribute('id')
  await s.screenshot({ path: path.join(dir, `${id}.png`) })
  console.log('wrote', `${id}.png`)
}
await b.close()
