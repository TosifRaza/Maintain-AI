import { cn } from '@/utils/cn'

/**
 * Horizontal score / risk indicator for the estimated failure score.
 *
 * Honest-by-design: it shows where the *uncalibrated* estimated score falls
 * relative to the three display bands (Low < 0.30, Moderate 0.30–<0.70,
 * High ≥ 0.70). It is a display bucket, NOT a calibrated probability gauge
 * and NOT the source of the predicted class (which always comes from the
 * backend's machine_failure field). Always rendered together with the
 * numeric score and the band label as text.
 */
export function ScoreGauge({ score, band }: { score: number; band: string }) {
  const clamped = Math.min(1, Math.max(0, score))
  const markerLeft = `${clamped * 100}%`

  return (
    <div>
      <div className="flex items-baseline justify-between">
        <p className="text-caption font-medium text-ink">
          Estimated failure score:{' '}
          <span className="font-mono text-headline font-semibold">{score.toFixed(6)}</span>
        </p>
        <span
          className={cn(
            'rounded-full border px-2.5 py-0.5 text-micro font-medium',
            band === 'Low' && 'border-green-200 bg-green-50 text-green-800',
            band === 'Moderate' && 'border-amber-200 bg-amber-50 text-amber-800',
            band === 'High' && 'border-red-200 bg-red-50 text-red-800',
          )}
        >
          {band} risk band
        </span>
      </div>

      <div className="mt-3">
        <div
          role="img"
          aria-label={`Estimated failure score ${score.toFixed(6)} on a scale from 0 to 1, shown against the Low, Moderate and High display bands.`}
          className="relative h-6 w-full overflow-visible"
        >
          {/* Band segments — muted, clearly labelled, not alarmist */}
          <div className="absolute inset-x-0 top-2 flex h-3 overflow-hidden rounded-full border border-line">
            <div className="h-full bg-green-200/80" style={{ width: '30%' }} />
            <div className="h-full bg-amber-200/80" style={{ width: '40%' }} />
            <div className="h-full bg-red-200/80" style={{ width: '30%' }} />
          </div>
          {/* Boundary ticks 0.30 / 0.70 */}
          <div aria-hidden="true" className="absolute top-0 h-6 border-l border-amber-600/70" style={{ left: '30%' }} />
          <div aria-hidden="true" className="absolute top-0 h-6 border-l border-red-600/70" style={{ left: '70%' }} />
          {/* Score marker */}
          <div
            aria-hidden="true"
            className="absolute top-0 h-6 w-0.5 -translate-x-1/2 bg-navy"
            style={{ left: markerLeft }}
          />
          <div
            aria-hidden="true"
            className="absolute top-1.5 h-3.5 w-3.5 -translate-x-1/2 rounded-full border-2 border-navy bg-card"
            style={{ left: markerLeft }}
          />
        </div>
        <div className="mt-1 flex justify-between text-micro text-muted">
          <span>0.0</span>
          <span>0.30 (Low/Moderate)</span>
          <span>0.70 (Moderate/High)</span>
          <span>1.0</span>
        </div>
      </div>
    </div>
  )
}
