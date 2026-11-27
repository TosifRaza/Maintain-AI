import { describe, it, expect, beforeEach, afterEach } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { HistoryPage } from '@/pages/HistoryPage'
import { installFetchStub, loadFixture } from '../helpers/mockApi'
import type { PredictionsPage } from '@/types/api'

function renderHistory() {
  return render(
    <MemoryRouter initialEntries={['/history']}>
      <HistoryPage />
    </MemoryRouter>,
  )
}

function makePage(total: number, offset: number, limit: number, startId = 1): string {
  const items = Array.from({ length: Math.min(limit, Math.max(0, total - offset)) }, (_, i) => ({
    id: startId + offset + i,
    created_at: '2026-11-27T10:39:17.897934+00:00',
    machine_type: i % 2 === 0 ? 'L' : 'H',
    air_temperature: 298.1,
    process_temperature: 308.6,
    rotational_speed: 1551,
    torque: 42.8,
    tool_wear: i,
    machine_failure: i % 3 === 0 ? 1 : 0,
    failure_score: 0.000389 + i / 1000,
    risk_band: 'Low',
    model_version: 'v1.0.0-20261127-decision_tree-2adf8c63',
    recommendation: 'Recommended action: continue the routine inspection and monitoring schedule.',
    warnings: [],
  }))
  return JSON.stringify({ items, total, limit, offset, ordering: 'created_at DESC, id DESC (newest first, id tie-breaker)' })
}

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn())
})
afterEach(() => {
  vi.unstubAllGlobals()
})

describe('Prediction History page', () => {
  it('shows the empty state when the database has no predictions', async () => {
    installFetchStub([
      { method: 'GET', match: '/api/predictions', handler: ({ url }) => ({ body: url.includes('/export') ? loadFixture('predictions_export.live.csv') : JSON.stringify({ items: [], total: 0, limit: 20, offset: 0, ordering: 'x' }) }) },
    ])
    renderHistory()
    expect(await screen.findByText(/No predictions yet/i)).toBeInTheDocument()
    expect(screen.getByText(/stored in the backend database/i)).toBeInTheDocument()
  })

  it('renders records with pagination from the live fixture', async () => {
    installFetchStub([
      { method: 'GET', match: '/api/predictions', handler: () => ({ body: loadFixture('predictions_list.live.json') }) },
    ])
    renderHistory()
    expect(await screen.findByText(/1 record in the database/i)).toBeInTheDocument()
    expect(screen.getByText('0.000389')).toBeInTheDocument()
    expect(screen.getByText('No failure')).toBeInTheDocument()
    expect(screen.getByText(/Page 1 of 1/i)).toBeInTheDocument()
  })

  it('paginates with backend limit/offset and shows page position', async () => {
    const { calls } = installFetchStub([
      { method: 'GET', match: '/api/predictions', handler: ({ url }) => {
        const limit = Number(/limit=(\d+)/.exec(url)?.[1] ?? 20)
        const offset = Number(/offset=(\d+)/.exec(url)?.[1] ?? 0)
        return { body: makePage(45, offset, limit) }
      } },
    ])
    const user = userEvent.setup()
    renderHistory()

    await screen.findByText(/45 records in the database/i)
    expect(await screen.findByText(/Page 1 of 3/i)).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /go to next page/i }))
    await screen.findByText(/Page 2 of 3/i)
    expect(calls.filter((c) => c.url.includes('offset=20')).length).toBeGreaterThan(0)

    await user.click(screen.getByRole('button', { name: /go to last page/i }))
    await screen.findByText(/Page 3 of 3/i)
  })

  it('sends the machine_failure filter to the backend when filtering', async () => {
    const { calls } = installFetchStub([
      { method: 'GET', match: '/api/predictions', handler: () => ({ body: makePage(5, 0, 20) }) },
    ])
    const user = userEvent.setup()
    renderHistory()
    await screen.findByRole('table')

    await user.selectOptions(screen.getByLabelText(/prediction class/i), 'failure')
    await screen.findByRole('table')
    const filtered = calls.filter((c) => c.url.includes('machine_failure=1'))
    expect(filtered.length).toBeGreaterThan(0)
  })

  it('exports CSV from the backend endpoint and reports success', async () => {
    const { calls } = installFetchStub([
      {
        method: 'GET',
        match: '/api/predictions/export',
        handler: () => ({
          body: loadFixture('predictions_export.live.csv'),
          contentType: 'text/csv; charset=utf-8',
          headers: { 'Content-Disposition': 'attachment; filename="predictions_export_20261127_103917Z.csv"' },
        }),
      },
      { method: 'GET', match: '/api/predictions', handler: () => ({ body: makePage(3, 0, 20) }) },
    ])
    const user = userEvent.setup()
    renderHistory()
    await screen.findByRole('table')

    await user.click(screen.getByRole('button', { name: /export csv/i }))
    expect(await screen.findByText(/Exported "predictions_export_20261127_103917Z.csv" from the backend/i)).toBeInTheDocument()
    expect(calls.filter((c) => c.url.includes('/api/predictions/export'))).toHaveLength(1)
  })

  it('reports export failures honestly', async () => {
    installFetchStub([
      { method: 'GET', match: '/api/predictions/export', handler: () => ({ status: 503, body: JSON.stringify({ error: { code: 'persistence_error', message: 'Database unavailable.' } }) }) },
      { method: 'GET', match: '/api/predictions', handler: () => ({ body: makePage(3, 0, 20) }) },
    ])
    const user = userEvent.setup()
    renderHistory()
    await screen.findByRole('table')
    await user.click(screen.getByRole('button', { name: /export csv/i }))
    expect(await screen.findByText(/CSV export failed/i)).toBeInTheDocument()
  })

  it('opens an accessible details dialog with warnings and recommendation', async () => {
    installFetchStub([
      { method: 'GET', match: '/api/predictions', handler: () => ({ body: loadFixture('predictions_list.live.json') }) },
    ])
    const user = userEvent.setup()
    renderHistory()
    await screen.findByRole('table')

    await user.click(screen.getByRole('button', { name: /open details of prediction 1/i }))
    const dialog = await screen.findByRole('dialog', { name: /Prediction #1/i })
    expect(within(dialog).getAllByText(/uncalibrated/i).length).toBeGreaterThan(0)
    expect(within(dialog).getByText(/routine inspection/i)).toBeInTheDocument()
    expect(within(dialog).getByText(/No Failure does not guarantee safe operation/i)).toBeInTheDocument()

    await user.click(within(dialog).getByRole('button', { name: /close details/i }))
    expect(screen.queryByRole('dialog', { name: /Prediction #1/i })).not.toBeInTheDocument()
  })

  it('labels page-only search clearly and filters the loaded page', async () => {
    installFetchStub([
      { method: 'GET', match: '/api/predictions', handler: () => ({ body: makePage(4, 0, 20) }) },
    ])
    const user = userEvent.setup()
    renderHistory()
    await screen.findByRole('table')

    // The dataset in makePage() has failures at indices 0 and 3; searching
    // the class words narrows the loaded page from 4 to 2 rows.
    await user.type(screen.getByLabelText(/search this page/i), 'no failure')
    expect(await screen.findByText(/Client-side search active on the loaded page only/i)).toBeInTheDocument()
    expect(screen.getByText(/showing 2 of 4 rows on this page/i)).toBeInTheDocument()
  })

  it('shows an error state when the backend is unreachable', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => { throw new TypeError('Failed to fetch') }))
    renderHistory()
    expect(await screen.findByText(/History unavailable/i)).toBeInTheDocument()
    expect(screen.getByText(/backend is not reachable/i)).toBeInTheDocument()
  })
})

describe('History page type contract', () => {
  it('fixture records satisfy the PredictionsPage contract shape', () => {
    const page = JSON.parse(loadFixture('predictions_list.live.json')) as PredictionsPage
    expect(page.total).toBe(1)
    expect(page.items[0].machine_type).toBe('L')
    expect(page.ordering).toContain('newest first')
  })
})
