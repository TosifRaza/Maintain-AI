import type { ReactNode } from 'react'
import { Card, CardBody, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card'

/**
 * Uniform container for every visualization: title, description, scope
 * annotation, the chart itself and a screen-reader-accessible summary.
 * The summary (accessible description) is mandatory so charts are usable
 * without vision (WCAG 1.1.1).
 */
export function ChartCard({
  title,
  description,
  scope,
  summary,
  heightClass = 'h-72',
  children,
  footnote,
}: {
  title: string
  description?: string
  scope?: string
  /** Screen-reader-only text alternative summarizing the chart's message. */
  summary: string
  heightClass?: string
  children: ReactNode
  footnote?: ReactNode
}) {
  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        {description && <CardDescription>{description}</CardDescription>}
        {scope && (
          <p className="mt-2 text-micro italic text-slate-500" aria-hidden="false">
            {scope}
          </p>
        )}
      </CardHeader>
      <CardBody>
        <figure className={heightClass}>
          <div className="h-full w-full">{children}</div>
          <figcaption className="sr-only">{summary}</figcaption>
        </figure>
        {footnote && <div className="mt-3 text-micro text-muted">{footnote}</div>}
      </CardBody>
    </Card>
  )
}
