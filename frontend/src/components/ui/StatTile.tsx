import type { ReactNode } from 'react'
import { cn } from '@/utils/cn'
import { InfoHint } from './InfoHint'

/**
 * KPI tile. `scope` states where the number comes from (benchmark artifact
 * vs the user's saved predictions) — the distinction between historical
 * benchmark metrics and user predictions must always be visible.
 */
export function StatTile({
  label,
  value,
  sub,
  scope,
  hint,
  tone = 'default',
}: {
  label: string
  value: ReactNode
  sub?: string
  scope?: string
  hint?: string
  tone?: 'default' | 'critical' | 'success' | 'teal'
}) {
  return (
    <div className="rounded-card border border-line bg-card p-5 shadow-card">
      <div className="flex items-center gap-1.5">
        <p className="text-micro font-semibold uppercase tracking-wide text-muted">{label}</p>
        {hint && <InfoHint label={label}>{hint}</InfoHint>}
      </div>
      <p
        className={cn(
          'mt-2 text-title tracking-tight',
          tone === 'critical' && 'text-critical',
          tone === 'success' && 'text-success',
          tone === 'teal' && 'text-teal-700',
          tone === 'default' && 'text-ink',
        )}
      >
        {value}
      </p>
      {sub && <p className="mt-1 text-micro text-muted">{sub}</p>}
      {scope && <p className="mt-2 text-micro italic text-slate-500">{scope}</p>}
    </div>
  )
}
