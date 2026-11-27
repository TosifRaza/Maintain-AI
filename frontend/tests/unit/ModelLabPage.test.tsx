import { describe, it, expect, beforeEach, afterEach } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { ModelLabPage } from '@/pages/ModelLabPage'
import { installFetchStub, loadFixture } from '../helpers/mockApi'

function renderModels() {
  return render(
    <MemoryRouter initialEntries={['/models']}>
      <ModelLabPage />
    </MemoryRouter>,
  )
}

function stubMetrics(handler?: () => { status?: number; body: string }) {
  return installFetchStub([
    { method: 'GET', match: '/api/model/metrics', handler: handler ?? (() => ({ body: loadFixture('model_metrics.live.json') })) },
    { method: 'GET', match: '/api/health', handler: () => ({ body: JSON.stringify({ status: 'ok', model_loaded: true, model_version: 'v1', model_error: null, database: 'ready', app: 'x', api_version: '1.0.0' }) }) },
  ])
}

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn())
})
afterEach(() => {
  vi.unstubAllGlobals()
})

describe('Model Lab page', () => {
  it('renders the locked selection banner with actual selection evidence', async () => {
    stubMetrics()
    renderModels()
    expect(await screen.findByText(/Selected model: Decision Tree/i)).toBeInTheDocument()
    expect(screen.getByText(/Locked before test access/i)).toBeInTheDocument()
    expect(screen.getByText(/F1 gap 0\.0767/i)).toBeInTheDocument()
    expect(screen.getByText(/training cross-validation only/i)).toBeInTheDocument()
  })

  it('compares all four models with baseline and tuned CV columns', async () => {
    stubMetrics()
    renderModels()
    await screen.findByRole('table')

    const table = screen.getByRole('table')
    for (const name of [/Dummy \(majority class\)/i, /Logistic Regression/i, /Decision Tree/i, /Random Forest/i]) {
      // match leaf cells (ancestors also match by textContent)
      expect(within(table).getAllByText(name).length).toBeGreaterThan(0)
    }
    // Actual recorded values from the fixture
    expect(screen.getAllByText(/0\.7271 ± 0\.0442/).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/0\.3146 ± 0\.0426/).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/0\.6504 ± 0\.0352/).length).toBeGreaterThan(0)
    expect(screen.getByText(/0\.0000 ± 0\.0000/)).toBeInTheDocument()
    expect(screen.getAllByText(/reference baseline/i).length).toBeGreaterThan(0)
    expect(screen.getAllByText('Selected').length).toBeGreaterThan(0)
  })

  it('states the final evaluation scope discipline', async () => {
    stubMetrics()
    renderModels()
    expect(
      await screen.findByText(
        /Metrics characterize the synthetic AI4I 2020 benchmark/i,
      ),
    ).toBeInTheDocument()
    expect(screen.getByText(/a single missed failure moves recall by about 1\.47 percentage points/i)).toBeInTheDocument()
  })

  it('shows per-fold scores in the Cross-Validation tab (5 folds × 6 metrics)', async () => {
    const user = userEvent.setup()
    stubMetrics()
    renderModels()
    await user.click(await screen.findByRole('tab', { name: /Cross-Validation/i }))

    expect(screen.getByText(/StratifiedKFold/i)).toBeInTheDocument()
    expect(screen.getByText(/the same five folds are shared/i)).toBeInTheDocument()
    expect(screen.getAllByText(/Fold 1/).length).toBeGreaterThan(0)
    expect(screen.getAllByText('Fold 5').length).toBeGreaterThan(0)
    expect(screen.getAllByText(/Mean ± std/).length).toBeGreaterThan(0)
    // OOF section
    expect(screen.getByText(/Pooled out-of-fold \(OOF\) evidence/i)).toBeInTheDocument()
    expect(screen.getByText(/predicted exactly once/i)).toBeInTheDocument()
  })

  it('lists approved grids and best params in the Tuning tab', async () => {
    const user = userEvent.setup()
    stubMetrics()
    renderModels()
    await user.click(await screen.findByRole('tab', { name: /Hyperparameter Tuning/i }))

    expect(screen.getAllByText(/classifier__max_depth/).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/120 fits/).length).toBeGreaterThan(0)
    expect(screen.getByText(/30 fits/)).toBeInTheDocument()
    expect(screen.getAllByText(/^10$/).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/model-selection estimates/i).length).toBeGreaterThan(0)
  })

  it('final evaluation shows held-out metrics + confusion matrix with correct axes', async () => {
    const user = userEvent.setup()
    stubMetrics()
    renderModels()
    await user.click(await screen.findByRole('tab', { name: /Final Evaluation/i }))

    expect(screen.getAllByText(/0\.9860/).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/0\.7353/).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/0\.7813/).length).toBeGreaterThan(0)

    // The confusion matrix is lazy-loaded (Stage 5 code splitting) — wait
    // for the Suspense chunk to resolve before asserting axes and counts.
    await screen.findByText(/Predicted: No failure/i)
    const confusion = screen.getAllByText('Confusion matrix')[0]
    expect(confusion).toBeInTheDocument()
    expect(screen.getAllByText(/Predicted: No failure/i).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/Predicted: Failure/i).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/Actual: No failure/i).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/Actual: Failure/i).length).toBeGreaterThan(0)
    expect(screen.getAllByText('1,922').length).toBeGreaterThan(0) // TN
    expect(screen.getAllByText('50').length).toBeGreaterThan(0) // TP
    expect(screen.getAllByText(/^18$/).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/missed failure/i).length).toBeGreaterThan(0)

    // ROC/PR come from the verified Stage 2 artifacts (Stage 5 enhancement),
    // never re-computed in the browser from scalar metrics.
    expect(screen.getByText(/ROC and precision-recall curves/i)).toBeInTheDocument()
    expect(screen.getByText(/VERIFIED Stage 2 artifacts/i)).toBeInTheDocument()
    expect(screen.getAllByText(/ROC curves/i).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/Precision-Recall curves/i).length).toBeGreaterThan(0)
  })

  it('final evaluation tab states losing models were never tested on held-out data', async () => {
    const user = userEvent.setup()
    stubMetrics()
    renderModels()
    await user.click(await screen.findByRole('tab', { name: /Final Evaluation/i }))
    // The scope alert (losing models never evaluated) plus the Stage 5
    // artifact captions both mention the word "never" — assert at least one.
    expect(screen.getAllByText(/never/i).length).toBeGreaterThan(0)
    expect(screen.getByText(/keeps the test estimate honest/i)).toBeInTheDocument()
  })

  it('feature importance tab renders global importance with the not-local caveat', async () => {
    const user = userEvent.setup()
    stubMetrics()
    renderModels()
    await user.click(await screen.findByRole('tab', { name: /Feature Importance/i }))

    expect(screen.getByText(/Global permutation importance \(F1\)/i)).toBeInTheDocument()
    expect(screen.getByText(/permutation_importance on the full pipeline/i)).toBeInTheDocument()
    expect(screen.getByText(/Global, not local/i)).toBeInTheDocument()
    expect(screen.getByText(/not explanations of individual predictions/i)).toBeInTheDocument()
  })

  it('shows an honest error state on 503 metrics unavailability', async () => {
    stubMetrics(() => ({
      status: 503,
      body: JSON.stringify({ error: { code: 'metrics_version_mismatch', message: 'Stored metrics describe a different model version than the active one.' } }),
    }))
    renderModels()
    expect(await screen.findByText(/Model evaluation evidence unavailable/i)).toBeInTheDocument()
    expect(screen.getByText(/HTTP 503/)).toBeInTheDocument()
  })
})
