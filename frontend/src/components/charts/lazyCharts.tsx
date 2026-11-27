import { Suspense, lazy, type ComponentType, type ReactElement } from 'react'
import { SkeletonText } from '@/components/ui/Skeleton'

/**
 * Stage 5 — lazily loaded chart wrappers.
 *
 * Recharts is the heaviest dependency in the bundle (~390 kB minified).
 * Route-level splitting alone still loaded the whole chart library into the
 * Overview route because the page imports chart components statically.
 * These wrappers keep the exact same props as the underlying components but
 * fetch the Recharts chunk only when a chart is actually about to render.
 * The Suspense fallback is a skeleton of the same size, so loading stays
 * meaningful (no layout jump, no blank flash).
 */
function ChartFallback({ heightClass = 'h-72' }: { heightClass?: string }) {
  return (
    <div
      className={`flex ${heightClass} w-full items-center justify-center rounded-card border border-line bg-workspace`}
      role="status"
      aria-label="Chart loading"
    >
      <div className="w-full px-6">
        <SkeletonText lines={3} />
      </div>
    </div>
  )
}

interface HeightAware {
  heightClass?: string
}

function lazyChart<P extends HeightAware>(
  factory: () => Promise<{ default: ComponentType<P> }>,
): (props: P) => ReactElement {
  // Cast through unknown: React.lazy's exotic component typing demands
  // PropsWithRef, while our callers pass plain prop objects.
  const Component = lazy(factory) as unknown as ComponentType<P>
  return function LazyChart(props: P) {
    return (
      <Suspense fallback={<ChartFallback heightClass={props.heightClass} />}>
        <Component {...props} />
      </Suspense>
    )
  }
}

/** Donut chart props (see DonutChart.tsx). */
interface DonutChartProps extends HeightAware {
  ariaLabel?: string
  data: Array<{ name: string; value: number; color?: string }>
}

/** Grouped bar chart props (see GroupedBarChart.tsx). */
interface GroupedBarChartProps {
  ariaLabel?: string
  data: Array<Record<string, string | number>>
  series: Array<{ key: string; label: string; color: string }>
  valueFormat?: (v: number) => string
  yAxisLabel?: string
  heightClass?: string
}

/** Horizontal bar chart props (see HorizontalBarChart.tsx). */
interface HorizontalBarChartProps {
  ariaLabel?: string
  data: Array<{ name: string; value: number; std?: number }>
  valueFormat?: (v: number) => string
  withErrorBar?: boolean
  heightClass?: string
}

/** Correlation heatmap props (see CorrelationHeatmap.tsx). */
interface CorrelationHeatmapProps {
  order: string[]
  matrix: Record<string, Record<string, number>>
  heightClass?: string
}

/** Confusion matrix props (see ConfusionMatrix.tsx). */
interface ConfusionMatrixProps {
  matrix: number[][]
  layoutNote?: string
  heightClass?: string
}

export const LazyDonutChart = lazyChart<DonutChartProps>(() =>
  import('./DonutChart').then((m) => ({ default: m.DonutChart as ComponentType<DonutChartProps> })),
)
export const LazyGroupedBarChart = lazyChart<GroupedBarChartProps>(() =>
  import('./GroupedBarChart').then((m) => ({ default: m.GroupedBarChart as ComponentType<GroupedBarChartProps> })),
)
export const LazyHorizontalBarChart = lazyChart<HorizontalBarChartProps>(() =>
  import('./HorizontalBarChart').then((m) => ({ default: m.HorizontalBarChart as ComponentType<HorizontalBarChartProps> })),
)
export const LazyCorrelationHeatmap = lazyChart<CorrelationHeatmapProps>(() =>
  import('./CorrelationHeatmap').then((m) => ({ default: m.CorrelationHeatmap as ComponentType<CorrelationHeatmapProps> })),
)
export const LazyConfusionMatrix = lazyChart<ConfusionMatrixProps>(() =>
  import('./ConfusionMatrix').then((m) => ({ default: m.ConfusionMatrix as ComponentType<ConfusionMatrixProps> })),
)
