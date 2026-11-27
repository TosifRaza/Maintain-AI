/**
 * MAINTAIN AI — centralized API client (Stage 5).
 *
 * A single thin wrapper over the native Fetch API:
 * - base URL from VITE_API_BASE_URL (documented in frontend/.env.example);
 * - per-request AbortController timeout (no global mutable state);
 * - typed error classes so pages can distinguish backend-unavailable,
 *   timeout, 422 validation, 503 service and malformed-response cases;
 * - structured error envelope parsing ({error:{code,message,fields?}});
 * - Stage 5 hardening:
 *     * an ALREADY-ABORTED caller signal is honoured before fetch() runs
 *       (no request is started for a cancelled caller);
 *     * caller cancellation and timeout are distinguished reliably (the
 *       timeout flag is captured at abort time, not inferred afterwards);
 *     * downloads (`apiRequestBlob`) keep the timeout armed until the FULL
 *       response body has been consumed — a slow/truncated CSV body can no
 *       longer hang past the timeout after headers arrived;
 *     * malformed response bodies surface honest InvalidResponseError /
 *       http_error messages instead of raw JSON syntax errors;
 * - NO retry logic anywhere. POST /api/predict is never retried by the
 *   client because a retry could create a duplicate persisted assessment;
 *   POST /api/predict/batch and replay calls are equally never retried.
 */

import type { ApiErrorEnvelope } from '@/types/api'

/** Default backend base URL — matches backend/.env.example defaults. */
export const DEFAULT_API_BASE_URL = 'http://127.0.0.1:8000'
const DEFAULT_TIMEOUT_MS = 15000

export function getApiBaseUrl(): string {
  const raw = import.meta.env.VITE_API_BASE_URL?.trim()
  return raw && raw.length > 0 ? raw.replace(/\/+$/, '') : DEFAULT_API_BASE_URL
}

function getTimeoutMs(): number {
  const raw = Number(import.meta.env.VITE_API_TIMEOUT_MS)
  return Number.isFinite(raw) && raw > 0 ? raw : DEFAULT_TIMEOUT_MS
}

/** Base class for every error the API layer can produce. */
export class ApiClientError extends Error {
  readonly kind:
    | 'backend_unavailable'
    | 'timeout'
    | 'http'
    | 'invalid_response'

  constructor(kind: ApiClientError['kind'], message: string) {
    super(message)
    this.name = 'ApiClientError'
    this.kind = kind
  }
}

/** HTTP error carrying the backend's structured envelope (422/503/...). */
export class HttpApiError extends ApiClientError {
  readonly status: number
  readonly code: string
  readonly fields?: string[]

  constructor(status: number, code: string, message: string, fields?: string[]) {
    super('http', message)
    this.name = 'HttpApiError'
    this.status = status
    this.code = code
    this.fields = fields
  }
}

/** fetch() rejected (connection refused, DNS failure, CORS block). */
export class BackendUnavailableError extends ApiClientError {
  constructor() {
    super(
      'backend_unavailable',
      'Cannot reach the MAINTAIN AI backend. Check that the FastAPI server is running and reachable.',
    )
    this.name = 'BackendUnavailableError'
  }
}

/** Request exceeded the configured timeout. */
export class ApiTimeoutError extends ApiClientError {
  constructor() {
    super('timeout', 'The backend did not respond in time. The request was aborted.')
    this.name = 'ApiTimeoutError'
  }
}

/** Response arrived but did not match the documented structure. */
export class InvalidResponseError extends ApiClientError {
  constructor(detail: string) {
    super('invalid_response', `The backend response is not in the documented format: ${detail}`)
    this.name = 'InvalidResponseError'
  }
}

export function describeError(error: unknown): { kind: ApiClientError['kind'] | 'unexpected'; message: string; status?: number; fields?: string[]; code?: string } {
  if (error instanceof HttpApiError) {
    return { kind: 'http', message: error.message, status: error.status, fields: error.fields, code: error.code }
  }
  if (error instanceof ApiClientError) {
    return { kind: error.kind, message: error.message }
  }
  if (error instanceof Error) {
    return { kind: 'unexpected', message: error.message }
  }
  return { kind: 'unexpected', message: 'Unexpected error.' }
}

function isAbortLike(error: unknown): boolean {
  return (
    error instanceof DOMException && error.name === 'AbortError'
  ) || (error instanceof Error && error.name === 'AbortError')
}

/**
 * Parses the backend's error envelope. Returns null when the body is not
 * the documented envelope (then the caller falls back to a generic message).
 */
async function parseErrorEnvelope(response: Response): Promise<ApiErrorEnvelope | null> {
  try {
    const text = await response.text()
    if (!text) return null
    const body = JSON.parse(text) as unknown
    if (
      body !== null && typeof body === 'object' && 'error' in body &&
      typeof (body as ApiErrorEnvelope).error?.code === 'string' &&
      typeof (body as ApiErrorEnvelope).error?.message === 'string'
    ) {
      return body as ApiErrorEnvelope
    }
    return null
  } catch {
    return null
  }
}

export interface RequestOptions {
  /** Optional caller-owned AbortSignal (component unmount / route change). */
  signal?: AbortSignal
}

/** Internal: one abort source bundle shared by all request variants. */
class TimeoutAborter {
  readonly controller = new AbortController()
  readonly timedOut: { value: boolean }
  private readonly timer: ReturnType<typeof setTimeout>

  constructor(timeoutMs: number) {
    this.timedOut = { value: false }
    this.timer = setTimeout(() => {
      this.timedOut.value = true
      this.controller.abort()
    }, timeoutMs)
  }

  dispose(): void {
    clearTimeout(this.timer)
  }
}

async function throwIfErrorResponse(response: Response): Promise<void> {
  if (response.ok) return
  const envelope = await parseErrorEnvelope(response)
  if (envelope) {
    throw new HttpApiError(
      response.status,
      envelope.error.code,
      envelope.error.message,
      envelope.error.fields,
    )
  }
  throw new HttpApiError(
    response.status,
    'http_error',
    `The backend returned HTTP ${response.status} ${response.statusText || ''}`.trim(),
  )
}

/**
 * Single entry point for all JSON API calls. Never retries.
 */
export async function apiRequest<T>(
  path: string,
  init: { method?: 'GET' | 'POST'; body?: unknown } & RequestOptions = {},
): Promise<{ data: T; response: Response }> {
  // Stage 5: honour an already-aborted caller signal BEFORE any request.
  if (init.signal?.aborted) {
    throw new DOMException('Request cancelled before it was sent', 'AbortError')
  }

  const aborter = new TimeoutAborter(getTimeoutMs())
  const onCallerAbort = () => aborter.controller.abort()
  init.signal?.addEventListener('abort', onCallerAbort, { once: true })

  try {
    const response = await fetch(`${getApiBaseUrl()}${path}`, {
      method: init.method ?? 'GET',
      headers: init.body !== undefined ? { 'Content-Type': 'application/json' } : undefined,
      body: init.body !== undefined ? JSON.stringify(init.body) : undefined,
      signal: aborter.controller.signal,
      // No credentials: the API serves no cookies; CORS is a cross-origin
      // browser policy, not authentication.
      credentials: 'omit',
    })

    // Error responses first (tolerant parsing: envelope or generic http_error).
    await throwIfErrorResponse(response)
    // The OK body is still subject to the timeout: a hung body after OK
    // headers must not wait forever. Strict parse: malformed OK bodies are
    // honest InvalidResponseError, never silently rendered.
    const data = await parseJsonBody(response)
    return { data: data as T, response }
  } catch (error) {
    throw classifyAbortOrOther(error, aborter, init.signal)
  } finally {
    aborter.dispose()
    init.signal?.removeEventListener('abort', onCallerAbort)
  }
}

/** Multipart upload entry point (batch CSV). Never retries. */
export async function apiRequestMultipart<T>(
  path: string,
  form: FormData,
  options: RequestOptions = {},
): Promise<T> {
  if (options.signal?.aborted) {
    throw new DOMException('Request cancelled before it was sent', 'AbortError')
  }
  const aborter = new TimeoutAborter(Math.max(getTimeoutMs(), 60000))
  const onCallerAbort = () => aborter.controller.abort()
  options.signal?.addEventListener('abort', onCallerAbort, { once: true })

  try {
    const response = await fetch(`${getApiBaseUrl()}${path}`, {
      method: 'POST',
      // Content-Type is set by the browser with the multipart boundary.
      body: form,
      signal: aborter.controller.signal,
      credentials: 'omit',
    })
    await throwIfErrorResponse(response)
    const data = await parseJsonBody(response)
    return data as T
  } catch (error) {
    throw classifyAbortOrOther(error, aborter, options.signal)
  } finally {
    aborter.dispose()
    options.signal?.removeEventListener('abort', onCallerAbort)
  }
}

/**
 * Download entry point (CSV export, CSV template, chart images). The timeout
 * stays armed until the FULL response body has been consumed into a Blob —
 * Stage 5 fix: header receipt alone is not "download complete".
 * Never retries.
 */
export async function apiRequestBlob(
  path: string,
  options: RequestOptions = {},
): Promise<{ blob: Blob; response: Response }> {
  if (options.signal?.aborted) {
    throw new DOMException('Request cancelled before it was sent', 'AbortError')
  }
  const aborter = new TimeoutAborter(Math.max(getTimeoutMs(), 60000))
  const onCallerAbort = () => aborter.controller.abort()
  options.signal?.addEventListener('abort', onCallerAbort, { once: true })

  try {
    const response = await fetch(`${getApiBaseUrl()}${path}`, {
      method: 'GET',
      signal: aborter.controller.signal,
      credentials: 'omit',
    })
    await throwIfErrorResponse(response)
    // Body consumption happens INSIDE the timeout window.
    const blob = await response.blob()
    return { blob, response }
  } catch (error) {
    throw classifyAbortOrOther(error, aborter, options.signal)
  } finally {
    aborter.dispose()
    options.signal?.removeEventListener('abort', onCallerAbort)
  }
}

async function parseJsonBody(response: Response): Promise<unknown> {
  const text = await response.text()
  if (!text) {
    throw new InvalidResponseError('the response body is empty')
  }
  try {
    return JSON.parse(text) as unknown
  } catch {
    throw new InvalidResponseError('the response body is not valid JSON')
  }
}

function classifyAbortOrOther(error: unknown, aborter: TimeoutAborter, _callerSignal?: AbortSignal): Error {
  if (isAbortLike(error)) {
    // Timeout abort: our timer fired. Caller abort: the caller's signal.
    if (aborter.timedOut.value) {
      return new ApiTimeoutError()
    }
    return new DOMException('Request cancelled', 'AbortError')
  }
  if (error instanceof ApiClientError) return error
  if (error instanceof TypeError) return new BackendUnavailableError()
  return error instanceof Error ? error : new Error('Unexpected error.')
}
