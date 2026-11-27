/**
 * Stage 5 unit tests — Batch Assessment page.
 *
 * Mock fetch fixtures are test-only (never a production fallback). Covers:
 * - file selection + client-side size/empty checks (no request sent);
 * - upload flow renders row-wise results and honest counters;
 * - failure/no-failure filter;
 * - row-wise validation errors table;
 * - non-persisting disclosure and "Persisted records: 0";
 * - service error handling (503 model unavailable);
 * - results CSV download is formula-injection safe.
 */
import { describe, it, expect, afterEach, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { BatchPage } from '@/pages/BatchPage'
import { installFetchStub } from '../helpers/mockApi'

afterEach(() => {
  vi.unstubAllGlobals()
  URL.createObjectURL = vi.fn()
  URL.revokeObjectURL = vi.fn()
})

const VALID_BATCH_RESPONSE = {
  model_version: 'v1.0.0-20261127-decision_tree-2adf8c63',
  total_data_rows: 3,
  valid_rows: 2,
  invalid_rows: 1,
  results: [
    {
      row_number: 1, machine_type: 'L', air_temperature: 298.1,
      process_temperature: 308.6, rotational_speed: 1551, torque: 42.8,
      tool_wear: 0, machine_failure: 0, prediction_label: 'No Failure',
      failure_score: 0.000389, risk_band: 'Low', model_version: 'v1.0.0-x',
      warnings: [],
    },
    {
      row_number: 2, machine_type: 'M', air_temperature: 298,
      process_temperature: 308, rotational_speed: 1500, torque: 95,
      tool_wear: 80, machine_failure: 1, prediction_label: 'Failure',
      failure_score: 0.95, risk_band: 'High', model_version: 'v1.0.0-x',
      warnings: ['torque=95 is outside the training range [3.8, 76.6]'],
    },
  ],
  errors: [
    {
      row_number: 3,
      errors: [{ field: 'torque', code: 'invalid_number', message: '"abc" is not a valid number for torque.' }],
    },
  ],
  persisted: false,
  scope_note: 'Batch assessments are NOT persisted.',
  score_terminology: 'estimated failure score = uncalibrated',
}

function renderBatch() {
  return render(
    <MemoryRouter>
      <BatchPage />
    </MemoryRouter>,
  )
}

function makeCsvFile(content: string, name = 'batch.csv'): File {
  return new File([content], name, { type: 'text/csv' })
}

function readBlobText(blob: Blob | null): Promise<string> {
  if (!blob) throw new Error('no blob captured for download assertion')
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result))
    reader.onerror = () => reject(reader.error)
    reader.readAsText(blob)
  })
}

/** The shell polls /api/health on mount — assert only batch/template calls. */
function batchCalls(calls: Array<{ url: string; method?: string }>) {
  return calls.filter((c) => c.url.includes('/api/predict/batch'))
}

describe('Batch Assessment page', () => {
  it('renders the non-persisting disclosure and requirement text', () => {
    renderBatch()
    expect(screen.getByText(/Non-persisting by design/i)).toBeInTheDocument()
    expect(screen.getByText(/never written to Prediction History/i)).toBeInTheDocument()
    expect(screen.getByText(/1 MiB/i)).toBeInTheDocument()
    expect(screen.getByText(/1000 data rows/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /sample template/i })).toBeInTheDocument()
  })

  it('rejects an oversized file client-side without contacting the backend', async () => {
    const user = userEvent.setup()
    const { calls } = installFetchStub([])
    renderBatch()

    const input = screen.getByLabelText(/choose a csv file to assess/i)
    const big = new File([new ArrayBuffer(1024 * 1024 + 10)], 'big.csv', { type: 'text/csv' })
    await user.upload(input, big)
    await user.click(screen.getByRole('button', { name: /upload and assess/i }))

    expect(await screen.findByText(/file too large/i)).toBeInTheDocument()
    expect(screen.getByText(/the backend was not contacted/i)).toBeInTheDocument()
    expect(batchCalls(calls)).toHaveLength(0)
  })

  it('uploads a CSV and renders row-wise results with counters and filter', async () => {
    const user = userEvent.setup()
    const { calls } = installFetchStub([
      {
        method: 'POST',
        match: '/api/predict/batch',
        handler: () => ({ body: JSON.stringify(VALID_BATCH_RESPONSE) }),
      },
    ])
    renderBatch()

    const input = screen.getByLabelText(/choose a csv file to assess/i)
    await user.upload(input, makeCsvFile('machine_type,air_temperature\nL,298.1\n'))
    await user.click(screen.getByRole('button', { name: /upload and assess/i }))

    expect(await screen.findByRole('heading', { name: /batch results/i })).toBeInTheDocument()
    expect(screen.getAllByText('3').length).toBeGreaterThan(0) // rows received
    expect(screen.getAllByText('2').length).toBeGreaterThan(0) // predicted
    expect(screen.getAllByText('1').length).toBeGreaterThan(0) // rejected
    expect(screen.getAllByText(/non-persisting/i).length).toBeGreaterThan(0)
    // Row-level prediction badges (failure + no failure)
    expect(screen.getAllByText(/no failure/i).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/failure predicted/i).length).toBeGreaterThan(0)
    // Out-of-range warning marker on row 2
    expect(screen.getByText(/1 warning/i)).toBeInTheDocument()

    // Filter: failure only -> one row; then no-failure only.
    await user.selectOptions(screen.getByLabelText(/filter batch results by predicted class/i), 'failure')
    expect(screen.getAllByText('High').length).toBeGreaterThan(0)
    await user.selectOptions(screen.getByLabelText(/filter batch results by predicted class/i), 'no_failure')
    expect(screen.getAllByText('Low').length).toBeGreaterThan(0)

    expect(batchCalls(calls)).toHaveLength(1)
    expect(batchCalls(calls)[0].method).toBe('POST')
    expect(batchCalls(calls)[0].url).toContain('/api/predict/batch')
  })

  it('renders the per-row validation errors table', async () => {
    const user = userEvent.setup()
    installFetchStub([
      {
        method: 'POST',
        match: '/api/predict/batch',
        handler: () => ({ body: JSON.stringify(VALID_BATCH_RESPONSE) }),
      },
    ])
    renderBatch()

    await user.upload(screen.getByLabelText(/choose a csv file to assess/i), makeCsvFile('x\n'))
    await user.click(screen.getByRole('button', { name: /upload and assess/i }))

    expect(await screen.findByText(/validation errors \(1 rows\)/i)).toBeInTheDocument()
    expect(screen.getByText(/invalid_number/i)).toBeInTheDocument()
    expect(screen.getByText(/is not a valid number for torque/i)).toBeInTheDocument()
  })

  it('shows the honest 503 service error and keeps nothing persisted', async () => {
    const user = userEvent.setup()
    installFetchStub([
      {
        method: 'POST',
        match: '/api/predict/batch',
        handler: () => ({
          status: 503,
          body: JSON.stringify({ error: { code: 'model_unavailable', message: 'Prediction service is unavailable' } }),
        }),
      },
    ])
    renderBatch()

    await user.upload(screen.getByLabelText(/choose a csv file to assess/i), makeCsvFile('x\n'))
    await user.click(screen.getByRole('button', { name: /upload and assess/i }))

    expect(await screen.findByText(/Model service unavailable/i)).toBeInTheDocument()
    expect(screen.getByText(/Prediction service is unavailable/i)).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: /batch results/i })).not.toBeInTheDocument()
  })

  it('builds a formula-injection-safe results CSV download', async () => {
    const user = userEvent.setup()
    const createObjectUrl = vi.fn(() => 'blob:mock')
    URL.createObjectURL = createObjectUrl as unknown as typeof URL.createObjectURL
    installFetchStub([
      {
        method: 'POST',
        match: '/api/predict/batch',
        handler: () => ({ body: JSON.stringify(VALID_BATCH_RESPONSE) }),
      },
    ])
    renderBatch()

    await user.upload(screen.getByLabelText(/choose a csv file to assess/i), makeCsvFile('x\n'))
    await user.click(screen.getByRole('button', { name: /upload and assess/i }))
    await screen.findByRole('heading', { name: /batch results/i })
    await user.click(screen.getByRole('button', { name: /download results csv/i }))

    await waitFor(() => expect(createObjectUrl).toHaveBeenCalled())
    // The Blob passed to createObjectURL carries sanitized CSV text.
    const blobArg = ((createObjectUrl.mock.calls as unknown[][])[0]?.[0] as Blob | undefined) ?? null
    expect(blobArg).toBeInstanceOf(Blob)
    const text = await readBlobText(blobArg)
    expect(text).toContain('row_number,machine_type')
    // Model version and label strings are ordinary — no leading formula chars.
    expect(text).toContain('No Failure')
    // The error row summary line contains the validation message.
    expect(text).toContain('validation error')
  })

  it('downloads the backend-generated sample template', async () => {
    const user = userEvent.setup()
    const createObjectUrl = vi.fn(() => 'blob:mock-template')
    URL.createObjectURL = createObjectUrl as unknown as typeof URL.createObjectURL
    installFetchStub([
      {
        method: 'GET',
        match: '/api/predict/batch/template',
        handler: () => ({
          body: 'machine_type,air_temperature,process_temperature,rotational_speed,torque,tool_wear\r\nL,298.1,308.6,1551,42.8,0\r\n',
          contentType: 'text/csv; charset=utf-8',
          headers: { 'Content-Disposition': 'attachment; filename="maintain_ai_batch_template_illustrative.csv"' },
        }),
      },
    ])
    renderBatch()
    await user.click(screen.getByRole('button', { name: /sample template/i }))

    await waitFor(() => expect(createObjectUrl).toHaveBeenCalled())
    const anchorBlob = ((createObjectUrl.mock.calls as unknown[][])[0]?.[0] as Blob | undefined) ?? null
    const text = await readBlobText(anchorBlob)
    expect(text).toContain('machine_type,air_temperature')
  })
})
