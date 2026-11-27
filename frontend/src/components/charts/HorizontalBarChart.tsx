import {
  Bar,
  BarChart,
  CartesianGrid,
  ErrorBar,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { AXIS_LABEL_STYLE, CHART_COLORS, TOOLTIP_STYLE } from './chartTheme'
import { useChartAccessibility } from './useChartAccessibility'

/**
 * Horizontal bar chart (e.g. permutation importance). When stdDeviation is
 * provided, an ErrorBar renders the ± std range — honest uncertainty, not
 * decoration.
 */
export function HorizontalBarChart({
  data,
  color = CHART_COLORS.accent,
  heightClass = 'h-full',
  valueFormat = (v: number) => v.toFixed(3),
  withErrorBar = false,
  yAxisWidth = 150,
  ariaLabel,
}: {
  data: Array<{ name: string; value: number; std?: number }>
  color?: string
  heightClass?: string
  valueFormat?: (v: number) => string
  withErrorBar?: boolean
  yAxisWidth?: number
  /** Accessible chart name (WCAG 1.1.1); required for axe-clean rendering. */
  ariaLabel?: string
}) {
  const containerRef = useChartAccessibility(ariaLabel ?? 'Bar chart')
  return (
    <div className={heightClass} ref={containerRef}>
      <ResponsiveContainer width="100%" height="100%" minHeight={240}>
        <BarChart data={data} layout="vertical" margin={{ top: 4, right: 24, bottom: 4, left: 8 }}>
          <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="3 3" horizontal={false} />
          <XAxis type="number" tick={AXIS_LABEL_STYLE} />
          <YAxis type="category" dataKey="name" tick={{ ...AXIS_LABEL_STYLE, fontSize: 11 }} width={yAxisWidth} />
          <Tooltip {...TOOLTIP_STYLE} formatter={(value) => valueFormat(Number(value))} />
          <Bar dataKey="value" fill={color} radius={[0, 3, 3, 0]} maxBarSize={22}>
            {withErrorBar && (
              <ErrorBar
                dataKey="std"
                width={6}
                strokeWidth={1.25}
                stroke={CHART_COLORS.muted}
                direction="x"
              />
            )}
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
