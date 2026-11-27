/**
 * Stage 5 — final visual QA capture (authorization section 15).
 *
 * Captures the 16 required screenshots from the REAL running application
 * (real backend + real frontend dev server). Predictions, batch uploads and
 * monitoring replays are genuinely executed against the live API; nothing
 * is mocked or composed as a mockup image.
 *
 * Run: node tests/capture_stage5_screenshots.mjs
 */
import { chromium } from '@playwright/test'
import fs from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const here = path.dirname(fileURLToPath(import.meta.url))
const outDir = path.resolve(here, '..', '..', 'reports', 'stage5_screenshots')
fs.mkdirSync(outDir, { recursive: true })

const API = 'http://127.0.0.1:8000'
const APP = 'http://127.0.0.1:5173'

const shots = []

async function capture(browser, name, viewport, action) {
  const context = await browser.newContext({ viewport, deviceScaleFactor: 1 })
  const page = await context.newPage()
  try {
    await action(page)
    await page.screenshot({ path: path.join(outDir, name), fullPage: false })
    shots.push({ name, ok: true })
    console.log(`captured ${name}`)
  } catch (error) {
    shots.push({ name, ok: false, error: String(error).slice(0, 200) })
    console.error(`FAILED ${name}:`, String(error).slice(0, 200))
  } finally {
    await context.close()
  }
}

const FILL = async (page, values = { type: 'L', air: '298.1', process: '308.6', rpm: '1551', torque: '42.8', wear: '0' }) => {
  await page.getByLabel(/machine type/i).selectOption(values.type)
  await page.getByLabel(/air temperature/i).fill(values.air)
  await page.getByLabel(/process temperature/i).fill(values.process)
  await page.getByLabel(/rotational speed/i).fill(values.rpm)
  await page.getByLabel(/torque/i).fill(values.torque)
  await page.getByLabel(/tool wear/i).fill(values.wear)
}

const seedPredict = async (record) => {
  const response = await fetch(`${API}/api/predict`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(record),
  })
  if (response.status !== 201) throw new Error(`seed predict failed: ${response.status}`)
}

const main = async () => {
  const browser = await chromium.launch()

  // Seed ONE No-failure assessment through the REAL API. The Failure-record
  // seed is deliberately deferred until AFTER shot 16a so that the "Failure
  // only" filter genuinely matches nothing and the real EmptyState renders.
  await seedPredict({ machine_type: 'L', air_temperature: 298.1, process_temperature: 308.6, rotational_speed: 1551, torque: 42.8, tool_wear: 0 })

  // 1. Overview dashboard (desktop).
  await capture(browser, '01_overview_dashboard_1440.png', { width: 1440, height: 900 }, async (page) => {
    await page.goto(`${APP}/`)
    await page.getByRole('heading', { name: /Operations Overview/i }).waitFor()
    await page.waitForTimeout(1200)
  })

  // 2. Failure Prediction input (desktop).
  await capture(browser, '02_predict_input_1440.png', { width: 1440, height: 900 }, async (page) => {
    await page.goto(`${APP}/predict`)
    await page.getByRole('heading', { name: /machine health assessment/i }).waitFor()
    await page.waitForTimeout(700)
  })

  // 16a. GENUINE empty filter state (real DB, real filter — no mocking): at
  // this point the database holds only a No-failure record, so filtering for
  // Failure must render the real EmptyState component.
  await capture(browser, '16_empty_filter_state_1440.png', { width: 1440, height: 900 }, async (page) => {
    await page.goto(`${APP}/history`)
    await page.getByRole('heading', { name: /Prediction History/i }).waitFor()
    await page.getByText(/records? in the database/i).waitFor()
    await page.getByLabel(/prediction class/i).selectOption('failure')
    await page.getByText(/No Failure records exist yet/i).waitFor({ timeout: 8000 })
    await page.waitForTimeout(400)
  })

  // Seed the second assessment (a real Failure case) so History/Overview show
  // both outcome classes in the remaining shots.
  await seedPredict({ machine_type: 'M', air_temperature: 298.0, process_temperature: 308.0, rotational_speed: 1500, torque: 95.0, tool_wear: 80 })

  // 3. Actual prediction result (in-range sample, real POST).
  await capture(browser, '03_predict_result_1440.png', { width: 1440, height: 900 }, async (page) => {
    await page.goto(`${APP}/predict`)
    await page.getByRole('heading', { name: /machine health assessment/i }).waitFor()
    await FILL(page)
    await page.getByRole('button', { name: /analyse machine/i }).click()
    await page.getByText(/Assessment result/i).waitFor()
    await page.getByText(/Prediction ID/i).waitFor()
    // Bring the verdict card to the top of the viewport for the capture.
    await page.getByRole('heading', { name: /Assessment result/i }).scrollIntoViewIfNeeded()
    await page.waitForTimeout(400)
  })

  // 4. Out-of-distribution warning (torque 95 > training max, real POST).
  await capture(browser, '04_predict_out_of_distribution_warning_1440.png', { width: 1440, height: 900 }, async (page) => {
    await page.goto(`${APP}/predict`)
    await page.getByRole('heading', { name: /machine health assessment/i }).waitFor()
    await FILL(page, { type: 'M', air: '298', process: '308', rpm: '1500', torque: '95', wear: '80' })
    await page.getByRole('button', { name: /analyse machine/i }).click()
    await page.getByText(/Reliability warnings/i).waitFor()
    await page.getByRole('heading', { name: /Assessment result/i }).scrollIntoViewIfNeeded()
    await page.waitForTimeout(400)
  })

  // 5. Dataset Analytics with restored charts.
  await capture(browser, '05_dataset_analytics_with_charts_1440.png', { width: 1440, height: 900 }, async (page) => {
    await page.goto(`${APP}/analytics`)
    await page.getByRole('heading', { name: /Dataset Analytics/i }).waitFor()
    await page.waitForTimeout(2500)
  })

  // 6. Model Lab comparison.
  await capture(browser, '06_model_lab_comparison_1440.png', { width: 1440, height: 900 }, async (page) => {
    await page.goto(`${APP}/models`)
    await page.getByRole('heading', { name: /Model Lab/i }).waitFor()
    await page.getByRole('tab', { name: /Model Comparison/i }).waitFor()
    await page.getByText(/Baseline vs tuned F1/i).scrollIntoViewIfNeeded()
    await page.waitForTimeout(2200)
  })

  // 7. ROC and Precision-Recall curves (Final Evaluation tab).
  await capture(browser, '07_model_lab_roc_pr_curves_1440.png', { width: 1440, height: 900 }, async (page) => {
    await page.goto(`${APP}/models`)
    await page.getByRole('heading', { name: /Model Lab/i }).waitFor()
    await page.getByRole('tab', { name: /Final Evaluation/i }).click()
    await page.getByText(/ROC curves/i).waitFor()
    await page.waitForTimeout(2500)
    // Scroll the ROC/PR artifact section into view (artifact images render
    // lazily from the verified Stage 2 charts).
    await page.evaluate(() => {
      const heading = Array.from(document.querySelectorAll('h3, p'))
        .find((el) => /ROC curves/.test(el.textContent ?? ''))
      heading?.scrollIntoView({ block: 'center' })
      window.scrollBy(0, -80)
    })
    await page.waitForTimeout(800)
  })

  // 8. Prediction History.
  await capture(browser, '08_prediction_history_1440.png', { width: 1440, height: 900 }, async (page) => {
    await page.goto(`${APP}/history`)
    await page.getByRole('heading', { name: /Prediction History/i }).waitFor()
    await page.getByText(/records? in the database/i).waitFor()
    await page.waitForTimeout(800)
  })

  // 9. Batch Assessment (upload form).
  await capture(browser, '09_batch_assessment_1440.png', { width: 1440, height: 900 }, async (page) => {
    await page.goto(`${APP}/batch`)
    await page.getByRole('heading', { name: /Batch Assessment/i }).waitFor()
    await page.waitForTimeout(500)
  })

  // 10. Batch results (real upload with mixed valid/invalid rows).
  await capture(browser, '10_batch_results_1440.png', { width: 1440, height: 900 }, async (page) => {
    await page.goto(`${APP}/batch`)
    await page.getByRole('heading', { name: /Batch Assessment/i }).waitFor()
    const csv = [
      'machine_type,air_temperature,process_temperature,rotational_speed,torque,tool_wear',
      'L,298.1,308.6,1551,42.8,0',
      'L,299.4,309.8,1380,62.5,230',
      'M,298,308,1500,95,80',
      'M,298,308,1500,bad,80',
    ].join('\n')
    await page.locator('input[type="file"]').setInputFiles({ name: 'demo_batch.csv', mimeType: 'text/csv', buffer: Buffer.from(csv) })
    await page.getByRole('button', { name: /upload and assess/i }).click()
    await page.getByRole('heading', { name: /batch results/i }).waitFor()
    await page.waitForTimeout(500)
  })

  // 11. Simulated Monitoring replay running.
  await capture(browser, '11_simulated_monitoring_replay_1440.png', { width: 1440, height: 900 }, async (page) => {
    await page.goto(`${APP}/monitoring`)
    await page.getByRole('heading', { name: /Simulated Monitoring/i }).waitFor()
    await page.getByRole('button', { name: /^Start$/i }).click()
    await page.getByText(/Record 1 of 8,000/i).waitFor()
    await page.waitForTimeout(1200)
    await page.getByRole('button', { name: /^Pause$/i }).click()
    await page.getByText('Paused').waitFor()
    await page.waitForTimeout(400)
  })

  // 12. About Project.
  await capture(browser, '12_about_project_1440.png', { width: 1440, height: 900 }, async (page) => {
    await page.goto(`${APP}/about`)
    await page.getByRole('heading', { name: /MAINTAIN AI/i }).first().waitFor()
    await page.waitForTimeout(800)
  })

  // 13. Mobile dashboard (360px).
  await capture(browser, '13_mobile_dashboard_360.png', { width: 360, height: 740 }, async (page) => {
    await page.goto(`${APP}/`)
    await page.getByRole('heading', { name: /Operations Overview/i }).waitFor()
    await page.waitForTimeout(1000)
  })

  // 14. Mobile prediction interface.
  await capture(browser, '14_mobile_predict_360.png', { width: 360, height: 740 }, async (page) => {
    await page.goto(`${APP}/predict`)
    await page.getByRole('heading', { name: /machine health assessment/i }).waitFor()
    await page.waitForTimeout(600)
  })

  // 15. Mobile monitoring interface.
  await capture(browser, '15_mobile_monitoring_360.png', { width: 360, height: 740 }, async (page) => {
    await page.goto(`${APP}/monitoring`)
    await page.getByRole('heading', { name: /Simulated Monitoring/i }).waitFor()
    await page.getByRole('button', { name: /^Start$/i }).click()
    await page.getByText(/Record 1 of 8,000/i).waitFor()
    await page.waitForTimeout(800)
    await page.getByRole('button', { name: /^Pause$/i }).click()
    await page.getByText('Paused').waitFor()
  })

  // 16b. Honest offline error state (backend unreachable at the network layer).
  await capture(browser, '16_error_and_empty_states_1440.png', { width: 1440, height: 900 }, async (page) => {
    await page.route('**/api/**', (route) => route.abort('connectionrefused'))
    await page.goto(`${APP}/history`)
    await page.getByText(/History unavailable|The MAINTAIN AI backend is not reachable/i).first().waitFor()
    await page.waitForTimeout(400)
  })

  await browser.close()

  const failed = shots.filter((s) => !s.ok)
  fs.writeFileSync(path.join(outDir, 'capture_manifest.json'), JSON.stringify({ shots }, null, 2))
  console.log(`\n${shots.length - failed.length}/${shots.length} screenshots captured -> ${outDir}`)
  if (failed.length > 0) process.exit(1)
}

main().catch((error) => {
  console.error(error)
  process.exit(1)
})
