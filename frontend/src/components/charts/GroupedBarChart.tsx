import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { AXIS_LABEL_STYLE, CHART_COLORS, TOOLTIP_STYLE } from './chartTheme'
import { useChartAccessibility } from './useChartAccessibility'

export interface GroupedBarSeries {
  key: string
  label: string
  color: string
}

/**
 * Grouped bar chart for comparing models across metrics (tuned CV, etc.).
 * Values are actual recorded numbers served by the API.
 */
export function GroupedBarChart({
  data,
  series,
  maxDomain = 1,
  heightClass = 'h-full',
  valueFormat = (v: number) => v.toFixed(3),
  yAxisLabel,
  ariaLabel,
}: {
  data: Array<Record<string, string | number>>
  series: GroupedBarSeries[]
  maxDomain?: number
  heightClass?: string
  valueFormat?: (v: number) => string
  yAxisLabel?: string
  /** Accessible chart name (WCAG 1.1.1); required for axe-clean rendering. */
  ariaLabel?: string
}) {
  const containerRef = useChartAccessibility(ariaLabel ?? 'Grouped bar chart')
  return (
    <div className={heightClass} ref={containerRef}>
      <ResponsiveContainer width="100%" height="100%" minHeight={260}>
        <BarChart data={data} margin={{ top: 8, right: 8, bottom: yAxisLabel ? 8 : 4, left: 4 }}>
          <CartesianGrid stroke={CHART_COLORS.grid} strokeDasharray="3 3" vertical={false} />
          <XAxis dataKey="name" tick={AXIS_LABEL_STYLE} interval={0} />
          <YAxis
            domain={[0, maxDomain]}
            tick={AXIS_LABEL_STYLE}
            width={52}
            label={
              yAxisLabel
                ? { value: yAxisLabel, angle: -90, position: 'insideLeft', style: AXIS_LABEL_STYLE }
                : undefined
            }
          />
          <Tooltip {...TOOLTIP_STYLE} formatter={(value) => valueFormat(Number(value))} />
          <Legend wrapperStyle={{ fontSize: 13 }} iconType="circle" />
          {series.map((s) => (
            <Bar key={s.key} dataKey={s.key} name={s.label} fill={s.color} radius={[3, 3, 0, 0]} maxBarSize={36} />
          ))}
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
