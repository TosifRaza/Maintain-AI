import { forwardRef, type ButtonHTMLAttributes } from 'react'
import { cn } from '@/utils/cn'

type ButtonVariant = 'primary' | 'secondary' | 'ghost' | 'danger'
type ButtonSize = 'md' | 'sm'

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant
  size?: ButtonSize
  loading?: boolean
}

const variantClasses: Record<ButtonVariant, string> = {
  primary: 'bg-teal-700 text-white hover:bg-teal-800 focus-visible:bg-teal-800',
  secondary: 'bg-white text-ink border border-line hover:bg-workspace',
  ghost: 'bg-transparent text-teal-700 hover:bg-teal-50',
  danger: 'bg-white text-critical border border-critical/40 hover:bg-red-50',
}

const sizeClasses: Record<ButtonSize, string> = {
  md: 'h-10 px-4 text-body',
  sm: 'h-8 px-3 text-caption',
}

/**
 * Design-system button. Disabled/loading states are explicit; the loading
 * state also disables the button to prevent duplicate submissions (the
 * prediction endpoint must never be double-fired).
 */
export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = 'primary', size = 'md', loading = false, disabled, className, children, ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      className={cn(
        'inline-flex items-center justify-center gap-2 rounded-control font-medium transition-colors duration-150',
        'disabled:cursor-not-allowed disabled:opacity-55',
        variantClasses[variant],
        sizeClasses[size],
        className,
      )}
      disabled={disabled === true || loading === true}
      aria-busy={loading || undefined}
      {...rest}
    >
      {loading && (
        <span
          aria-hidden="true"
          className="h-4 w-4 animate-spin rounded-full border-2 border-current border-t-transparent motion-reduce:animate-none"
        />
      )}
      {children}
    </button>
  )
})
