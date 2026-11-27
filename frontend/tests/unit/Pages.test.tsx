import { describe, it, expect, beforeEach, afterEach } from 'vitest'
import { render, screen } from '@testing-library/react'
import { MemoryRouter, Routes, Route } from 'react-router-dom'
import { OverviewPage } from '@/pages/OverviewPage'
import { AnalyticsPage } from '@/pages/AnalyticsPage'
import { NotFoundPage } from '@/pages/NotFoundPage'
import App from '@/App'
import { installFetchStub, loadFixture } from '../helpers/mockApi'

function stubAll() {
  return installFetchStub([
    { method: 'GET', match: '/api/data/summary', handler: () => ({ body: loadFixture('data_summary.live.json') }) },
    { method: 'GET', match: '/api/model/metrics', handler: () => ({ body: loadFixture('model_metrics.live.json') }) },
    { method: 'GET', match: '/api/predictions/export', handler: () => ({ body: loadFixture('predictions_export.live.csv'), contentType: 'text/csv' }) },
    { method: 'GET', match: '/api/predictions', handler: () => ({ body: JSON.stringify({ items: [], total: 0, limit: 20, offset: 0, ordering: 'x' }) }) },
    { method: 'GET', match: '/api/health', handler: () => ({ body: JSON.stringify({ status: 'ok', model_loaded: true, model_version: 'v1.0.0-20261127-decision_tree-2adf8c63', model_error: null, database: 'ready', app: 'x', api_version: '1.0.0' }) }) },
  ])
}

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn())
})
afterEach(() => {
  vi.unstubAllGlobals()
})

describe('Overview dashboard', () => {
  it('renders KPI values from the actual API artifacts with scope labels', async () => {
    stubAll()
    render(
      <MemoryRouter>
        <OverviewPage />
      </MemoryRouter>,
    )

    expect(await screen.findByText('10,000')).toBeInTheDocument()
    expect(screen.getByText('339')).toBeInTheDocument()
    expect(screen.getAllByText(/3\.39% of all rows/).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/Decision Tree/i).length).toBeGreaterThan(0)
    expect(screen.getByText('0.9860')).toBeInTheDocument()
    expect(screen.getByText('0.7353')).toBeInTheDocument()

    // Benchmark vs user predictions distinction
    expect(screen.getByText(/Historical benchmark metrics/i)).toBeInTheDocument()
    expect(screen.getByText(/Stored Stage 1\/2 artifacts — not live measurements/i)).toBeInTheDocument()
    expect(screen.getByText(/Recent saved assessments/i)).toBeInTheDocument()
  })

  it('shows an empty state linking to the prediction page when no assessments exist', async () => {
    stubAll()
    render(
      <MemoryRouter>
        <OverviewPage />
      </MemoryRouter>,
    )
    expect(await screen.findByText(/No assessments yet/i)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /run first assessment/i })).toBeInTheDocument()
  })

  it('renders chart cards with scope captions', async () => {
    stubAll()
    render(
      <MemoryRouter>
        <OverviewPage />
      </MemoryRouter>,
    )
    expect(await screen.findByText(/Failure vs no-failure composition/i)).toBeInTheDocument()
    expect(screen.getByText(/Tuned cross-validation F1-score by model/i)).toBeInTheDocument()
    expect(screen.getByText(/Failure frequency by machine type/i)).toBeInTheDocument()
    expect(screen.getAllByText(/Full dataset integrity statistics/i).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/Training partition exploratory analysis/i).length).toBeGreaterThan(0)
  })
})

describe('Dataset Analytics page', () => {
  it('renders dataset overview with citation, integrity and split information', async () => {
    stubAll()
    render(
      <MemoryRouter>
        <AnalyticsPage />
      </MemoryRouter>,
    )

    expect((await screen.findAllByText(/AI4I 2020 Predictive Maintenance Dataset/i)).length).toBeGreaterThan(0)
    expect(screen.getByText(/CC BY 4\.0/)).toBeInTheDocument()
    expect(screen.getByText(/dc6630cd/)).toBeInTheDocument()
    expect(screen.getAllByText('10,000').length).toBeGreaterThan(0)
    expect(screen.getByText(/Deterministic split/i)).toBeInTheDocument()
    expect(screen.getByText(/8,000 \/ 2,000/)).toBeInTheDocument()
  })

  it('renders the correlation heatmap with feature labels', async () => {
    stubAll()
    render(
      <MemoryRouter>
        <AnalyticsPage />
      </MemoryRouter>,
    )
    expect(await screen.findByText(/Pearson correlation heatmap/i)).toBeInTheDocument()
    expect(screen.getAllByText('Torque').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Failure').length).toBeGreaterThan(0)
    expect(screen.getAllByText('-0.87').length).toBeGreaterThan(0) // torque vs speed
  })

  it('documents the Stage 5 chart-artifact service honestly', async () => {
    stubAll()
    render(
      <MemoryRouter>
        <AnalyticsPage />
      </MemoryRouter>,
    )
    expect(await screen.findByText(/Verified chart artifacts served over HTTP/i)).toBeInTheDocument()
    expect(screen.getByText(/strict filename allowlist and SHA-256 integrity verification/i)).toBeInTheDocument()
    expect(screen.getByText(/no histogram bin or data point is invented/i)).toBeInTheDocument()
  })
})

describe('Routing and navigation', () => {
  it('renders the eight routes plus an honest 404', async () => {
    stubAll()
    render(<App />)
    // Overview is the initial route; check the shell
    expect(await screen.findByRole('heading', { name: /Operations Overview/i })).toBeInTheDocument()

    for (const item of ['Overview', 'Failure Prediction', 'Batch Assessment', 'Simulated Monitoring', 'Dataset Analytics', 'Model Lab', 'Prediction History', 'About Project']) {
      expect(screen.getAllByRole('link', { name: new RegExp(item, 'i') }).length).toBeGreaterThan(0)
    }
  })

  it('shows a helpful not-found page for unknown routes', () => {
    render(
      <MemoryRouter initialEntries={['/does-not-exist']}>
        <Routes>
          <Route path="*" element={<NotFoundPage />} />
        </Routes>
      </MemoryRouter>,
    )
    expect(screen.getByText(/This page does not exist/i)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /back to overview/i })).toBeInTheDocument()
  })

  it('every page sets a meaningful document title', async () => {
    stubAll()
    render(
      <MemoryRouter initialEntries={['/analytics']}>
        <Routes>
          <Route path="/analytics" element={<AnalyticsPage />} />
        </Routes>
      </MemoryRouter>,
    )
    await screen.findByText(/Dataset overview/i)
    expect(document.title).toBe('Dataset Analytics · MAINTAIN AI')
  })
})

describe('Accessibility-focused checks', () => {
  it('provides a skip link and accessible chart summaries', async () => {
    stubAll()
    render(
      <MemoryRouter>
        <OverviewPage />
      </MemoryRouter>,
    )
    await screen.findByText(/Historical benchmark metrics/i)
    expect(screen.getByText(/Skip to main content/i)).toBeInTheDocument()
    // Charts expose sr-only figure captions
    const figures = document.querySelectorAll('figcaption.sr-only')
    expect(figures.length).toBeGreaterThan(0)
    expect(figures[0].textContent).toMatch(/donut chart|bar chart/i)
  })

  it('navigation landmarks exist (main, nav, h1)', async () => {
    stubAll()
    render(
      <MemoryRouter>
        <OverviewPage />
      </MemoryRouter>,
    )
    await screen.findByRole('heading', { name: /Operations Overview/i })
    expect(screen.getByRole('main')).toBeInTheDocument()
    expect(screen.getByRole('navigation', { name: /main navigation/i })).toBeInTheDocument()
    expect(screen.getByRole('heading', { level: 1 })).toBeInTheDocument()
  })
})
