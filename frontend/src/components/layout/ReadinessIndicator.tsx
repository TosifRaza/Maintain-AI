import { cn } from '@/utils/cn'
import { useHealth } from '@/hooks/useHealth'
import { RefreshCw } from 'lucide-react'
import { Button } from '@/components/ui/Button'

/**
 * Backend + model readiness indicator driven by GET /api/health.
 * Never colour alone: status text and model version travel with the dot.
 */
export function ReadinessIndicator({ className }: { className?: string }) {
  const { data, loading, error, refetch } = useHealth()

  if (loading && !data) {
    return (
      <span className={cn('inline-flex items-center gap-2 text-caption text-slate-300', className)}>
        <span aria-hidden="true" className="h-2 w-2 animate-pulse-soft rounded-full bg-slate-400" />
        Checking backend…
      </span>
    )
  }

  if (error) {
    return (
      <span className={cn('inline-flex items-center gap-2 text-caption', className)}>
        <span aria-hidden="true" className="h-2 w-2 rounded-full bg-critical" />
        <span className="text-red-300">Backend unreachable</span>
        <Button
          variant="ghost"
          size="sm"
          onClick={refetch}
          className="!px-2 !py-1 !text-micro text-slate-300 hover:bg-navy-700"
          aria-label="Retry backend health check"
        >
          <RefreshCw aria-hidden="true" className="h-3.5 w-3.5" />
          Retry
        </Button>
      </span>
    )
  }

  if (!data) return null

  const versionShort = data.model_version ?? '—'
  if (data.status === 'ok') {
    return (
      <span className={cn('inline-flex items-center gap-2 text-caption text-slate-300', className)}>
        <span aria-hidden="true" className="h-2 w-2 rounded-full bg-success" />
        <span>
          Model ready · <span className="font-mono">{versionShort}</span> · DB {data.database}
        </span>
      </span>
    )
  }
  if (data.status === 'degraded') {
    return (
      <span className={cn('inline-flex items-center gap-2 text-caption text-amber-300', className)}>
        <span aria-hidden="true" className="h-2 w-2 rounded-full bg-warning" />
        <span>
          Degraded: model loaded, database not ready ({versionShort})
        </span>
      </span>
    )
  }
  return (
    <span className={cn('inline-flex items-center gap-2 text-caption text-red-300', className)}>
      <span aria-hidden="true" className="h-2 w-2 rounded-full bg-critical" />
      <span>Model unavailable — predictions disabled ({data.model_error ?? 'no details'})</span>
    </span>
  )
}
