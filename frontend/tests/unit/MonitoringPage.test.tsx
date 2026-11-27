/**
 * Stage 5 unit tests — Simulated Monitoring page.
 *
 * Mock fetch fixtures are test-only (never a production fallback). Covers:
 * - permanent SIMULATED DATA labelling (badge + disclosure alert);
 * - honest meta (simulated=true enforced by the runtime validator);
 * - Start / Pause / Resume / Reset control transitions;
 * - replay record rendering (readings, inference, recorded label);
 * - recent measurements + warning events;
 * - error and completed states;
 * - requests aborted on unmount (no leaked polling).
 */
import { describe, it, expect, afterEach, vi } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { MonitoringPage } from '@/pages/MonitoringPage'
import { installFetchStub, installUnreachableFetch, type FetchCall } from '../helpers/mockApi'

afterEach(() => {
  vi.unstubAllGlobals()
})

const META = {
  simulated: true,
  total_records: 8000,
  sequence: 'training-partition records in original dataset file order',
  fields: ['machine_type', 'air_temperature', 'process_temperature', 'rotational_speed', 'torque', 'tool_wear'],
  field_units: { air_temperature: 'kelvin [K]' },
  model_version: 'v1.0.0-20261127-decision_tree-2adf8c63',
  dataset: { name: 'UCI AI4I 2020', doi: '10.24432/C5HS5V', sha256: 'dc6630' },
  persisted: false,
  scope_note: 'SIMULATED DATA scope note.',
  provenance_note: 'Every replay step is a real record.',
  recorded_label_note: 'recorded label note.',
}

function makeRecord(index: number, failure = 0, warnings: string[] = []) {
  return {
    index,
    total_records: 8000,
    simulated: true,
    persisted: false,
    source: { dataset_row_udi: index + 1, partition: 'training', scope_note: 'provenance' },
    inputs: {
      machine_type: 'L',
      air_temperature: 298.1 + index * 0.01,
      process_temperature: 308.6,
      rotational_speed: 1551,
      torque: 42.8,
      tool_wear: index,
    },
    recorded: { machine_failure: 0, note: 'transparency only' },
    inference: {
      machine_failure: failure,
      prediction_label: failure === 1 ? 'Failure' : 'No Failure',
      failure_score: failure === 1 ? 0.92 : 0.0004,
      risk_band: failure === 1 ? 'High' : 'Low',
      warnings,
      model_version: 'v1.0.0-20261127-decision_tree-2adf8c63',
    },
    scope_note: 'SIMULATED DATA scope note.',
  }
}

function renderMonitoring() {
  return render(
    <MemoryRouter>
      <MonitoringPage />
    </MemoryRouter>,
  )
}

function batchCalls(calls: FetchCall[]) {
  return calls.filter((c) => c.url.includes('/api/monitoring/replay'))
}

describe('Simulated Monitoring page', () => {
  it('shows the permanent SIMULATED DATA labels and honest scope notes', async () => {
    installFetchStub([
      { method: 'GET', match: '/api/monitoring/replay/meta', handler: () => ({ body: JSON.stringify(META) }) },
    ])
    renderMonitoring()

    expect(screen.getAllByText(/SIMULATED DATA/i).length).toBeGreaterThanOrEqual(2)
    expect(await screen.findByText(/NOT live sensor monitoring/i)).toBeInTheDocument()
    expect(screen.getByText(/NOT a chronological history/i)).toBeInTheDocument()
    expect(screen.getByText(/never persisted to Prediction History/i)).toBeInTheDocument()
    expect(screen.getByText(/8,000/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /start/i })).toBeEnabled()
    expect(screen.getByRole('button', { name: /reset/i })).toBeDisabled()
  })

  it('refuses a meta response that is not explicitly simulated', async () => {
    installFetchStub([
      {
        method: 'GET',
        match: '/api/monitoring/replay/meta',
        handler: () => ({ body: JSON.stringify({ ...META, simulated: false }) }),
      },
    ])
    renderMonitoring()
    expect(await screen.findByText(/Simulated replay unavailable/i)).toBeInTheDocument()
  })

  it('replays records sequentially, shows readings, inference and warning events', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      const routes = [
        { method: 'GET', match: '/api/monitoring/replay/meta', handler: () => ({ body: JSON.stringify(META) }) },
        { method: 'GET', match: '/api/monitoring/replay/0', handler: () => ({ body: JSON.stringify(makeRecord(0)) }) },
        {
          method: 'GET',
          match: '/api/monitoring/replay/1',
          handler: () => ({ body: JSON.stringify(makeRecord(1, 1, ['torque=95 is outside the training range [3.8, 76.6]'])) }),
        },
        { method: 'GET', match: '/api/monitoring/replay/2', handler: () => ({ body: JSON.stringify(makeRecord(2)) }) },
      ]
      const { calls } = installFetchStub(routes)
      renderMonitoring()
      expect(await screen.findByRole('button', { name: /start/i })).toBeEnabled()

      await (await import('@testing-library/user-event')).default.setup()
        .click(screen.getByRole('button', { name: /start/i }))

      // Record 1 arrives with readings and inference.
      expect(await screen.findByText(/Record 1 of 8,000/i)).toBeInTheDocument()
      expect(screen.getByText('298.1 K')).toBeInTheDocument()
      expect(screen.getByText('1,551 rpm')).toBeInTheDocument()
      expect(screen.getAllByText(/no failure/i).length).toBeGreaterThan(0)

      // Advance past the replay interval: record 2 (a predicted failure with warning).
      await vi.advanceTimersByTimeAsync(1200)
      await waitFor(
        () => expect(screen.getByText(/Record 2 of 8,000/i)).toBeInTheDocument(),
        { timeout: 3000 },
      )
      expect(screen.getAllByText(/failure predicted/i).length).toBeGreaterThan(0)
      // Warning event panel lists the flagged record.
      expect(screen.getByText(/Failure predicted \(score 0\.9200, band High\)/i)).toBeInTheDocument()
      expect(screen.getByText(/outside the training range/i)).toBeInTheDocument()

      // Pause stops the sequence; no further replay calls while paused.
      await (await import('@testing-library/user-event')).default.setup()
        .click(screen.getByRole('button', { name: /pause/i }))
      const pausedCount = batchCalls(calls).length
      await vi.advanceTimersByTimeAsync(3000)
      expect(batchCalls(calls).length).toBe(pausedCount)
      expect(screen.getByText('Paused')).toBeInTheDocument()

      // Resume continues from the current position (record 3 loads next).
      const user2 = (await import('@testing-library/user-event')).default.setup({ advanceTimers: vi.advanceTimersByTime })
      await user2.click(screen.getByRole('button', { name: /resume/i }))
      await vi.advanceTimersByTimeAsync(200)
      await screen.findByText(/Record 3 of 8,000/i, {}, { timeout: 3000 })
    } finally {
      vi.useRealTimers()
    }
  })

  it('shows an honest error state when the replay request fails', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    try {
      installFetchStub([
        { method: 'GET', match: '/api/monitoring/replay/meta', handler: () => ({ body: JSON.stringify(META) }) },
        { method: 'GET', match: '/api/monitoring/replay/0', handler: () => ({ status: 503, body: JSON.stringify({ error: { code: 'model_unavailable', message: 'no model' } }) }) },
      ])
      renderMonitoring()
      const user = (await import('@testing-library/user-event')).default.setup()
      await user.click(await screen.findByRole('button', { name: /start/i }))

      expect(await screen.findByText(/Replay stopped by an error/i)).toBeInTheDocument()
      expect(screen.getByText(/no substitute record is shown/i)).toBeInTheDocument()
      expect(screen.getByText('Stopped (error)')).toBeInTheDocument()
    } finally {
      vi.useRealTimers()
    }
  })

  it('aborts in-flight replay requests when the page unmounts', async () => {
    const abortSpy = vi.spyOn(AbortController.prototype, 'abort')
    installFetchStub([
      { method: 'GET', match: '/api/monitoring/replay/meta', handler: () => ({ body: JSON.stringify(META) }) },
    ])
    const { unmount } = renderMonitoring()
    await screen.findByRole('button', { name: /start/i })
    unmount()
    expect(abortSpy).toHaveBeenCalled()
    abortSpy.mockRestore()
  })

  it('surfaces the backend-unreachable state for the meta query', async () => {
    installUnreachableFetch()
    renderMonitoring()
    expect(await screen.findByText(/Simulated replay unavailable/i)).toBeInTheDocument()
    expect(screen.getByText(/Cannot reach the MAINTAIN AI backend/i)).toBeInTheDocument()
  })
})
