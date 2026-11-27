import { describe, it, expect, afterEach } from 'vitest'
import { getHealth, getPredictions, postPredict, exportPredictionsCsv } from '@/services/api'
import { BackendUnavailableError, ApiTimeoutError, HttpApiError, InvalidResponseError } from '@/services/apiClient'
import { installFetchStub, installUnreachableFetch, installTimeoutFetch, loadFixture } from '../helpers/mockApi'
import type { PredictRequest } from '@/types/api'

afterEach(() => {
  vi.unstubAllGlobals()
})

const SAMPLE_REQUEST: PredictRequest = {
  machine_type: 'L',
  air_temperature: 298.1,
  process_temperature: 308.6,
  rotational_speed: 1551,
  torque: 42.8,
  tool_wear: 0,
}

describe('typed API client', () => {
  it('parses the recorded live health response', async () => {
    installFetchStub([
      {
        method: 'GET',
        match: '/api/health',
        handler: () => ({
          body: JSON.stringify({
            status: 'ok',
            model_loaded: true,
            model_version: 'v1.0.0-20261127-decision_tree-2adf8c63',
            model_error: null,
            database: 'ready',
            app: 'MAINTAIN AI Predictive Maintenance API',
            api_version: '1.0.0',
          }),
        }),
      },
    ])
    const health = await getHealth()
    expect(health.status).toBe('ok')
    expect(health.model_version).toBe('v1.0.0-20261127-decision_tree-2adf8c63')
  })

  it('throws HttpApiError with envelope fields on HTTP 422', async () => {
    installFetchStub([
      {
        method: 'POST',
        match: '/api/predict',
        handler: () => ({
          status: 422,
          body: JSON.stringify({ error: { code: 'validation_error', message: 'Request validation failed: body.torque: Input should be a valid number', fields: ['torque'] } }),
        }),
      },
    ])
    await expect(postPredict({ ...SAMPLE_REQUEST, torque: 99 as never })).rejects.toMatchObject({
      name: 'HttpApiError',
      status: 422,
      code: 'validation_error',
      fields: ['torque'],
    })
  })

  it('throws HttpApiError on HTTP 503 model_unavailable', async () => {
    installFetchStub([
      {
        method: 'POST',
        match: '/api/predict',
        handler: () => ({
          status: 503,
          body: JSON.stringify({ error: { code: 'model_unavailable', message: 'Prediction service is unavailable' } }),
        }),
      },
    ])
    await expect(postPredict(SAMPLE_REQUEST)).rejects.toBeInstanceOf(HttpApiError)
  })

  it('raises BackendUnavailableError when fetch rejects with TypeError', async () => {
    installUnreachableFetch()
    await expect(getHealth()).rejects.toBeInstanceOf(BackendUnavailableError)
  })

  it('raises ApiTimeoutError when the request is aborted by the timeout', async () => {
    vi.useFakeTimers()
    try {
      installTimeoutFetch()
      const promise = getHealth()
      const assertion = expect(promise).rejects.toBeInstanceOf(ApiTimeoutError)
      await vi.advanceTimersByTimeAsync(15000)
      await assertion
    } finally {
      vi.useRealTimers()
    }
  })

  it('raises InvalidResponseError when the payload violates the documented contract', async () => {
    installFetchStub([
      { method: 'GET', match: '/api/predictions', handler: () => ({ body: JSON.stringify({ items: 'not-an-array', total: 0, limit: 20, offset: 0 }) }) },
    ])
    await expect(getPredictions({})).rejects.toBeInstanceOf(InvalidResponseError)
  })

  it('builds history query strings from typed params', async () => {
    const { calls } = installFetchStub([
      { method: 'GET', match: '/api/predictions', handler: () => ({ body: loadFixture('predictions_list.live.json') }) },
    ])
    await getPredictions({ limit: 50, offset: 20, machine_failure: 1 })
    expect(calls[0].url).toContain('limit=50')
    expect(calls[0].url).toContain('offset=20')
    expect(calls[0].url).toContain('machine_failure=1')
  })

  it('exports CSV with the backend attachment filename and only supported filters', async () => {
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
    ])
    const { filename, blob } = await exportPredictionsCsv({ machine_failure: 1 })
    expect(filename).toBe('predictions_export_20261127_103917Z.csv')
    expect(blob.size).toBeGreaterThan(0)
    // Export must NOT receive pagination params (unsupported by the contract).
    expect(calls[0].url).toContain('machine_failure=1')
    expect(calls[0].url).not.toContain('limit=')
    expect(calls[0].url).not.toContain('offset=')
  })

  it('validates prediction responses structurally before use', async () => {
    installFetchStub([
      {
        method: 'POST',
        match: '/api/predict',
        handler: () => ({ status: 201, body: JSON.stringify({ prediction_id: 'not-a-number' }) }),
      },
    ])
    await expect(postPredict(SAMPLE_REQUEST)).rejects.toBeInstanceOf(InvalidResponseError)
  })
})

// ---------------------------------------------------------------------------
// Stage 5 hardening regressions
// ---------------------------------------------------------------------------
describe('Stage 5 API client hardening', () => {
  it('refuses to start a request when the caller signal is already aborted', async () => {
    const controller = new AbortController()
    controller.abort()
    const { calls } = installFetchStub([
      { method: 'GET', match: '/api/health', handler: () => ({ body: '{}' }) },
    ])
    await expect(getHealth({ signal: controller.signal })).rejects.toMatchObject({
      name: 'AbortError',
    })
    expect(calls).toHaveLength(0)
  })

  it('treats a malformed OK body as InvalidResponseError (never silently renders)', async () => {
    installFetchStub([
      { method: 'GET', match: '/api/health', handler: () => ({ body: '<html>502 Bad Gateway</html>' }) },
    ])
    await expect(getHealth()).rejects.toMatchObject({
      name: 'InvalidResponseError',
      message: expect.stringContaining('not valid JSON'),
    })
  })

  it('keeps the download timeout armed until the response BODY is consumed', async () => {
    vi.useFakeTimers()
    try {
      // A response whose body never completes: headers arrive OK, then hang.
      const stub = vi.fn(
        (_input: RequestInfo | URL, init?: RequestInit) =>
          new Promise<Response>((_resolve, reject) => {
            init?.signal?.addEventListener('abort', () => {
              reject(new DOMException('The operation was aborted.', 'AbortError'))
            })
          }),
      )
      vi.stubGlobal('fetch', stub)
      const promise = exportPredictionsCsv({})
      const assertion = expect(promise).rejects.toBeInstanceOf(ApiTimeoutError)
      // Downloads use a raised floor (60 s) so CSV bodies have time to arrive.
      await vi.advanceTimersByTimeAsync(60000)
      await assertion
    } finally {
      vi.useRealTimers()
    }
  })

  it('sends batch uploads as multipart with the file part and validates the response', async () => {
    const { calls } = installFetchStub([
      {
        method: 'POST',
        match: '/api/predict/batch',
        handler: () => ({
          body: JSON.stringify({
            model_version: 'v1.0.0-test',
            total_data_rows: 1,
            valid_rows: 1,
            invalid_rows: 0,
            results: [{
              row_number: 1, machine_type: 'L', air_temperature: 298.1,
              process_temperature: 308.6, rotational_speed: 1551, torque: 42.8,
              tool_wear: 0, machine_failure: 0, prediction_label: 'No Failure',
              failure_score: 0.000389, risk_band: 'Low', model_version: 'v1.0.0-test',
              warnings: [],
            }],
            errors: [],
            persisted: false,
            scope_note: 'non-persisting',
            score_terminology: 'estimated failure score',
          }),
        }),
      },
    ])
    const file = new File(['machine_type,air_temperature\nL,298.1\n'], 'batch.csv', { type: 'text/csv' })
    const { postPredictBatch } = await import('@/services/api')
    const response = await postPredictBatch(file)
    expect(response.valid_rows).toBe(1)
    expect(response.persisted).toBe(false)
    expect(calls[0].method).toBe('POST')
    // FormData body is passed through untouched (browser sets the boundary).
    expect(calls[0].body).toBeUndefined()
  })

  it('rejects a batch response whose results are not row-wise objects', async () => {
    installFetchStub([
      {
        method: 'POST',
        match: '/api/predict/batch',
        handler: () => ({
          body: JSON.stringify({
            model_version: 'v1.0.0-test',
            total_data_rows: 1,
            valid_rows: 1,
            invalid_rows: 0,
            results: ['not-an-object'],
            errors: [],
            persisted: false,
            scope_note: 'x',
            score_terminology: 'x',
          }),
        }),
      },
    ])
    const file = new File(['x'], 'batch.csv', { type: 'text/csv' })
    const { postPredictBatch } = await import('@/services/api')
    await expect(postPredictBatch(file)).rejects.toBeInstanceOf(InvalidResponseError)
  })
})
