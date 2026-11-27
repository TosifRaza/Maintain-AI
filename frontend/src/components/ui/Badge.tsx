import type { ReactElement, ReactNode } from 'react'
import { CheckCircle2, AlertTriangle, XCircle, Info } from 'lucide-react'
import { cn } from '@/utils/cn'

export type BadgeTone = 'neutral' | 'success' | 'warning' | 'critical' | 'teal'

const toneClasses: Record<BadgeTone, string> = {
  neutral: 'bg-slate-100 text-slate-700 border-slate-200',
  success: 'bg-green-50 text-green-800 border-green-200',
  warning: 'bg-amber-50 text-amber-800 border-amber-200',
  critical: 'bg-red-50 text-red-800 border-red-200',
  teal: 'bg-teal-50 text-teal-700 border-teal-200',
}

/**
 * Status pill. Always text + colour (never colour alone), with an optional
 * leading dot for scannability. Used for risk bands and prediction labels.
 */
export function Badge({
  tone = 'neutral',
  dot = false,
  children,
  className,
}: {
  tone?: BadgeTone
  dot?: boolean
  children: ReactNode
  className?: string
}) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-micro font-medium',
        toneClasses[tone],
        className,
      )}
    >
      {dot && <span aria-hidden="true" className={cn('h-1.5 w-1.5 rounded-full', dotColor(tone))} />}
      {children}
    </span>
  )
}

function dotColor(tone: BadgeTone): string {
  switch (tone) {
    case 'success':
      return 'bg-success'
    case 'warning':
      return 'bg-warning'
    case 'critical':
      return 'bg-critical'
    case 'teal':
      return 'bg-teal-600'
    default:
      return 'bg-slate-400'
  }
}

/** Prediction label badge — explicit text label plus tone. */
export function FailureBadge({ machineFailure }: { machineFailure: 0 | 1 | number }) {
  return machineFailure === 1 ? (
    <Badge tone="critical" dot>
      Failure
    </Badge>
  ) : (
    <Badge tone="success" dot>
      No failure
    </Badge>
  )
}

type AlertTone = 'info' | 'warning' | 'error' | 'success'

const alertStyles: Record<AlertTone, { box: string; icon: ReactElement }> = {
  info: {
    box: 'border-teal-200 bg-teal-50 text-teal-900',
    icon: <Info aria-hidden="true" className="h-5 w-5 shrink-0 text-teal-600" />,
  },
  warning: {
    box: 'border-amber-200 bg-amber-50 text-amber-900',
    icon: <AlertTriangle aria-hidden="true" className="h-5 w-5 shrink-0 text-warning" />,
  },
  error: {
    box: 'border-red-200 bg-red-50 text-red-900',
    icon: <XCircle aria-hidden="true" className="h-5 w-5 shrink-0 text-critical" />,
  },
  success: {
    box: 'border-green-200 bg-green-50 text-green-900',
    icon: <CheckCircle2 aria-hidden="true" className="h-5 w-5 shrink-0 text-success" />,
  },
}

/** Inline alert with title + message; tone is paired with text and an icon. */
export function Alert({
  tone = 'info',
  title,
  children,
  className,
}: {
  tone?: AlertTone
  title?: string
  children: ReactNode
  className?: string
}) {
  const style = alertStyles[tone]
  return (
    <div
      role={tone === 'error' ? 'alert' : 'status'}
      className={cn('flex gap-3 rounded-card border p-4 text-caption', style.box, className)}
    >
      {style.icon}
      <div>
        {title && <p className="font-semibold">{title}</p>}
        <div className={title ? 'mt-0.5' : ''}>{children}</div>
      </div>
    </div>
  )
}
