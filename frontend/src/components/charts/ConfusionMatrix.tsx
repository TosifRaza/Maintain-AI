import { cn } from '@/utils/cn'

/**
 * 2×2 confusion matrix grid with correct, explicit axes:
 * rows = actual class, columns = predicted class. Layout taken from the API
 * (`[[TN, FP], [FN, TP]]`). Beginner-friendly explanations accompany it.
 */
export function ConfusionMatrix({
  matrix,
  title = 'Confusion matrix',
  layoutNote = '[[TN, FP], [FN, TP]] — rows are actual classes, columns are predicted classes.',
  compact = false,
}: {
  matrix: number[][]
  title?: string
  layoutNote?: string
  compact?: boolean
}) {
  const [row0, row1] = matrix
  const tn = row0?.[0] ?? 0
  const fp = row0?.[1] ?? 0
  const fn = row1?.[0] ?? 0
  const tp = row1?.[1] ?? 0

  return (
    <div>
      <p className="text-caption font-semibold text-ink">{title}</p>
      <p className="mt-0.5 text-micro text-muted">{layoutNote}</p>
      <div className={cn('mt-4 grid w-full max-w-md grid-cols-[auto_repeat(2,1fr)] gap-1', compact && 'max-w-xs')}>
        <div />
        <div className="pb-1 text-center text-micro font-semibold text-muted">Predicted: No failure</div>
        <div className="pb-1 text-center text-micro font-semibold text-muted">Predicted: Failure</div>

        <div className="flex items-center justify-end pr-2 text-micro font-semibold text-muted [writing-mode:vertical-rl] rotate-180">
          Actual: No failure
        </div>
        <Cell label="True negative" detail="correctly cleared" count={tn} tone="bg-green-50 border-green-200 text-green-900" />
        <Cell label="False positive (Type I)" detail="false alarm — machine was fine" count={fp} tone="bg-amber-50 border-amber-200 text-amber-900" />

        <div className="flex items-center justify-end pr-2 text-micro font-semibold text-muted [writing-mode:vertical-rl] rotate-180">
          Actual: Failure
        </div>
        <Cell label="False negative (Type II)" detail="missed failure — the costly mistake" count={fn} tone="bg-red-50 border-red-200 text-red-900" />
        <Cell label="True positive" detail="correctly flagged" count={tp} tone="bg-teal-50 border-teal-200 text-teal-900" />
      </div>
    </div>
  )
}

function Cell({
  label,
  detail,
  count,
  tone,
}: {
  label: string
  detail: string
  count: number
  tone: string
}) {
  return (
    <div className={cn('flex flex-col items-center justify-center rounded-card border p-3', tone)}>
      <span className="font-mono text-headline font-semibold">{new Intl.NumberFormat('en-US').format(count)}</span>
      <span className="mt-0.5 text-center text-micro font-medium">{label}</span>
      <span className="text-center text-[11px] opacity-75">{detail}</span>
    </div>
  )
}
