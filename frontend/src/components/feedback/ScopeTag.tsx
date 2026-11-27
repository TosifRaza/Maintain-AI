/**
 * Scope tag for statistical content — makes the data scope explicit
 * (full dataset vs training partition vs held-out partition), per the
 * Stage 4 design requirements and the scientific honesty rules.
 */
const SCOPE_STYLES: Record<string, string> = {
  full: 'border-slate-300 bg-slate-100 text-slate-700',
  train: 'border-teal-200 bg-teal-50 text-teal-700',
  heldout: 'border-violet-200 bg-violet-50 text-violet-700',
}

const SCOPE_TEXT: Record<string, string> = {
  full: 'Full dataset integrity statistics',
  train: 'Training partition exploratory analysis',
  heldout: 'Held-out partition bookkeeping',
}

export function ScopeTag({
  scope,
  text,
  className,
}: {
  scope: 'full' | 'train' | 'heldout'
  text?: string
  className?: string
}) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-micro font-medium ${SCOPE_STYLES[scope]} ${className ?? ''}`}
    >
      {text ?? SCOPE_TEXT[scope]}
    </span>
  )
}
