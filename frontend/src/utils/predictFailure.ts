/**
 * MAINTAIN AI — prediction failure taxonomy (Stage 5 bug fix, section 3).
 *
 * The Stage 4 UI treated every HTTP 503 as "model unavailable" and every
 * failure as "nothing was saved". That was dishonest in two ways:
 *
 * 1. The backend reports DIFFERENT 503 codes (model_unavailable,
 *    model_incompatible, persistence_error) that deserve different messages.
 * 2. When a POST times out or loses its response, the assessment may ALREADY
 *    have been persisted server-side. The UI must never claim "nothing was
 *    saved" unless the server's response establishes that fact; instead it
 *    directs the user to check / refresh Prediction History BEFORE
 *    resubmitting, to avoid duplicate records.
 *
 * This module maps every error the API client can produce to an accurate,
 * honest display description. There is deliberately NO automatic retry for
 * POST requests anywhere in this mapping (a retry could persist duplicates).
 */

import { HttpApiError, ApiClientError } from '@/services/apiClient'

export interface PredictFailureDisplay {
  /** Short, accurate title for the alert. */
  title: string
  /** The primary honest message (what actually happened). */
  message: string
  /** Actionable follow-up steps shown underneath. */
  guidance: string[]
  /**
   * True when the request MIGHT have reached the server and been persisted
   * (timeout, malformed response, unexpected server error). The UI shows a
   * "check Prediction History first" instruction for these.
   */
  outcomeUncertain: boolean
  tone: 'error' | 'warning'
}

const GENERIC_UNEXPECTED: PredictFailureDisplay = {
  title: 'Assessment could not be completed',
  message: 'An unexpected error occurred while submitting the assessment.',
  guidance: [
    'The outcome of the request is uncertain: it may or may not have been processed.',
    'Check Prediction History (and refresh it) before submitting the same assessment again.',
  ],
  outcomeUncertain: true,
  tone: 'error',
}

export function describePredictFailure(error: unknown): PredictFailureDisplay {
  if (error instanceof HttpApiError) {
    // --- Backend answers with the structured envelope -------------------
    if (error.status === 422) {
      return {
        title: 'The backend rejected the input',
        message: error.message,
        guidance: [
          'The server validated the request and rejected it BEFORE any inference, so nothing was saved and no prediction was computed.',
          'Fix the highlighted fields and submit again.',
        ],
        outcomeUncertain: false,
        tone: 'warning',
      }
    }
    if (error.status === 503 && error.code === 'model_unavailable') {
      return {
        title: 'Model service unavailable',
        message: error.message,
        guidance: [
          'No checksum-verified model is loaded, so no prediction could be computed and nothing was saved.',
          'Restore the approved model artifacts and restart the backend, then submit again. This interface never fabricates a substitute result.',
        ],
        outcomeUncertain: false,
        tone: 'error',
      }
    }
    if (error.status === 503 && error.code === 'model_incompatible') {
      return {
        title: 'Model artifact incompatible',
        message: error.message,
        guidance: [
          'The loaded artifact does not match the approved schema, so prediction is disabled and nothing was saved.',
          'Restore the approved model version and restart the backend. Do not substitute another model file.',
        ],
        outcomeUncertain: false,
        tone: 'error',
      }
    }
    if (error.status === 503 && error.code === 'persistence_error') {
      return {
        title: 'Prediction computed but not recorded',
        message: error.message,
        guidance: [
          'The backend states explicitly that no history entry was created, so resubmitting is safe once the database is available.',
          'Verify the backend database (DB_PATH) is writable, then submit the assessment again.',
        ],
        outcomeUncertain: false,
        tone: 'error',
      }
    }
    if (error.status === 413) {
      return {
        title: 'Request too large',
        message: error.message,
        guidance: [
          'The request body exceeded the documented server-side size limit and was rejected before processing.',
          'Nothing was saved. Reduce the payload size (for batch uploads: at most 1 MiB CSV and 1000 data rows) and retry.',
        ],
        outcomeUncertain: false,
        tone: 'warning',
      }
    }
    if (error.status === 500 || error.code === 'internal_error') {
      return {
        title: 'Unexpected server failure',
        message: error.message,
        guidance: [
          'The server reported an internal error. The outcome of this assessment is uncertain: it may or may not have been processed and recorded.',
          'Check Prediction History (and refresh it) before submitting the same assessment again — never resubmit blindly.',
        ],
        outcomeUncertain: true,
        tone: 'error',
      }
    }
    return {
      title: `The backend returned HTTP ${error.status}`,
      message: error.message,
      guidance: [
        'The outcome of the request is uncertain.',
        'Check Prediction History (and refresh it) before resubmitting the same assessment.',
      ],
      outcomeUncertain: true,
      tone: 'error',
    }
  }

  if (error instanceof ApiClientError) {
    if (error.kind === 'timeout') {
      return {
        title: 'The backend did not respond in time',
        message:
          'The request was aborted after the configured timeout. The backend may still have received and processed it.',
        guidance: [
          'The outcome is uncertain: the assessment MAY already be saved even though no result was shown.',
          'Check Prediction History (and refresh it) before manually resubmitting — resubmitting an assessment that was already persisted creates a duplicate record.',
          'This interface never retries prediction requests automatically, because a retry could persist a duplicate.',
        ],
        outcomeUncertain: true,
        tone: 'error',
      }
    }
    if (error.kind === 'backend_unavailable') {
      return {
        title: 'Backend unreachable',
        message: error.message,
        guidance: [
          'The connection failed before a response arrived. In most cases the request never reached the server and nothing was saved.',
          'Before resubmitting, refresh Prediction History to confirm no assessment was recorded in the meantime.',
          'Verify that the FastAPI backend is running and that VITE_API_BASE_URL points to it.',
        ],
        outcomeUncertain: true,
        tone: 'error',
      }
    }
    if (error.kind === 'invalid_response') {
      return {
        title: 'The backend response was malformed',
        message: error.message,
        guidance: [
          'A response arrived but did not match the documented contract, so no result is displayed and the outcome of the assessment is uncertain.',
          'Check Prediction History (and refresh it) before resubmitting the same assessment.',
        ],
        outcomeUncertain: true,
        tone: 'error',
      }
    }
  }

  if (error instanceof DOMException && error.name === 'AbortError') {
    return {
      title: 'Request cancelled',
      message: 'The request was cancelled before a response arrived.',
      guidance: [
        'The outcome is uncertain: the assessment may already have been processed.',
        'Check Prediction History (and refresh it) before resubmitting the same assessment.',
      ],
      outcomeUncertain: true,
      tone: 'warning',
    }
  }

  return GENERIC_UNEXPECTED
}
