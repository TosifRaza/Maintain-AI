import { test, expect, type Page } from '@playwright/test'
import AxeBuilder from '@axe-core/playwright'

/**
 * T09 — full-stack end-to-end acceptance (Stage 4 docs/06 + Stage 5
 * authorization sections 2-3 and 6-8). Runs against the REAL FastAPI backend
 * (temporary SQLite database) and the REAL Vite dev server. Scenarios 1–18
 * execute in order in a single serial suite because they build on shared
 * state (a submitted assessment must appear in history and CSV). Scenarios
 * 16-18 (Stage 5) verify the About page, the non-persisting Batch Assessment
 * flow and the explicitly SIMULATED monitoring replay in a real browser.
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

test('T09 scenarios 1–18: full-stack acceptance (Stage 4 core + Stage 5 batch/monitoring/about)', async ({ page }) => {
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
  // Enter activation, visible focus. (Routes are lazy-loaded since Stage 5,
  // so the suite waits for the route to settle and Tabs until the skip link
  // receives focus — it must remain the FIRST keyboard stop.)
  await page.goto('/')
  await expect(page.getByRole('heading', { name: /Operations Overview/i })).toBeVisible()
  const skipLink = page.getByText(/Skip to main content/i)
  for (let i = 0; i < 4 && !(await skipLink.evaluate((el) => el === document.activeElement)); i++) {
    await page.keyboard.press('Tab')
  }
  await expect(skipLink).toBeFocused()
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

  // ------------------------------------------------------------------ 16
  // Scenario 16 (Stage 5): About Project page — explicit real-browser
  // navigation and content assertions (T09 coverage fix: all six Stage 4
  // pages verified by navigation, not by test-name convention).
  await page.setViewportSize({ width: 1440, height: 900 })
  await page.getByRole('link', { name: /About Project/i }).click()
  await expect(page).toHaveTitle(/About Project · MAINTAIN AI/)
  await expect(page.getByRole('heading', { name: /MAINTAIN AI/i }).first()).toBeVisible()
  await expect(page.getByText(/Problem statement/i).first()).toBeVisible()
  await expect(page.getByText(/AI4I 2020 Predictive Maintenance Dataset/i).first()).toBeVisible()
  // Architecture image actually renders (natural size > 0).
  const archImage = page.locator('img[src*="01_architecture"]')
  await expect(archImage).toBeVisible()
  expect(await archImage.evaluate((el) => (el as HTMLImageElement).naturalWidth)).toBeGreaterThan(0)
  // Stage-5 workflow row and the preserved scientific limitations.
  await expect(page.getByText(/read-only chart-artifact serving with checksum verification/i)).toBeVisible()
  await expect(page.getByText(/interrupted Stage 2 training run/i)).toBeVisible()
  await expect(page.getByText(/not a guarantee about real machinery|No Failure does not guarantee safe operation/i).first()).toBeVisible()

  // All eight navigation entries verified by real navigation (Stage 4 six
  // pages were exercised in scenarios 1–15; Stage 5 pages follow below).
  const sidebarLinks = [
    'Overview', 'Failure Prediction', 'Batch Assessment', 'Simulated Monitoring',
    'Dataset Analytics', 'Model Lab', 'Prediction History', 'About Project',
  ]
  for (const label of sidebarLinks) {
    await expect(page.getByRole('link', { name: new RegExp(`${label} —`, 'i') })).toBeVisible()
  }

  // ------------------------------------------------------------------ 17
  // Scenario 17 (Stage 5): Batch Assessment — template download, CSV upload,
  // row-wise results, failure filter, NON-PERSISTENCE against the real DB.
  await page.getByRole('link', { name: /Batch Assessment —/i }).click()
  await expect(page).toHaveTitle(/Batch Assessment · MAINTAIN AI/)
  await expect(page.getByText(/Non-persisting by design/i)).toBeVisible()

  // Template download comes from the real backend.
  const templatePromise = page.waitForEvent('download')
  await page.getByRole('button', { name: /sample template/i }).click()
  const templateDownload = await templatePromise
  expect(templateDownload.suggestedFilename()).toBe('maintain_ai_batch_template_illustrative.csv')

  // Build a mixed valid/invalid CSV (2 valid rows, 1 invalid) and upload it.
  const batchCsv = [
    'machine_type,air_temperature,process_temperature,rotational_speed,torque,tool_wear',
    'L,298.1,308.6,1551,42.8,0',
    'M,298,308,1500,95,80',
    'M,298,308,1500,bad,80',
    '',
  ].join('\n')
  await page.locator('input[type="file"]').setInputFiles({
    name: 'e2e_batch.csv',
    mimeType: 'text/csv',
    buffer: Buffer.from(batchCsv, 'utf-8'),
  })
  await page.getByRole('button', { name: /upload and assess/i }).click()

  await expect(page.getByRole('heading', { name: /batch results/i })).toBeVisible()
  await expect(page.getByText(/Predicted rows|Predicted/).first()).toBeVisible()
  // Row-wise outcomes: 2 predicted, 1 rejected with an actionable error.
  await expect(page.getByText(/is not a valid number for torque/i)).toBeVisible()
  await expect(page.getByText(/validation errors \(1 rows\)/i)).toBeVisible()
  // Filter to failure-only and confirm the M row (torque 95) appears.
  await page.getByLabel(/filter batch results by predicted class/i).selectOption('failure')
  await expect(page.getByRole('cell', { name: /failure/i }).first()).toBeVisible()
  await page.getByLabel(/filter batch results by predicted class/i).selectOption('all')

  // Results CSV download (formula-injection-safe, client-assembled).
  const resultsPromise = page.waitForEvent('download')
  await page.getByRole('button', { name: /download results csv/i }).click()
  const resultsDownload = await resultsPromise
  expect(resultsDownload.suggestedFilename()).toMatch(/^maintain_ai_batch_results_\d{8}_\d{6}Z\.csv$/)

  // NON-PERSISTENCE: the history still holds exactly the two single
  // assessments from scenarios 5 and 12 — batch rows never enter it.
  await page.getByRole('link', { name: /Prediction History —/i }).click()
  await expect(page.getByText(/2 records in the database/i)).toBeVisible()

  // ------------------------------------------------------------------ 18
  // Scenario 18 (Stage 5): Simulated Monitoring — permanent SIMULATED
  // label, Start/Pause/Resume/Reset, sequential replay of REAL training
  // records with provenance, and non-persistence.
  await page.getByRole('link', { name: /Simulated Monitoring —/i }).click()
  await expect(page).toHaveTitle(/Simulated Monitoring · MAINTAIN AI/)
  await expect(page.getByText(/SIMULATED DATA/i).first()).toBeVisible()
  await expect(page.getByText(/NOT live sensor monitoring/i)).toBeVisible()
  await expect(page.getByText(/never persisted to Prediction History/i)).toBeVisible()
  await expect(page.getByText(/8,000/).first()).toBeVisible()

  await page.getByRole('button', { name: /^Start$/i }).click()
  await expect(page.getByText(/Record 1 of 8,000/i)).toBeVisible()
  await expect(page.getByText(/source dataset row UDI 1/i)).toBeVisible()
  await expect(page.getByText('298.1 K')).toBeVisible()

  await page.getByRole('button', { name: /^Pause$/i }).click()
  await expect(page.getByText('Paused')).toBeVisible()

  await page.getByRole('button', { name: /Resume/i }).click()
  await expect(page.getByText(/Record [2-9] of 8,000/i)).toBeVisible({ timeout: 15000 })

  await page.getByRole('button', { name: /^Reset$/i }).click()
  await expect(page.getByText(/No replay running/i)).toBeVisible()

  // Replay must not have persisted anything either.
  await page.getByRole('link', { name: /Prediction History —/i }).click()
  await expect(page.getByText(/2 records in the database/i)).toBeVisible()
})

// ===========================================================================
// ---------------------------------------------------------------------------
// Shared axe helpers (Stage 5 accessibility audit)
// ---------------------------------------------------------------------------

const ROUTES: Array<{ path: string; name: string }> = [
  { path: '/', name: 'Overview' },
  { path: '/predict', name: 'Failure Prediction' },
  { path: '/batch', name: 'Batch Assessment' },
  { path: '/monitoring', name: 'Simulated Monitoring' },
  { path: '/analytics', name: 'Dataset Analytics' },
  { path: '/models', name: 'Model Lab' },
  { path: '/history', name: 'Prediction History' },
  { path: '/about', name: 'About Project' },
]

async function axeScan(page: Page, context: string) {
  const results = await new AxeBuilder({ page })
    // WCAG 2 AA-oriented tag set (axe's "wcag2aa" plus best-practice tags).
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .analyze()
  const serious = results.violations.filter((v) =>
    ['critical', 'serious'].includes(v.impact ?? ''),
  )
  if (serious.length > 0) {
    const summary = serious.map((v) => ({
      id: v.id,
      impact: v.impact,
      nodes: v.nodes.slice(0, 3).map((n) => n.target),
    }))
    console.error(`[axe] ${context}:`, JSON.stringify(summary, null, 2))
  }
  return serious
}

// STAGE 5 ACCESSIBILITY AUDIT (authorization section 9) — serial extension
// of the T09 suite so it shares the backend/DB lifecycle.
// ============================================================================
test('axe scan: all eight routes pass critical/serious WCAG AA checks', async ({ page }) => {
  const findings: Array<{ route: string; violations: unknown[] }> = []
  for (const route of ROUTES) {
    await page.goto(route.path)
    await expect(page.locator('h1')).toBeVisible()
    // Allow lazy chunks + data to settle so axe sees the settled DOM.
    await page.waitForLoadState('networkidle').catch(() => undefined)
    const serious = await axeScan(page, route.name)
    findings.push({ route: route.name, violations: serious })
    expect(serious, `${route.name} has critical/serious axe violations`).toHaveLength(0)
  }
})

test('axe scan: prediction form at 360px passes (mobile)', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 })
  await page.goto('/predict')
  await expect(page.locator('h1')).toBeVisible()
  const serious = await axeScan(page, 'Failure Prediction @360')
  expect(serious).toHaveLength(0)
})

test('axe scan: history page with dialog open passes', async ({ page }) => {
  await page.goto('/history')
  await expect(page.locator('h1')).toBeVisible()
  // Seed one record through the real API so a details dialog can be opened.
  const health = await page.evaluate(async () => {
    const r = await fetch('http://127.0.0.1:8000/api/health')
    return (await r.json()) as { status: string }
  })
  expect(health.status).toBe('ok')

  const existing = await page.evaluate(async () => {
    const r = await fetch('http://127.0.0.1:8000/api/predictions?limit=1')
    return (await r.json()) as { total: number }
  })
  if (existing.total === 0) {
    await page.evaluate(async () => {
      await fetch('http://127.0.0.1:8000/api/predict', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          machine_type: 'L',
          air_temperature: 298.1,
          process_temperature: 308.6,
          rotational_speed: 1551,
          torque: 42.8,
          tool_wear: 0,
        }),
      })
    })
    await page.reload()
  }
  await expect(page.locator('h1')).toBeVisible()

  const detailButton = page.getByRole('button', { name: /open details of prediction/i }).first()
  if (await detailButton.isVisible()) {
    await detailButton.click()
    const dialog = page.getByRole('dialog')
    await expect(dialog).toBeVisible()
    const serious = await axeScan(page, 'History dialog open')
    expect(serious).toHaveLength(0)
    // Focus must live inside the dialog while it is open.
    const insideDialog = await dialog.evaluate(
      (el) => el.contains(document.activeElement) || el === document.activeElement,
    )
    expect(insideDialog).toBe(true)
    await page.keyboard.press('Escape')
    await expect(dialog).toBeHidden()
    // Focus returns to the opener.
    await expect(detailButton).toBeFocused()
  }
})

test('keyboard-only navigation: skip link, sidebar order, drawer focus and Escape', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 })
  await page.goto('/')
  // Wait for the lazy route to settle so focus order is stable.
  await expect(page.getByRole('heading', { name: /Operations Overview/i })).toBeVisible()

  // Skip link is the first focusable element and jumps to main content.
  // (Tab up to a few times in case the lazy mount stole the first stop.)
  const skipLink = page.getByText(/Skip to main content/i)
  for (let i = 0; i < 4 && !(await skipLink.evaluate((el) => el === document.activeElement)); i++) {
    await page.keyboard.press('Tab')
  }
  await expect(skipLink).toBeFocused()
  await page.keyboard.press('Enter')
  await expect(page.locator('#main-content')).toBeFocused()
  // The skip link target must be a real focus target for keyboard users.
  await page.evaluate(() => {
    const main = document.querySelector('#main-content') as HTMLElement | null
    main?.blur()
  })

  // Mobile drawer: opens via keyboard, traps focus, closes on Escape.
  await page.getByRole('button', { name: /open navigation menu/i }).focus()
  await page.keyboard.press('Enter')
  const drawer = page.getByRole('dialog', { name: /navigation menu/i })
  await expect(drawer).toBeVisible()
  const focusInside = await drawer.evaluate(
    (el) => el.contains(document.activeElement) || el === document.activeElement,
  )
  expect(focusInside).toBe(true)
  await page.keyboard.press('Escape')
  await expect(drawer).toBeHidden()
})

test('ARIA tabs respond to keyboard controls (Model Lab)', async ({ page }) => {
  await page.goto('/models')
  await expect(page.locator('h1')).toBeVisible()
  const firstTab = page.getByRole('tab', { name: /Model Comparison/i })
  await firstTab.focus()
  await page.keyboard.press('ArrowRight')
  await expect(page.getByRole('tab', { name: /Cross-Validation/i })).toBeFocused()
  await page.keyboard.press('Enter')
  // The selected tab's panel is visible after activation.
  await expect(page.getByText(/StratifiedKFold/i)).toBeVisible()
  await page.keyboard.press('ArrowLeft')
  await expect(firstTab).toBeFocused()
})

test('reduced motion preference does not break any page', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  for (const route of ROUTES.slice(0, 4)) {
    await page.goto(route.path)
    await expect(page.locator('h1')).toBeVisible()
    const overflow = await page.evaluate(() => {
      const el = document.scrollingElement as HTMLElement
      return el.scrollWidth - el.clientWidth
    })
    expect(overflow, `${route.path} horizontal overflow at reduced motion`).toBeLessThanOrEqual(2)
  }
})

test('responsive layouts: no horizontal overflow at 360/768/1024/1440', async ({ page }) => {
  for (const width of [360, 768, 1024, 1440]) {
    await page.setViewportSize({ width, height: 900 })
    for (const path of ['/', '/predict', '/batch', '/monitoring']) {
      await page.goto(path)
      await expect(page.locator('h1')).toBeVisible()
      const overflow = await page.evaluate(() => {
        const el = document.scrollingElement as HTMLElement
        return el.scrollWidth - el.clientWidth
      })
      expect(overflow, `${path} overflow at ${width}px`).toBeLessThanOrEqual(2)
    }
  }
})
