import { useEffect, useState } from 'react'
import { Maximize2 } from 'lucide-react'
import { Card, CardBody, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { SkeletonText } from '@/components/ui/Skeleton'
import { Alert } from '@/components/ui/Badge'
import { getChartArtifactUrl } from '@/services/api'
import { describeError } from '@/services/apiClient'
import type { ChartArtifactName } from '@/types/api'

/**
 * Stage 5 — approved chart artifact viewer.
 *
 * Renders one verified chart image served by the read-only backend endpoint
 * GET /api/artifacts/charts/{name} (never fabricated client-side):
 * - loading skeleton while the artifact downloads;
 * - honest error state (artifact unavailable) with retry — no placeholder
 *   image is ever invented;
 * - mandatory screen-reader summary (figcaption) and alt text;
 * - "View full size" opens an accessible dialog with the complete image and
 *   its statistical scope label (zoom for detailed inspection);
 * - the object URL is revoked on unmount/retry (no leaks).
 */
export function ChartArtifact({
  name,
  title,
  description,
  scope,
  summary,
  alt,
  footnote,
}: {
  name: ChartArtifactName
  title: string
  description?: string
  /** Statistical scope label, e.g. "Training partition EDA". */
  scope?: string
  /** Screen-reader text alternative summarizing the chart's message. */
  summary: string
  /** Short alt text for the img element. */
  alt: string
  footnote?: string
}) {
  const [state, setState] = useState<
    | { status: 'loading' }
    | { status: 'ready'; objectUrl: string }
    | { status: 'error'; message: string; kind: string }
  >({ status: 'loading' })
  const [nonce, setNonce] = useState(0)
  const [zoomOpen, setZoomOpen] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    let revoked: string | null = null
    setState({ status: 'loading' })
    getChartArtifactUrl(name, { signal: controller.signal })
      .then(({ objectUrl }) => {
        revoked = objectUrl
        setState({ status: 'ready', objectUrl })
      })
      .catch((error: unknown) => {
        if (error instanceof DOMException && error.name === 'AbortError') return
        const described = describeError(error)
        setState({ status: 'error', message: described.message, kind: described.kind })
      })
    return () => {
      controller.abort()
      if (revoked) URL.revokeObjectURL(revoked)
    }
  }, [name, nonce])

  return (
    <Card>
      <CardHeader>
        <CardTitle>{title}</CardTitle>
        {description && <CardDescription>{description}</CardDescription>}
        {scope && <p className="mt-2 text-micro italic text-slate-500">{scope}</p>}
      </CardHeader>
      <CardBody>
        {state.status === 'loading' && (
          <div className="h-72 rounded-card border border-line bg-workspace p-6" role="status" aria-label={`Loading chart: ${title}`}>
            <SkeletonText lines={4} />
            <div className="mt-6 h-44 w-full rounded-card bg-slate-100" />
          </div>
        )}

        {state.status === 'error' && (
          <Alert tone="error" title="Chart artifact unavailable">
            <p>
              The verified chart image could not be loaded from the backend. No placeholder is
              shown in its place.
            </p>
            <p className="mt-1 font-mono text-micro text-red-800/80">{state.message}</p>
            <div className="mt-3">
              <Button variant="secondary" size="sm" onClick={() => setNonce((n) => n + 1)}>
                Try again
              </Button>
            </div>
          </Alert>
        )}

        {state.status === 'ready' && (
          <figure>
            <div className="flex h-72 items-center justify-center overflow-hidden rounded-card border border-line bg-white">
              <img
                src={state.objectUrl}
                alt={alt}
                loading="lazy"
                className="max-h-full max-w-full object-contain"
              />
            </div>
            <figcaption className="sr-only">{summary}</figcaption>
            <div className="mt-3 flex items-center justify-between gap-3">
              <p className="text-micro text-muted">{footnote ?? 'Served read-only from the committed Stage 1/2 artifacts.'}</p>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={() => setZoomOpen(true)}
                aria-haspopup="dialog"
              >
                <Maximize2 aria-hidden="true" className="h-4 w-4" />
                View full size
              </Button>
            </div>
          </figure>
        )}
      </CardBody>

      <Dialog
        open={zoomOpen}
        onClose={() => setZoomOpen(false)}
        title={`${title} — full size`}
        footer={scope ? <p className="text-micro italic text-slate-500">{scope}</p> : undefined}
      >
        {state.status === 'ready' && (
          <figure>
            <img
              src={state.objectUrl}
              alt={alt}
              className="max-h-[60vh] w-full object-contain"
            />
            <figcaption className="mt-3 text-caption text-muted">{summary}</figcaption>
          </figure>
        )}
      </Dialog>
    </Card>
  )
}
