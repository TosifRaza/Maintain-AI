import { cn } from '@/utils/cn'

/**
 * Five-number summary (min / Q1 / median / Q3 / max) rendered as an honest
 * range bar with mean marker. This is NOT a histogram: the API serves
 * summary statistics only (no bin counts), so no distribution shape is
 * invented here. Clearly labelled as a five-number summary.
 */
export function FiveNumberSummary({
  label,
  unit,
  stats,
}: {
  label: string
  unit: string
  stats: { min: number; q1: number; median: number; q3: number; max: number; mean: number; std: number }
}) {
  const span = stats.max - stats.min
  const pct = (v: number) => (span > 0 ? ((v - stats.min) / span) * 100 : 0)

  return (
    <div className="rounded-card border border-line bg-white p-4">
      <div className="flex items-baseline justify-between">
        <p className="text-caption font-semibold text-ink">{label}</p>
        <p className="text-micro text-muted">
          mean {stats.mean.toFixed(2)} · std {stats.std.toFixed(2)} {unit}
        </p>
      </div>
      <div
        role="img"
        aria-label={`${label}: minimum ${stats.min}, first quartile ${stats.q1}, median ${stats.median}, third quartile ${stats.q3}, maximum ${stats.max} ${unit}.`}
        className="relative mt-4 h-8"
      >
        {/* whisker line */}
        <div
          aria-hidden="true"
          className="absolute left-0 right-0 top-3.5 h-0.5 rounded bg-slate-300"
        />
        {/* IQR box */}
        <div
          aria-hidden="true"
          className="absolute top-1 h-6 rounded bg-teal-100 border border-teal-300"
          style={{ left: `${pct(stats.q1)}%`, width: `${Math.max(pct(stats.q3) - pct(stats.q1), 2)}%` }}
        />
        {/* median tick */}
        <div
          aria-hidden="true"
          className="absolute top-1 h-6 w-0.5 bg-teal-700"
          style={{ left: `${pct(stats.median)}%` }}
        />
        {/* mean diamond */}
        <div
          aria-hidden="true"
          className="absolute top-2.5 h-3 w-3 -translate-x-1/2 rotate-45 border border-navy bg-white"
          style={{ left: `${pct(stats.mean)}%` }}
        />
        {/* whisker caps */}
        <div aria-hidden="true" className="absolute top-2 h-4 w-0.5 bg-slate-400" style={{ left: 0 }} />
        <div aria-hidden="true" className="absolute top-2 right-0 h-4 w-0.5 bg-slate-400" />
      </div>
      <div className="mt-1 flex justify-between font-mono text-[11px] text-muted">
        <span>{stats.min}</span>
        <span>Q1 {stats.q1}</span>
        <span>median {stats.median}</span>
        <span>Q3 {stats.q3}</span>
        <span>{stats.max}</span>
      </div>
    </div>
  )
}

/** Compact by-class mean comparison with honest deltas. */
export function ClassMeanBars({
  label,
  unit,
  classZero,
  classOne,
}: {
  label: string
  unit: string
  classZero: { mean: number; std: number }
  classOne: { mean: number; std: number }
}) {
  const max = Math.max(classZero.mean, classOne.mean)
  return (
    <div className="rounded-card border border-line bg-white p-4">
      <p className="text-caption font-semibold text-ink">{label}</p>
      <div className="mt-3 space-y-3" role="img" aria-label={`${label}: mean ${classZero.mean} ${unit} for non-failure rows, mean ${classOne.mean} ${unit} for failure rows.`}>
        <MeanBar name="No failure" value={classZero.mean} std={classZero.std} unit={unit} max={max} tone="bg-success/80" />
        <MeanBar name="Failure" value={classOne.mean} std={classOne.std} unit={unit} max={max} tone="bg-critical/80" />
      </div>
    </div>
  )
}

function MeanBar({
  name,
  value,
  std,
  unit,
  max,
  tone,
}: {
  name: string
  value: number
  std: number
  unit: string
  max: number
  tone: string
}) {
  const width = `${max > 0 ? (value / max) * 100 : 0}%`
  return (
    <div className="flex items-center gap-3">
      <span className="w-20 shrink-0 text-micro text-muted">{name}</span>
      <div className="relative h-5 flex-1 rounded bg-slate-100">
        <div aria-hidden="true" className={cn('h-5 rounded', tone)} style={{ width }} />
        <span className="absolute inset-y-0 right-2 flex items-center text-micro font-medium text-ink">
          {value.toFixed(2)} ± {std.toFixed(2)} {unit}
        </span>
      </div>
    </div>
  )
}
