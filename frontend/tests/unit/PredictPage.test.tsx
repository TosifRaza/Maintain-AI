import { describe, it, expect, beforeEach, afterEach } from 'vitest'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { PredictPage } from '@/pages/PredictPage'
import { installFetchStub, loadFixture } from '../helpers/mockApi'

function renderPredictPage() {
  return render(
    <MemoryRouter initialEntries={['/predict']}>
      <PredictPage />
    </MemoryRouter>,
  )
}

/** Fills the six-field form; uses selectOptions for the machine type. */
async function fillForm(
  user: ReturnType<typeof userEvent.setup>,
  values: { machine_type?: string; air_temperature?: string; process_temperature?: string; rotational_speed?: string; torque?: string; tool_wear?: string } = {},
) {
  const v = {
    machine_type: 'L',
    air_temperature: '298.1',
    process_temperature: '308.6',
    rotational_speed: '1551',
    torque: '42.8',
    tool_wear: '0',
    ...values,
  }
  await user.selectOptions(screen.getByLabelText(/machine type/i), v.machine_type)
  await user.type(screen.getByLabelText(/air temperature/i), v.air_temperature)
  await user.type(screen.getByLabelText(/process temperature/i), v.process_temperature)
  await user.type(screen.getByLabelText(/rotational speed/i), v.rotational_speed)
  await user.type(screen.getByLabelText(/torque/i), v.torque)
  await user.type(screen.getByLabelText(/tool wear/i), v.tool_wear)
}

/** Standard stub: data summary + healthy 201 predict; overridable. */
function stubApi(predictHandler?: (callBody: unknown) => Promise<{ status?: number; body: string }> | { status?: number; body: string }) {
  return installFetchStub([
    { method: 'POST', match: '/api/predict', handler: ({ body }) => predictHandler?.(body) ?? { status: 201, body: loadFixture('predict_response.live.json') } },
    { method: 'GET', match: '/api/data/summary', handler: () => ({ body: loadFixture('data_summary.live.json') }) },
    { method: 'GET', match: '/api/health', handler: () => ({ body: JSON.stringify({ status: 'ok', model_loaded: true, model_version: 'v1', model_error: null, database: 'ready', app: 'x', api_version: '1.0.0' }) }) },
  ])
}

beforeEach(() => {
  vi.stubGlobal('fetch', vi.fn())
})
afterEach(() => {
  vi.unstubAllGlobals()
})

describe('Failure Prediction page', () => {
  it('rejects empty submit locally and does not call the predict endpoint', async () => {
    const user = userEvent.setup()
    const { calls } = stubApi()
    renderPredictPage()

    await user.click(await screen.findByRole('button', { name: /analyse machine/i }))

    expect(await screen.findByText(/select a machine type/i)).toBeInTheDocument()
    expect(screen.getAllByText(/required/i).length).toBeGreaterThanOrEqual(5)
    expect(calls.filter((c) => c.url.includes('/api/predict'))).toHaveLength(0)
  })

  it('submits a valid form, renders the real server result, and prevents duplicate submits', async () => {
    const user = userEvent.setup()
    let release!: () => void
    const gate = new Promise<void>((resolve) => { release = resolve })
    const { calls } = stubApi(async () => {
      await gate
      return { status: 201, body: loadFixture('predict_response.live.json') }
    })
    renderPredictPage()

    await fillForm(user)

    const submit = screen.getByRole('button', { name: /analyse machine/i })
    await user.click(submit)
    // The first request is still in flight → the button is disabled, so the
    // second click is ignored (no duplicate persisted assessment).
    await user.click(submit)
    release()

    expect(await screen.findByText(/Assessment result/i)).toBeInTheDocument()
    expect(await screen.findByText(/No Failure predicted/i)).toBeInTheDocument()
    expect(screen.getByText(/0\.000389/)).toBeInTheDocument()
    expect(screen.getByText(/Low risk band/i)).toBeInTheDocument()
    expect(screen.getByText(/v1\.0\.0-20261127-decision_tree-2adf8c63/)).toBeInTheDocument()
    expect(screen.getByText(/Prediction ID 1/)).toBeInTheDocument()
    expect(screen.getByText(/routine inspection/i)).toBeInTheDocument()

    const predictCalls = calls.filter((c) => c.url.includes('/api/predict') && c.method === 'POST')
    expect(predictCalls).toHaveLength(1)
    expect(predictCalls[0].body).toEqual({
      machine_type: 'L',
      air_temperature: 298.1,
      process_temperature: 308.6,
      rotational_speed: 1551,
      torque: 42.8,
      tool_wear: 0,
    })
  })

  it('renders the backend reliability warnings for out-of-training-range values', async () => {
    const user = userEvent.setup()
    const warned = JSON.parse(loadFixture('predict_response.live.json'))
    warned.warnings = [
      'torque=95 is outside the training range [3.8, 76.6] - prediction reliability is not guaranteed for out-of-distribution inputs.',
    ]
    warned.failure_score = 0.412
    warned.risk_band = 'Moderate'
    stubApi(() => ({ status: 201, body: JSON.stringify(warned) }))
    renderPredictPage()

    await fillForm(user, { machine_type: 'M', air_temperature: '298.0', process_temperature: '308.0', rotational_speed: '1500', torque: '95', tool_wear: '80' })

    await user.click(screen.getByRole('button', { name: /analyse machine/i }))

    expect(await screen.findByText(/outside the training range/i)).toBeInTheDocument()
    expect(screen.getByText(/Moderate risk band/i)).toBeInTheDocument()
    // The class still comes from the server's machine_failure field.
    expect(screen.getByText(/No Failure predicted/i)).toBeInTheDocument()
  })

  it('maps HTTP 422 field errors and states invalid requests are not stored', async () => {
    const user = userEvent.setup()
    stubApi(() => ({
      status: 422,
      body: JSON.stringify({
        error: { code: 'validation_error', message: 'Request validation failed: body.machine_type: Input should be L, M or H', fields: ['machine_type'] },
      }),
    }))
    renderPredictPage()

    await fillForm(user)
    await user.click(screen.getByRole('button', { name: /analyse machine/i }))

    expect(await screen.findByText(/The backend rejected the input/i)).toBeInTheDocument()
    expect(screen.getByText(/nothing was saved and no prediction was computed/i)).toBeInTheDocument()
  })

  it('shows the honest 503 state and never fabricates a prediction', async () => {
    const user = userEvent.setup()
    stubApi(() => ({
      status: 503,
      body: JSON.stringify({ error: { code: 'model_unavailable', message: 'Prediction service is unavailable: no checksum-verified model is loaded.' } }),
    }))
    renderPredictPage()

    await fillForm(user)
    await user.click(screen.getByRole('button', { name: /analyse machine/i }))

    expect(await screen.findByText(/Model service unavailable/i)).toBeInTheDocument()
    expect(screen.getByText(/Prediction service is unavailable/i)).toBeInTheDocument()
    expect(screen.getByText(/no prediction could be computed and nothing was saved/i)).toBeInTheDocument()
    expect(screen.queryByText(/Assessment result/i)).not.toBeInTheDocument()
  })

  it('shows a loading state and disables the form while the request is in flight', async () => {
    const user = userEvent.setup()
    installFetchStub([
      {
        method: 'POST',
        match: '/api/predict',
        handler: () => new Promise(() => ({ status: 201, body: loadFixture('predict_response.live.json') })),
      },
      { method: 'GET', match: '/api/data/summary', handler: () => ({ body: loadFixture('data_summary.live.json') }) },
      { method: 'GET', match: '/api/health', handler: () => ({ body: JSON.stringify({ status: 'ok', model_loaded: true, model_version: 'v1', model_error: null, database: 'ready', app: 'x', api_version: '1.0.0' }) }) },
    ])
    renderPredictPage()

    await fillForm(user)

    await user.click(screen.getByRole('button', { name: /analyse machine/i }))
    expect(await screen.findByRole('status', { name: /prediction in progress/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /assessing/i })).toBeDisabled()
  })

  it('loads a labelled illustrative sample into the form', async () => {
    const user = userEvent.setup()
    stubApi()
    renderPredictPage()

    await user.click(await screen.findByRole('button', { name: /Example A/i }))
    expect(screen.getByLabelText(/machine type/i)).toHaveValue('L')
    expect(screen.getByLabelText(/air temperature/i)).toHaveValue('298.1')
    expect(screen.getByLabelText(/tool wear/i)).toHaveValue('0')
  })

  it('clears fields and result on Reset', async () => {
    const user = userEvent.setup()
    stubApi()
    renderPredictPage()

    await user.click(await screen.findByRole('button', { name: /Example A/i }))
    expect(screen.getByLabelText(/air temperature/i)).toHaveValue('298.1')
    await user.click(screen.getByRole('button', { name: /^Reset$/i }))
    expect(screen.getByLabelText(/air temperature/i)).toHaveValue('')
    expect(screen.getByLabelText(/machine type/i)).toHaveValue('')
  })

  it('always displays the No Failure disclaimer and score terminology', async () => {
    const user = userEvent.setup()
    stubApi()
    renderPredictPage()
    await fillForm(user)
    await user.click(screen.getByRole('button', { name: /analyse machine/i }))

    await waitFor(() => expect(screen.getByText(/Assessment result/i)).toBeInTheDocument())
    expect(screen.getAllByText(/does not guarantee safe operation|not a safety guarantee/i).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/uncalibrated/i).length).toBeGreaterThan(0)
  })
})
