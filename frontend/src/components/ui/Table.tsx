import type { ReactNode } from 'react'
import { cn } from '@/utils/cn'

/**
 * Data-table primitives. Tables live in a horizontally scrollable container
 * on small screens (no page-level horizontal overflow).
 *
 * WCAG 2.1.1 note: a scrollable region that contains focusable content must
 * itself be keyboard-focusable (tabindex=0), otherwise keyboard users cannot
 * scroll the overflowing table body. axe-core enforces this
 * (scrollable-region-focusable).
 */
export function TableWrap({ className, children, ariaLabel }: { className?: string; children: ReactNode; ariaLabel?: string }) {
  return (
    <div
      className={cn('w-full overflow-x-auto', className)}
      tabIndex={0}
      aria-label={ariaLabel ?? 'Scrollable table area'}
    >
      <table className="w-full min-w-[640px] border-collapse text-body">{children}</table>
    </div>
  )
}

export function THead({ children }: { children: ReactNode }) {
  return <thead className="bg-workspace">{children}</thead>
}

export function TBody({ children }: { children: ReactNode }) {
  return <tbody>{children}</tbody>
}

export function Th({
  children,
  className,
  align = 'left',
  scope = 'col',
}: {
  children: ReactNode
  className?: string
  align?: 'left' | 'right' | 'center'
  scope?: 'col' | 'row'
}) {
  return (
    <th
      scope={scope}
      className={cn(
        'border-b border-line px-4 py-2.5 text-micro font-semibold uppercase tracking-wide text-muted',
        align === 'right' && 'text-right',
        align === 'center' && 'text-center',
        align === 'left' && 'text-left',
        className,
      )}
    >
      {children}
    </th>
  )
}

export function Td({
  children,
  className,
  align = 'left',
  mono = false,
}: {
  children: ReactNode
  className?: string
  align?: 'left' | 'right' | 'center'
  mono?: boolean
}) {
  return (
    <td
      className={cn(
        'border-b border-line/70 px-4 py-2.5 text-caption text-ink',
        align === 'right' && 'text-right',
        align === 'center' && 'text-center',
        mono && 'font-mono text-[13px]',
        className,
      )}
    >
      {children}
    </td>
  )
}

/** Visually-hidden table caption for accessible chart/table descriptions. */
export function TableCaption({ children }: { children: ReactNode }) {
  return <caption className="sr-only">{children}</caption>
}
