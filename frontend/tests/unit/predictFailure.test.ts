/**
 * Stage 5 regression tests — prediction failure taxonomy (bug fix §3).
 *
 * Verifies that every failure mode maps to an ACCURATE message:
 * - 503 codes are distinguished (model_unavailable vs model_incompatible vs
 *   persistence_error) instead of a blanket "model unavailable";
 * - timeouts NEVER claim "nothing was saved" — they direct the user to
 *   check/refresh Prediction History before resubmitting;
 * - 422 responses are established as "nothing saved" by the server itself;
 * - no path suggests an automatic retry.
 */
import { describe, it, expect } from 'vitest'
import { describePredictFailure } from '@/utils/predictFailure'
import {
  HttpApiError,
  ApiClientError,
  BackendUnavailableError,
  InvalidResponseError,
} from '@/services/apiClient'

function http(status: number, code: string, message: string, fields?: string[]) {
  return new HttpApiError(status, code, message, fields)
}

function timeoutError(): ApiClientError {
  return new (class TimeoutProbe extends ApiClientError {})('timeout', 'aborted')
}

describe('prediction failure taxonomy', () => {
  it('distinguishes model_unavailable from model_incompatible and persistence_error', () => {
    const unavailable = describePredictFailure(http(503, 'model_unavailable', 'no model loaded'))
    expect(unavailable.title).toBe('Model service unavailable')
    expect(unavailable.outcomeUncertain).toBe(false)
    expect(unavailable.guidance.join(' ')).toMatch(/nothing was saved/i)

    const incompatible = describePredictFailure(http(503, 'model_incompatible', 'schema mismatch'))
    expect(incompatible.title).toBe('Model artifact incompatible')
    expect(incompatible.title).not.toBe(unavailable.title)
    expect(incompatible.guidance.join(' ')).toMatch(/Restore the approved model version/i)

    const persistence = describePredictFailure(http(503, 'persistence_error', 'could not record'))
    expect(persistence.title).toBe('Prediction computed but not recorded')
    expect(persistence.guidance.join(' ')).toMatch(/no history entry was created/i)
  })

  it('marks timeouts as uncertain and forbids blind resubmission', () => {
    const timeoutLike = timeoutError()
    const failure = describePredictFailure(timeoutLike)
    expect(failure.title).toMatch(/did not respond in time/i)
    expect(failure.outcomeUncertain).toBe(true)
    expect(failure.guidance.join(' ')).toMatch(/Prediction History/i)
    expect(failure.guidance.join(' ')).toMatch(/before/i)
    expect(failure.guidance.join(' ')).toMatch(/duplicate/i)
    expect(failure.guidance.join(' ')).toMatch(/never retries/i)
  })

  it('treats 422 as established "nothing saved" with a warning tone', () => {
    const failure = describePredictFailure(
      http(422, 'validation_error', 'Request validation failed: torque', ['torque']),
    )
    expect(failure.outcomeUncertain).toBe(false)
    expect(failure.tone).toBe('warning')
    expect(failure.guidance.join(' ')).toMatch(/nothing was saved/i)
  })

  it('explains 413 request_too_large without ambiguity', () => {
    const failure = describePredictFailure(http(413, 'request_too_large', 'too big'))
    expect(failure.title).toBe('Request too large')
    expect(failure.outcomeUncertain).toBe(false)
    expect(failure.guidance.join(' ')).toMatch(/1 MiB/i)
  })

  it('marks backend-unreachable and malformed responses as uncertain', () => {
    const unreachable = describePredictFailure(new BackendUnavailableError())
    expect(unreachable.outcomeUncertain).toBe(true)
    expect(unreachable.guidance.join(' ')).toMatch(/Prediction History/i)

    const malformed = describePredictFailure(new InvalidResponseError('bad json'))
    expect(malformed.title).toMatch(/malformed/i)
    expect(malformed.outcomeUncertain).toBe(true)
    expect(malformed.guidance.join(' ')).toMatch(/Prediction History/i)
  })

  it('handles unexpected 500 failures honestly', () => {
    const failure = describePredictFailure(http(500, 'internal_error', 'Unexpected server error'))
    expect(failure.outcomeUncertain).toBe(true)
    expect(failure.guidance.join(' ')).toMatch(/Prediction History/i)
  })

  it('never recommends an automatic retry in any guidance', () => {
    const samples: unknown[] = [
      http(422, 'validation_error', 'x'),
      http(503, 'model_unavailable', 'x'),
      http(503, 'model_incompatible', 'x'),
      http(503, 'persistence_error', 'x'),
      http(413, 'request_too_large', 'x'),
      http(500, 'internal_error', 'x'),
      new BackendUnavailableError(),
      new InvalidResponseError('x'),
      timeoutError(),
    ]
    for (const sample of samples) {
      const failure = describePredictFailure(sample)
      expect(failure.guidance.join(' ').toLowerCase()).not.toContain('auto-retry')
      expect(failure.guidance.join(' ').toLowerCase()).not.toContain('automatically retry')
    }
  })
})
