import { Cell, Legend, Pie, PieChart, ResponsiveContainer, Tooltip } from 'recharts'
import { TOOLTIP_STYLE } from './chartTheme'
import { useChartAccessibility } from './useChartAccessibility'

/**
 * Donut chart for two-class composition (e.g. dataset failure vs
 * non-failure). Built strictly from actual API numbers.
 */
export function DonutChart({
  data,
  heightClass = 'h-full',
  ariaLabel,
}: {
  data: Array<{ name: string; value: number; color: string }>
  heightClass?: string
  /** Accessible chart name (WCAG 1.1.1); required for axe-clean rendering. */
  ariaLabel?: string
}) {
  const containerRef = useChartAccessibility(ariaLabel ?? 'Donut chart')
  return (
    <div className={heightClass} ref={containerRef}>
      <ResponsiveContainer width="100%" height="100%" minHeight={220}>
        <PieChart accessibilityLayer={false}>
          <Pie
            data={data}
            dataKey="value"
            nameKey="name"
            innerRadius="55%"
            outerRadius="80%"
            paddingAngle={2}
            stroke="#FFFFFF"
            strokeWidth={2}
          >
            {data.map((entry) => (
              <Cell key={entry.name} fill={entry.color} />
            ))}
          </Pie>
          <Tooltip {...TOOLTIP_STYLE} formatter={(value) => new Intl.NumberFormat('en-US').format(Number(value))} />
          <Legend verticalAlign="bottom" iconType="circle" wrapperStyle={{ fontSize: 13 }} />
        </PieChart>
      </ResponsiveContainer>
    </div>
  )
}
