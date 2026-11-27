import type { ReactNode } from 'react'
import { Info } from 'lucide-react'
import { useState } from 'react'
import { cn } from '@/utils/cn'

/**
 * Accessible inline hint: visible on hover/focus for pointer users, toggled
 * by click for touch/keyboard users, with the text always available to
 * assistive technology via aria-describedby on demand (aria-expanded).
 */
export function InfoHint({ label, children }: { label: string; children: ReactNode }) {
  const [open, setOpen] = useState(false)
  const hintId = `hint-${label.replace(/\s+/g, '-').toLowerCase()}`
  return (
    <span className="relative inline-flex items-center">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={open ? hintId : undefined}
        aria-label={`${label} — show explanation`}
        onClick={() => setOpen((v) => !v)}
        onMouseEnter={() => setOpen(true)}
        onMouseLeave={() => setOpen(false)}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        className="rounded-full text-muted hover:text-ink focus-visible:outline focus-visible:outline-2 focus-visible:outline-teal-600"
      >
        <Info aria-hidden="true" className="h-4 w-4" />
      </button>
      {open && (
        <span
          id={hintId}
          role="note"
          className={cn(
            'absolute bottom-full left-1/2 z-20 mb-1 w-64 -translate-x-1/2 rounded-control border border-line bg-card px-3 py-2 text-micro text-ink shadow-pop',
          )}
        >
          {children}
        </span>
      )}
    </span>
  )
}
