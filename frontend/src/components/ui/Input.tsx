import { forwardRef, useId, type InputHTMLAttributes, type SelectHTMLAttributes } from 'react'
import { cn } from '@/utils/cn'

interface TextFieldProps extends Omit<InputHTMLAttributes<HTMLInputElement>, 'type'> {
  label: string
  unit?: string
  error?: string
  hint?: string
  type?: 'text' | 'inputmode-decimal'
}

/**
 * Design-system text field with accessible wiring:
 * label <- htmlFor <- id; error via aria-describedby + aria-invalid;
 * optional unit suffix and hint text. Errors are text, never colour alone.
 */
export const TextField = forwardRef<HTMLInputElement, TextFieldProps>(function TextField(
  { label, unit, error, hint, className, id: idProp, type = 'text', inputMode, ...rest },
  ref,
) {
  const autoId = useId()
  const id = idProp ?? autoId
  const errorId = `${id}-error`
  const hintId = `${id}-hint`
  const describedBy = [hint ? hintId : null, error ? errorId : null].filter(Boolean).join(' ')

  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1.5 block text-caption font-medium text-ink">
        {label}
        {unit && <span className="ml-1 text-muted">({unit})</span>}
      </label>
      <input
        ref={ref}
        id={id}
        type={type === 'inputmode-decimal' ? 'text' : type}
        inputMode={type === 'inputmode-decimal' ? 'decimal' : inputMode}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy || undefined}
        className={cn(
          'block h-10 w-full rounded-control border bg-white px-3 text-body text-ink placeholder:text-slate-400',
          error ? 'border-critical' : 'border-line',
          'focus-visible:outline focus-visible:outline-2 focus-visible:outline-teal-600',
        )}
        {...rest}
      />
      {hint && !error && (
        <p id={hintId} className="mt-1 text-micro text-muted">
          {hint}
        </p>
      )}
      {error && (
        <p id={errorId} role="alert" className="mt-1 text-micro font-medium text-critical">
          {error}
        </p>
      )}
    </div>
  )
})

interface SelectFieldProps extends SelectHTMLAttributes<HTMLSelectElement> {
  label: string
  error?: string
  hint?: string
}

/** Design-system select with the same accessible wiring as TextField. */
export const SelectField = forwardRef<HTMLSelectElement, SelectFieldProps>(function SelectField(
  { label, error, hint, className, children, id: idProp, ...rest },
  ref,
) {
  const autoId = useId()
  const id = idProp ?? autoId
  const errorId = `${id}-error`
  const hintId = `${id}-hint`
  const describedBy = [hint ? hintId : null, error ? errorId : null].filter(Boolean).join(' ')

  return (
    <div className={className}>
      <label htmlFor={id} className="mb-1.5 block text-caption font-medium text-ink">
        {label}
      </label>
      <select
        ref={ref}
        id={id}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy || undefined}
        className={cn(
          'block h-10 w-full rounded-control border bg-white px-3 text-body text-ink',
          error ? 'border-critical' : 'border-line',
          'focus-visible:outline focus-visible:outline-2 focus-visible:outline-teal-600',
        )}
        {...rest}
      >
        {children}
      </select>
      {hint && !error && (
        <p id={hintId} className="mt-1 text-micro text-muted">
          {hint}
        </p>
      )}
      {error && (
        <p id={errorId} role="alert" className="mt-1 text-micro font-medium text-critical">
          {error}
        </p>
      )}
    </div>
  )
})
