/**
 * Stage 4 visual QA capture.
 *
 * Modes (chosen via CLI arg):
 *   main    — desktop 1440 views of all six pages, a real submitted
 *             assessment, responsive captures at 768/1024 and mobile 360
 *             views; screenshots land in $QA_OUT (default /tmp/qa).
 *   offline — backend stopped: honest error states (real network failures).
 *   empty   — real backend on a fresh empty database: empty states.
 *
 * Every screenshot is a real rendered page of the real application.
 */
import { chromium } from 'playwright-core'
import fs from 'node:fs'

const MODE = process.argv[2] ?? 'main'
const BASE = process.env.QA_BASE_URL ?? 'http://127.0.0.1:5173'
const API = process.env.QA_API_URL ?? 'http://127.0.0.1:8000'
const OUT = process.env.QA_OUT ?? '/tmp/qa'
fs.mkdirSync(OUT, { recursive: true })

const executablePath = process.env.CHROME_PATH ?? '/home/z/.cache/ms-playwright/chromium-1200/chrome-linux64/chrome'
const browser = await chromium.launch({ executablePath, headless: true })

async function newPage(viewport) {
  const page = await browser.newPage({ viewport })
  page.on('pageerror', (err) => console.log(`PAGEERROR: ${err.message}`))
  return page
}

async function shot(page, name) {
  await page.waitForTimeout(700)
  await page.screenshot({ path: `${OUT}/${name}.png`, fullPage: true })
  console.log(`captured ${name}`)
}

if (MODE === 'main') {
  // ---------------- Desktop 1440 ----------------
  const page = await newPage({ width: 1440, height: 900 })
  await page.goto(BASE + '/', { waitUntil: 'networkidle' })
  await shot(page, '01_overview_dashboard_1440')

  // Failure Prediction — input state
  await page.goto(BASE + '/predict', { waitUntil: 'networkidle' })
  await shot(page, '02_predict_input_1440')

  // Real submitted assessment → result state (two records for history)
  await page.getByRole('button', { name: /Example A/i }).click()
  await page.getByRole('button', { name: /analyse machine/i }).click()
  await page.getByText(/Assessment result/i).waitFor({ timeout: 15000 })
  await page.waitForTimeout(800)
  await shot(page, '03_predict_result_1440')

  await page.getByRole('button', { name: /^Reset$/i }).click()
  await page.getByRole('button', { name: /Example B/i }).click()
  await page.getByRole('button', { name: /analyse machine/i }).click()
  await page.getByText(/Assessment result/i).waitFor({ timeout: 15000 })
  await page.waitForTimeout(800)
  await shot(page, '04_predict_result_warning_1440')

  // Dataset Analytics
  await page.goto(BASE + '/analytics', { waitUntil: 'networkidle' })
  await shot(page, '05_analytics_1440')

  // Model Lab (comparison tab + final evaluation tab)
  await page.goto(BASE + '/models', { waitUntil: 'networkidle' })
  await shot(page, '06_model_lab_comparison_1440')
  await page.getByRole('tab', { name: /Final Evaluation/i }).click()
  await page.waitForTimeout(600)
  await shot(page, '07_model_lab_final_evaluation_1440')

  // Prediction History (with the two records above) + details dialog
  await page.goto(BASE + '/history', { waitUntil: 'networkidle' })
  await shot(page, '08_history_1440')
  await page.getByRole('button', { name: /open details of prediction/i }).first().click()
  await page.getByRole('dialog').waitFor({ timeout: 5000 })
  await page.waitForTimeout(500)
  await shot(page, '09_history_details_dialog_1440')
  await page.keyboard.press('Escape')

  // About Project
  await page.goto(BASE + '/about', { waitUntil: 'networkidle' })
  await shot(page, '10_about_1440')

  // ---------------- Responsive widths ----------------
  for (const width of [768, 1024]) {
    const p = await newPage({ width, height: 900 })
    await p.goto(BASE + '/', { waitUntil: 'networkidle' })
    await shot(p, `11_overview_${width}`)
    await p.close()
  }

  // ---------------- Mobile 360 ----------------
  const mobile = await newPage({ width: 360, height: 740 })
  await mobile.goto(BASE + '/', { waitUntil: 'networkidle' })
  await shot(mobile, '12_mobile_dashboard_360')
  await mobile.goto(BASE + '/predict', { waitUntil: 'networkidle' })
  await shot(mobile, '13_mobile_predict_360')
  // Drawer open state
  await mobile.getByRole('button', { name: /open navigation menu/i }).click()
  await mobile.getByRole('dialog', { name: /navigation menu/i }).waitFor({ timeout: 5000 })
  await shot(mobile, '14_mobile_drawer_360')
  await mobile.close()
  await page.close()
}

if (MODE === 'offline') {
  // Honest error states with the backend actually stopped.
  const page = await newPage({ width: 1440, height: 900 })
  await page.goto(BASE + '/history', { waitUntil: 'load' })
  await page.getByText(/History unavailable|backend is not reachable/i).first().waitFor({ timeout: 20000 })
  await shot(page, '15_error_history_offline_1440')

  await page.goto(BASE + '/predict', { waitUntil: 'load' })
  await page.getByRole('button', { name: /Example A/i }).click()
  await page.getByRole('button', { name: /analyse machine/i }).click()
  await page.getByText(/Assessment could not be completed/i).waitFor({ timeout: 20000 })
  await shot(page, '16_error_predict_offline_1440')
  await page.close()
}

if (MODE === 'empty') {
  // Real backend on a fresh, empty database.
  const page = await newPage({ width: 1440, height: 900 })
  await page.goto(BASE + '/history', { waitUntil: 'networkidle' })
  await page.getByText(/No predictions yet/i).waitFor({ timeout: 20000 })
  await shot(page, '17_empty_history_1440')

  await page.goto(BASE + '/', { waitUntil: 'networkidle' })
  await page.getByText(/No assessments yet/i).waitFor({ timeout: 20000 })
  await shot(page, '18_empty_overview_recent_1440')
  await page.close()
}

await browser.close()
console.log('done')
