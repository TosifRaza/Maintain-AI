import { useApiQuery } from './useApiQuery'
import { getHealth } from '@/services/api'
import type { HealthResponse } from '@/types/api'

/**
 * Backend + model readiness indicator (GET /api/health).
 *
 * Fetched once per mount in the shell — no polling (avoids unnecessary
 * repeated requests). Re-fetched when the user navigates between routes is
 * deliberately not done; the indicator offers a manual retry when the
 * backend is unreachable.
 */
export function useHealth(): ReturnType<typeof useApiQuery<HealthResponse>> {
  return useApiQuery<HealthResponse>((signal) => getHealth({ signal }), [])
}
