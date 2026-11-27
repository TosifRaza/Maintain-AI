/**
 * MAINTAIN AI — typed endpoint functions (Stage 4).
 *
 * One function per contract endpoint. Every important response structure is
 * validated at runtime before it reaches the UI; a mismatch raises
 * InvalidResponseError so pages render an honest error state instead of
 * silently rendering broken data.
 *
 * There is deliberately NO retry and NO fabricated fallback: if the backend
 * is unavailable, the caller sees the error.
 */

import {
  apiRequest,
  apiRequestBlob,
  apiRequestMultipart,
  InvalidResponseError,
  type RequestOptions,
} from './apiClient'
import type {
  BatchPredictionResponse,
  ChartArtifactName,
  DataSummary,
  HealthResponse,
  ModelMetrics,
  PredictRequest,
  PredictResponse,
  PredictionListParams,
  PredictionsPage,
  ReplayMeta,
  ReplayRecord,
} from '@/types/api'

// ---------------------------------------------------------------------------
// Runtime structural validation (defence against contract drift)
// ---------------------------------------------------------------------------

function isObject(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
}

function expectFields(obj: unknown, fields: Array<[string, string]>, label: string): void {
  if (!isObject(obj)) throw new InvalidResponseError(`${label} is not an object`)
  for (const [key, type] of fields) {
    const value = (obj as Record<string, unknown>)[key]
    const ok =
      (type === 'string' && typeof value === 'string') ||
      (type === 'number' && typeof value === 'number' && Number.isFinite(value)) ||
      (type === 'boolean' && typeof value === 'boolean') ||
      (type === 'array' && Array.isArray(value)) ||
      (type === 'string|null' && (typeof value === 'string' || value === null)) ||
      (type === 'object' && isObject(value))
    if (!ok) {
      throw new InvalidResponseError(`${label}.${key} is missing or not ${type}`)
    }
  }
}

function validateHealth(value: unknown): HealthResponse {
  expectFields(
    value,
    [
      ['status', 'string'],
      ['model_loaded', 'boolean'],
      ['model_version', 'string|null'],
      ['database', 'string'],
    ],
    'health',
  )
  return value as HealthResponse
}

function validateDataSummary(value: unknown): DataSummary {
  expectFields(
    value,
    [
      ['source', 'object'],
      ['rows', 'number'],
      ['columns', 'number'],
      ['class_counts', 'object'],
      ['missing', 'object'],
      ['duplicates', 'object'],
      ['split', 'object'],
      ['training_partition', 'object'],
    ],
    'data summary',
  )
  return value as DataSummary
}

function validateModelMetrics(value: unknown): ModelMetrics {
  expectFields(
    value,
    [
      ['model_version', 'string'],
      ['scope_labels', 'object'],
      ['baseline_cv', 'object'],
      ['oof', 'object'],
      ['tuned_cv', 'object'],
      ['selected_model', 'object'],
      ['heldout', 'object'],
      ['feature_importance', 'object'],
    ],
    'model metrics',
  )
  const heldout = (value as ModelMetrics).heldout
  expectFields(
    heldout,
    [
      ['metrics', 'object'],
      ['confusion_matrix', 'array'],
      ['confusion_counts', 'object'],
    ],
    'model metrics.heldout',
  )
  return value as ModelMetrics
}

function validatePredictResponse(value: unknown): PredictResponse {
  expectFields(
    value,
    [
      ['prediction_id', 'number'],
      ['machine_failure', 'number'],
      ['prediction_label', 'string'],
      ['failure_score', 'number'],
      ['risk_band', 'string'],
      ['model_version', 'string'],
      ['created_at', 'string'],
      ['recommendation', 'string'],
      ['warnings', 'array'],
    ],
    'predict response',
  )
  return value as PredictResponse
}

function validatePredictionsPage(value: unknown): PredictionsPage {
  expectFields(
    value,
    [
      ['items', 'array'],
      ['total', 'number'],
      ['limit', 'number'],
      ['offset', 'number'],
    ],
    'predictions page',
  )
  const page = value as PredictionsPage
  for (const item of page.items) {
    expectFields(
      item,
      [
        ['id', 'number'],
        ['created_at', 'string'],
        ['machine_type', 'string'],
        ['machine_failure', 'number'],
        ['failure_score', 'number'],
        ['risk_band', 'string'],
        ['model_version', 'string'],
        ['recommendation', 'string'],
        ['warnings', 'array'],
      ],
      'prediction record',
    )
  }
  return page
}

// ---------------------------------------------------------------------------
// Endpoints
// ---------------------------------------------------------------------------

/** GET /api/health */
export async function getHealth(options?: RequestOptions): Promise<HealthResponse> {
  const { data } = await apiRequest<unknown>('/api/health', options)
  return validateHealth(data)
}

/** GET /api/data/summary */
export async function getDataSummary(options?: RequestOptions): Promise<DataSummary> {
  const { data } = await apiRequest<unknown>('/api/data/summary', options)
  return validateDataSummary(data)
}

/** GET /api/model/metrics */
export async function getModelMetrics(options?: RequestOptions): Promise<ModelMetrics> {
  const { data } = await apiRequest<unknown>('/api/model/metrics', options)
  return validateModelMetrics(data)
}

/**
 * POST /api/predict — returns HTTP 201 with the persisted prediction.
 * Never retried: a retry would create a duplicate persisted assessment.
 */
export async function postPredict(body: PredictRequest, options?: RequestOptions): Promise<PredictResponse> {
  const { data } = await apiRequest<unknown>('/api/predict', { method: 'POST', body, ...options })
  return validatePredictResponse(data)
}

/** GET /api/predictions — paginated history, newest first. */
export async function getPredictions(params: PredictionListParams, options?: RequestOptions): Promise<PredictionsPage> {
  const search = new URLSearchParams()
  if (params.limit !== undefined) search.set('limit', String(params.limit))
  if (params.offset !== undefined) search.set('offset', String(params.offset))
  if (params.machine_failure !== undefined) search.set('machine_failure', String(params.machine_failure))
  const qs = search.toString()
  const { data } = await apiRequest<unknown>(`/api/predictions${qs ? `?${qs}` : ''}`, options)
  return validatePredictionsPage(data)
}

/**
 * GET /api/predictions/export — downloads the CSV produced by the backend
 * (RFC 4180, sanitized against spreadsheet formula injection) using the
 * same filter parameters as the history view, preserving the backend's
 * attachment filename. Stage 5: the backend exposes Content-Disposition via
 * CORS, so the ACTUAL backend-generated filename is received in cross-origin
 * deployments; the timeout covers the full response body, not just headers.
 */
export async function exportPredictionsCsv(
  params: PredictionListParams,
  options?: RequestOptions,
): Promise<{ filename: string; blob: Blob }> {
  const search = new URLSearchParams()
  if (params.limit !== undefined) search.set('limit', String(params.limit))
  if (params.offset !== undefined) search.set('offset', String(params.offset))
  if (params.machine_failure !== undefined) search.set('machine_failure', String(params.machine_failure))
  const qs = search.toString()

  const { blob, response } = await apiRequestBlob(`/api/predictions/export${qs ? `?${qs}` : ''}`, options)
  const disposition = response.headers.get('content-disposition') ?? ''
  const match = /filename="?([^";]+)"?/i.exec(disposition)
  const now = new Date()
  const pad = (n: number) => String(n).padStart(2, '0')
  const stamp = `${now.getUTCFullYear()}${pad(now.getUTCMonth() + 1)}${pad(now.getUTCDate())}_${pad(now.getUTCHours())}${pad(now.getUTCMinutes())}${pad(now.getUTCSeconds())}Z`
  const filename = match?.[1] ?? `predictions_export_${stamp}.csv`
  return { filename, blob }
}

// ---------------------------------------------------------------------------
// Stage 5 — batch prediction, simulated monitoring, chart artifacts
// ---------------------------------------------------------------------------

function validateBatchResponse(value: unknown): BatchPredictionResponse {
  expectFields(
    value,
    [
      ['model_version', 'string'],
      ['total_data_rows', 'number'],
      ['valid_rows', 'number'],
      ['invalid_rows', 'number'],
      ['results', 'array'],
      ['errors', 'array'],
      ['persisted', 'boolean'],
      ['scope_note', 'string'],
    ],
    'batch response',
  )
  const batch = value as BatchPredictionResponse
  for (const row of batch.results) {
    expectFields(
      row,
      [
        ['row_number', 'number'],
        ['machine_type', 'string'],
        ['machine_failure', 'number'],
        ['failure_score', 'number'],
        ['risk_band', 'string'],
        ['model_version', 'string'],
        ['warnings', 'array'],
      ],
      'batch result row',
    )
  }
  for (const rowError of batch.errors) {
    expectFields(rowError, [['row_number', 'number'], ['errors', 'array']], 'batch row error')
  }
  return batch
}

function validateReplayMeta(value: unknown): ReplayMeta {
  expectFields(
    value,
    [
      ['simulated', 'boolean'],
      ['total_records', 'number'],
      ['fields', 'array'],
      ['model_version', 'string'],
      ['scope_note', 'string'],
      ['persisted', 'boolean'],
    ],
    'replay meta',
  )
  const meta = value as ReplayMeta
  if (meta.simulated !== true) {
    throw new InvalidResponseError('replay meta must be explicitly simulated')
  }
  return meta
}

function validateReplayRecord(value: unknown): ReplayRecord {
  expectFields(
    value,
    [
      ['index', 'number'],
      ['total_records', 'number'],
      ['simulated', 'boolean'],
      ['persisted', 'boolean'],
      ['source', 'object'],
      ['inputs', 'object'],
      ['recorded', 'object'],
      ['inference', 'object'],
      ['scope_note', 'string'],
    ],
    'replay record',
  )
  const record = value as ReplayRecord
  if (record.simulated !== true) {
    throw new InvalidResponseError('replay record must be explicitly simulated')
  }
  expectFields(record.inference, [['machine_failure', 'number'], ['failure_score', 'number'], ['risk_band', 'string'], ['model_version', 'string']], 'replay inference')
  return record
}

/**
 * POST /api/predict/batch — multipart CSV upload. Non-persisting by design.
 * Never retried: batch outcomes are deterministic row-wise predictions and a
 * retry could double-charge inference time (and confusion) without benefit.
 */
export async function postPredictBatch(file: File, options?: RequestOptions): Promise<BatchPredictionResponse> {
  const form = new FormData()
  form.append('file', file, file.name || 'batch.csv')
  const data = await apiRequestMultipart<unknown>('/api/predict/batch', form, options)
  return validateBatchResponse(data)
}

/** GET /api/predict/batch/template — sample CSV template download. */
export async function getBatchTemplate(options?: RequestOptions): Promise<{ filename: string; blob: Blob }> {
  const { blob, response } = await apiRequestBlob('/api/predict/batch/template', options)
  const disposition = response.headers.get('content-disposition') ?? ''
  const match = /filename="?([^";]+)"?/i.exec(disposition)
  return { filename: match?.[1] ?? 'maintain_ai_batch_template_illustrative.csv', blob }
}

/** GET /api/monitoring/replay/meta — simulated replay metadata. */
export async function getReplayMeta(options?: RequestOptions): Promise<ReplayMeta> {
  const { data } = await apiRequest<unknown>('/api/monitoring/replay/meta', options)
  return validateReplayMeta(data)
}

/** GET /api/monitoring/replay/{index} — one simulated replay step. */
export async function getReplayRecord(index: number, options?: RequestOptions): Promise<ReplayRecord> {
  const { data } = await apiRequest<unknown>(`/api/monitoring/replay/${index}`, options)
  return validateReplayRecord(data)
}

/**
 * GET /api/artifacts/charts/{name} — approved chart artifact as an object
 * URL. The caller MUST call URL.revokeObjectURL when done (the helper
 * components handle this on unmount).
 */
export async function getChartArtifactUrl(
  name: ChartArtifactName,
  options?: RequestOptions,
): Promise<{ objectUrl: string; contentType: string }> {
  const { blob, response } = await apiRequestBlob(`/api/artifacts/charts/${name}`, options)
  const contentType = response.headers.get('content-type') ?? blob.type
  if (!contentType.startsWith('image/')) {
    throw new InvalidResponseError(`expected an image response, got ${contentType}`)
  }
  return { objectUrl: URL.createObjectURL(blob), contentType }
}
