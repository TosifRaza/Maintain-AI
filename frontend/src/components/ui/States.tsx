import type { ReactNode } from 'react'
import { RefreshCw } from 'lucide-react'
import { Button } from './Button'
import { Alert } from './Badge'

/**
 * Friendly empty state with an optional action (e.g. link to prediction page).
 */
export function EmptyState({
  title,
  description,
  action,
  icon,
}: {
  title: string
  description: string
  action?: ReactNode
  icon?: ReactNode
}) {
  return (
    <div className="flex flex-col items-center justify-center px-6 py-12 text-center" role="status">
      {icon ?? <div aria-hidden="true" className="mb-3 h-10 w-10 rounded-full bg-slate-100" />}
      <p className="text-headline text-ink">{title}</p>
      <p className="mt-1 max-w-md text-caption text-muted">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

/**
 * Honest error state for API failures. Shows a human explanation per error
 * kind plus the raw message, with an optional retry (GET endpoints only —
 * never for POST /api/predict).
 */
export function ErrorState({
  error,
  retry,
  title = 'Something went wrong',
}: {
  error: { kind: string; message: string; status?: number; fields?: string[] }
  retry?: () => void
  title?: string
}) {
  const explanation = explainError(error.kind, error.status)
  return (
    <div className="px-6 py-4">
      <Alert tone="error" title={title}>
        <p>{explanation}</p>
        <p className="mt-1 font-mono text-micro text-red-800/80">{error.message}</p>
      </Alert>
      {retry && (
        <div className="mt-3">
          <Button variant="secondary" size="sm" onClick={retry}>
            <RefreshCw aria-hidden="true" className="h-4 w-4" />
            Try again
          </Button>
        </div>
      )}
    </div>
  )
}

function explainError(kind: string, status?: number): string {
  switch (kind) {
    case 'backend_unavailable':
      return 'The MAINTAIN AI backend is not reachable. This interface shows only real API data — there is no offline substitute. Start the backend (see README) and try again.'
    case 'timeout':
      return 'The backend did not respond within the configured time limit. The request was aborted; no duplicate requests were sent.'
    case 'http':
      return status === 503
        ? 'The backend reports that a required service is unavailable (HTTP 503). This is shown exactly as reported — no substitute data is displayed.'
        : `The backend returned an error (HTTP ${status ?? 'unknown'}).`
    case 'invalid_response':
      return 'The backend responded, but the payload did not match the documented API contract. The interface refuses to render unverified data.'
    default:
      return 'An unexpected error occurred while communicating with the backend.'
  }
}
