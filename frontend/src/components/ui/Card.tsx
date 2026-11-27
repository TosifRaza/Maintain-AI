import type { HTMLAttributes, ReactNode } from 'react'
import { cn } from '@/utils/cn'

export function Card({ className, children, ...rest }: HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn('rounded-card border border-line bg-card shadow-card', className)}
      {...rest}
    >
      {children}
    </div>
  )
}

export function CardHeader({ className, children }: { className?: string; children: ReactNode }) {
  return <div className={cn('border-b border-line px-6 py-4', className)}>{children}</div>
}

export function CardTitle({
  className,
  children,
  as: Tag = 'h3',
  id,
}: {
  className?: string
  children: ReactNode
  as?: 'h2' | 'h3' | 'h4'
  id?: string
}) {
  return (
    <Tag id={id} className={cn('text-headline text-ink', className)}>
      {children}
    </Tag>
  )
}

export function CardDescription({ className, children }: { className?: string; children: ReactNode }) {
  return <p className={cn('mt-1 text-caption text-muted', className)}>{children}</p>
}

export function CardBody({ className, children, ...rest }: HTMLAttributes<HTMLDivElement>) {
  return (
    <div className={cn('px-6 py-5', className)} {...rest}>
      {children}
    </div>
  )
}
