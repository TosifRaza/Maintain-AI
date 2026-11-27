/**
 * Early visual smoke check (not the T09 suite): loads all six pages against
 * the live backend and captures desktop screenshots.
 */
import { chromium } from 'playwright-core'
import fs from 'node:fs'

const BASE = process.env.SMOKE_BASE_URL ?? 'http://127.0.0.1:5173'
const OUT = process.env.SMOKE_OUT ?? '/tmp/smoke'
fs.mkdirSync(OUT, { recursive: true })

const executablePath = process.env.CHROME_PATH ?? '/home/z/.cache/ms-playwright/chromium-1200/chrome-linux64/chrome'
const routes = [
  ['/', 'overview'],
  ['/predict', 'predict'],
  ['/analytics', 'analytics'],
  ['/models', 'models'],
  ['/history', 'history'],
  ['/about', 'about'],
]

const browser = await chromium.launch({ executablePath, headless: true })
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } })
const consoleErrors = []
page.on('console', (msg) => {
  if (msg.type() === 'error') consoleErrors.push(`${page.url()} :: ${msg.text()}`)
})
page.on('pageerror', (err) => consoleErrors.push(`${page.url()} :: PAGEERROR ${err.message}`))

for (const [route, name] of routes) {
  await page.goto(BASE + route, { waitUntil: 'networkidle', timeout: 30000 }).catch(async (e) => {
    console.log(`goto ${route} failed: ${e.message}; retrying with load`)
    await page.goto(BASE + route, { waitUntil: 'load', timeout: 30000 })
  })
  await page.waitForTimeout(1200)
  await page.screenshot({ path: `${OUT}/${name}.png`, fullPage: true })
  const title = await page.title()
  const bodyText = (await page.locator('main').innerText().catch(() => '')).slice(0, 300)
  console.log(`== ${route} :: ${title}`)
  console.log(bodyText.replace(/\n+/g, ' | ').slice(0, 260))
}

console.log('\n--- console errors ---')
console.log(consoleErrors.length === 0 ? 'none' : consoleErrors.join('\n'))
await browser.close()
