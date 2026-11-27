/**
 * MAINTAIN AI — generic data-fetching hook (Stage 4).
 *
 * Centralises loading / error / data state for the read-only GET endpoints:
 * - AbortController tied to the effect lifecycle (no stale updates after
 *   unmount or dependency changes; only the latest request is accepted);
 * - explicit loading / error / data states for skeleton, error and empty
 *   UI states;
 * - a manual `refetch` for explicit user actions (Refresh button);
 * - no polling: requests are made on mount and on dependency change only,
 *   to avoid unnecessary repeated traffic.
 */

import { useCallback, useEffect, useRef, useState } from 'react'
import { describeError } from '@/services/apiClient'

export interface ApiQueryState<T> {
  data: T | null
  loading: boolean
  error: { kind: string; message: string; status?: number; fields?: string[] } | null
  refetch: () => void
}

export function useApiQuery<T>(
  fetcher: (signal: AbortSignal) => Promise<T>,
  deps: unknown[],
): ApiQueryState<T> {
  const [data, setData] = useState<T | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<ApiQueryState<T>['error']>(null)
  const [nonce, setNonce] = useState(0)

  // Keep the latest fetcher without re-triggering the effect on re-renders.
  const fetcherRef = useRef(fetcher)
  fetcherRef.current = fetcher

  const refetch = useCallback(() => setNonce((n) => n + 1), [])

  useEffect(() => {
    const controller = new AbortController()
    let cancelled = false
    setLoading(true)
    setError(null)

    fetcherRef
      .current(controller.signal)
      .then((result) => {
        if (cancelled) return
        setData(result)
        setLoading(false)
      })
      .catch((err: unknown) => {
        // Caller-initiated cancellation (unmount/deps change): ignore silently.
        if (err instanceof DOMException && err.name === 'AbortError') return
        if (cancelled) return
        setError(describeError(err))
        setLoading(false)
      })

    return () => {
      cancelled = true
      controller.abort()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, nonce])

  return { data, loading, error, refetch }
}
