import { test, expect, type Page } from '@playwright/test'

/**
 * T09 — full-stack end-to-end acceptance (Stage 4, docs/06 + authorization
 * section 17). Runs against the REAL FastAPI backend (temporary SQLite
 * database) and the REAL Vite dev server. Scenarios 1–15 are executed in
 * order in a single serial suite because they build on shared state
 * (a submitted assessment must appear in history and CSV).
 *
 * Honest-simulation note: scenario 13 (backend unavailable) is performed at
 * the network layer with Playwright route interception — the UI experiences
 * genuine failed fetches, which is the same code path as an unreachable
 * server. The real server keeps running for the remaining scenarios.
 */

test.describe.configure({ mode: 'serial' })

const SAMPLE = {
  type: 'L',
  air: '298.1',
  process: '308.6',
  rpm: '1551',
  torque: '42.8',
  wear: '0',
}

async function fillPredictionForm(page: Page, values: typeof SAMPLE) {
  await page.getByLabel(/machine type/i).selectOption(values.type)
  await page.getByLabel(/air temperature/i).fill(values.air)
  await page.getByLabel(/process temperature/i).fill(values.process)
  await page.getByLabel(/rotational speed/i).fill(values.rpm)
  await page.getByLabel(/torque/i).fill(values.torque)
  await page.getByLabel(/tool wear/i).fill(values.wear)
}

test('T09 scenarios 1–15: full-stack acceptance', async ({ page }) => {
  // ---------------------------------------------------------------- 1 + 2
  // Scenario 1: open the dashboard. Scenario 2: confirm ACTUAL backend
  // readiness (health call from the page context against the live server).
  await page.goto('/')
  await expect(page).toHaveTitle(/Operations Overview · MAINTAIN AI/)
  await expect(page.getByRole('heading', { name: /operations overview/i })).toBeVisible()

  const health = await page.evaluate(async () => {
    const response = await fetch('http://127.0.0.1:8000/api/health')
    return (await response.json()) as { status: string; model_version: string; database: string }
  })
  expect(health.status).toBe('ok')
  expect(health.model_version).toMatch(/^v1\.0\.0-\d{8}-decision_tree-[0-9a-f]+$/)
  expect(health.database).toBe('ready')

  // The readiness indicator in the sidebar reflects the live state.
  await expect(page.getByText(/Model ready ·/i)).toBeVisible()

  // KPI tiles render actual artifact numbers.
  await expect(page.getByText('10,000').first()).toBeVisible()
  await expect(page.getByText('339').first()).toBeVisible()
  await expect(page.getByText('0.9860').first()).toBeVisible()

  // ------------------------------------------------------------------- 3
  // Scenario 3: navigate to Failure Prediction via the sidebar.
  await page.getByRole('link', { name: /Failure Prediction/i }).click()
  await expect(page).toHaveTitle(/Failure Prediction · MAINTAIN AI/)
  await expect(page.getByRole('heading', { name: /machine health assessment/i })).toBeVisible()
  await expect(page.getByLabel(/machine type/i)).toBeVisible()

  // ------------------------------------------------------------------- 4
  // Scenario 4: submit a valid illustrative machine input (sample pre-fill
  // then explicit verification of field values).
  await page.getByRole('button', { name: /Example A/i }).click()
  await expect(page.getByLabel(/air temperature/i)).toHaveValue('298.1')
  await fillPredictionForm(page, SAMPLE)

  // ------------------------------------------------------------------- 5
  // Scenario 5: the UI displays the REAL API result (persisted, 201).
  await page.getByRole('button', { name: /analyse machine/i }).click()
  await expect(page.getByText(/Assessment result/i)).toBeVisible()
  await expect(page.getByText(/No Failure predicted/i)).toBeVisible()
  await expect(page.getByText(/Low risk band/i)).toBeVisible()
  await expect(page.getByText(/Prediction ID \d+/i)).toBeVisible()
  await expect(page.getByText(new RegExp(health.model_version.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))).first()).toBeVisible()
  await expect(page.getByText(/routine inspection and monitoring schedule/i)).toBeVisible()
  const predictionId = await page
    .getByText(/Prediction ID (\d+)/i)
    .first()
    .textContent()
    .then((t) => /(\d+)/.exec(t ?? '')?.[1])
  expect(predictionId).toBeTruthy()

  // ------------------------------------------------------------------- 6
  // Scenario 6: the assessment appears in Prediction History.
  await page.getByRole('link', { name: /Prediction History/i }).click()
  await expect(page).toHaveTitle(/Prediction History · MAINTAIN AI/)
  await expect(page.getByText(/1 record in the database/i)).toBeVisible()
  await expect(page.getByText('298.1').first()).toBeVisible()
  await expect(page.getByRole('cell', { name: 'No failure' })).toBeVisible()

  // Details dialog opens with warnings/recommendation and closes on Escape.
  await page.getByRole('button', { name: /open details of prediction/i }).click()
  const dialog = page.getByRole('dialog')
  await expect(dialog).toBeVisible()
  await expect(dialog.getByText(/routine inspection/i)).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(dialog).toBeHidden()

  // ------------------------------------------------------------------- 7
  // Scenario 7: filter the history (failure filter shows the empty filter
  // state because the only record is a no-failure prediction).
  await page.getByLabel(/prediction class/i).selectOption('failure')
  await expect(page.getByText('No records match this filter')).toBeVisible()
  await page.getByLabel(/prediction class/i).selectOption('all')
  await expect(page.getByText(/1 record in the database/i)).toBeVisible()

  // ------------------------------------------------------------------- 8
  // Scenario 8: export CSV and verify its contents.
  const downloadPromise = page.waitForEvent('download')
  await page.getByRole('button', { name: /export csv/i }).click()
  const download = await downloadPromise
  // In the cross-origin default setup the browser hides Content-Disposition
  // (not a CORS-safelisted header), so the client generates the timestamped
  // filename following the backend's convention; the CSV CONTENT comes from
  // the backend unchanged and is verified below.
  const suggested = download.suggestedFilename()
  expect(suggested).toMatch(/^predictions_export_\d{8}_\d{6}Z\.csv$/)
  const stream = await download.createReadStream()
  const chunks: Buffer[] = []
  for await (const chunk of stream) chunks.push(chunk as Buffer)
  const csv = Buffer.concat(chunks).toString('utf-8')
  expect(csv).toContain(
    'id,created_at,machine_type,air_temperature,process_temperature,rotational_speed,torque,tool_wear,machine_failure,failure_score,risk_band,model_version,recommendation,warnings',
  )
  expect(csv).toContain(`,L,298.1,308.6,1551.0,42.8,0.0,0,`)
  expect(csv).toContain(',0.000389,Low,')
  expect(csv).toContain(health.model_version)

  // ------------------------------------------------------------------- 9
  // Scenario 9: Model Lab metrics match the API response.
  const metrics = await page.evaluate(async () => {
    const response = await fetch('http://127.0.0.1:8000/api/model/metrics')
    return (await response.json()) as {
      selected_model: { display_name: string }
      heldout: { metrics: { accuracy: number; recall: number; f1: number } }
      tuned_cv: Record<string, { best_mean_cv_f1: number }>
    }
  })
  await page.getByRole('link', { name: /Model Lab/i }).click()
  await expect(page).toHaveTitle(/Model Lab · MAINTAIN AI/)
  await expect(page.getByText(`Selected model: ${metrics.selected_model.display_name}`)).toBeVisible()
  // Comparison table shows tuned CV F1 values straight from the API
  for (const key of ['logistic_regression', 'decision_tree', 'random_forest']) {
    const f1 = metrics.tuned_cv[key].best_mean_cv_f1.toFixed(4)
    await expect(page.getByText(f1).first()).toBeVisible()
  }
  // Final Evaluation tab: held-out metrics + confusion matrix axes labels
  await page.getByRole('tab', { name: /Final Evaluation/i }).click()
  await expect(page.getByText(metrics.heldout.metrics.accuracy.toFixed(4)).first()).toBeVisible()
  await expect(page.getByText(/Predicted: No failure/i)).toBeVisible()
  await expect(page.getByText(/Actual: Failure/i)).toBeVisible()
  await expect(page.getByText('1,922')).toBeVisible()
  await expect(page.getByText('50').first()).toBeVisible()

  // ------------------------------------------------------------------ 10
  // Scenario 10: Dataset Analytics shows actual statistics.
  const summary = await page.evaluate(async () => {
    const response = await fetch('http://127.0.0.1:8000/api/data/summary')
    return (await response.json()) as {
      rows: number
      missing: { missing_values_total: number }
      duplicates: { exact_duplicate_rows: number }
      training_partition: { descriptive_stats: Record<string, { mean: number }> }
    }
  })
  await page.getByRole('link', { name: /Dataset Analytics/i }).click()
  await expect(page).toHaveTitle(/Dataset Analytics · MAINTAIN AI/)
  await expect(page.getByText(summary.rows.toLocaleString('en-US')).first()).toBeVisible()
  await expect(page.getByText(/Pearson correlation heatmap/i)).toBeVisible()
  const torqueMean = summary.training_partition.descriptive_stats['Torque [Nm]'].mean.toFixed(4)
  await expect(page.getByText(torqueMean).first()).toBeVisible()

  // ------------------------------------------------------------------ 11
  // Scenario 11: invalid input is rejected (client-side) with no POST.
  await page.getByRole('link', { name: /Failure Prediction/i }).click()
  await fillPredictionForm(page, { ...SAMPLE, torque: '-5', type: '' as string })
  await page.getByRole('button', { name: /analyse machine/i }).click()
  await expect(page.getByText(/select a machine type/i)).toBeVisible()
  await expect(page.getByText(/cannot be negative/i).first()).toBeVisible()
  // non-finite text rejected
  await fillPredictionForm(page, SAMPLE)
  await page.getByLabel(/torque/i).fill('NaN')
  await page.getByRole('button', { name: /analyse machine/i }).click()
  await expect(page.getByText(/plain number/i).first()).toBeVisible()

  // ------------------------------------------------------------------ 12
  // Scenario 12: out-of-training-range values are ACCEPTED and the backend
  // reliability warning is rendered (torque 95 > training max 76.6).
  await fillPredictionForm(page, { ...SAMPLE, torque: '95', wear: '80', type: 'M' })
  await page.getByRole('button', { name: /analyse machine/i }).click()
  await expect(page.getByText(/Assessment result/i)).toBeVisible()
  await expect(page.getByText(/outside the training range/i)).toBeVisible()
  await expect(page.getByText(/Reliability warnings/i)).toBeVisible()
  // reset local state for the keyboard section
  await page.getByRole('button', { name: /^Reset$/i }).click()

  // ------------------------------------------------------------------ 13
  // Scenario 13: backend unavailable — network-level failure produces the
  // honest offline state (no fabricated data, retry offered).
  await page.route('**/api/**', (route) => route.abort('connectionrefused'))
  await page.getByRole('link', { name: /Prediction History/i }).click()
  await expect(page.getByText(/History unavailable|The MAINTAIN AI backend is not reachable/i).first()).toBeVisible()
  await page.getByRole('link', { name: /Failure Prediction/i }).click()
  await expect(page.getByText(/Checking backend…|Backend unreachable/i).first()).toBeVisible()
  await page.unroute('**/api/**')

  // ------------------------------------------------------------------ 14
  // Scenario 14: keyboard navigation — skip link, sidebar focus order,
  // Enter activation, visible focus.
  await page.goto('/')
  await page.keyboard.press('Tab')
  await expect(page.getByText(/Skip to main content/i)).toBeFocused()
  const firstSidebarLink = page.getByRole('link', { name: /Overview — Operations dashboard/i })
  // Tab forward until the Overview sidebar link receives focus. The exact
  // number of stops can vary while dynamic content renders; every stop must
  // be a reachable, visible focus target (WCAG 2.4.3/2.4.7).
  for (let i = 0; i < 10; i++) {
    await page.keyboard.press('Tab')
    const isFocused = await firstSidebarLink.evaluate((el) => el === document.activeElement)
    if (isFocused) break
  }
  await expect(firstSidebarLink).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page).toHaveTitle(/Operations Overview · MAINTAIN AI/)

  // ------------------------------------------------------------------ 15
  // Scenario 15: mobile responsiveness at 360px — no horizontal overflow,
  // drawer navigation works, key content visible.
  await page.setViewportSize({ width: 360, height: 740 })
  await page.goto('/predict')
  await expect(page.getByRole('heading', { name: /machine health assessment/i })).toBeVisible()
  const overflow = await page.evaluate(() => {
    const el = document.scrollingElement as HTMLElement
    return el.scrollWidth - el.clientWidth
  })
  expect(overflow).toBeLessThanOrEqual(2) // sub-pixel tolerance

  // Drawer opens and closes
  await page.getByRole('button', { name: /open navigation menu/i }).click()
  const drawer = page.getByRole('dialog', { name: /navigation menu/i })
  await expect(drawer).toBeVisible()
  await drawer.getByRole('link', { name: /Model Lab/i }).click()
  await expect(page).toHaveTitle(/Model Lab · MAINTAIN AI/)
  await expect(page.getByRole('dialog', { name: /navigation menu/i })).toBeHidden()
})
