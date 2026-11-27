import { cn } from '@/utils/cn'

/**
 * Correlation heatmap rendered as an accessible HTML grid from the actual
 * Pearson matrix served by GET /api/data/summary
 * (training_partition.correlation_pearson). Colour scale: teal = positive,
 * amber→red = negative, near-white = ~0; every cell also shows its value so
 * colour is never the only channel.
 */
export function CorrelationHeatmap({
  order,
  matrix,
}: {
  order: string[]
  matrix: Record<string, Record<string, number>>
}) {
  const short = (name: string): string => {
    const map: Record<string, string> = {
      'Air temperature [K]': 'Air temp',
      'Process temperature [K]': 'Proc temp',
      'Rotational speed [rpm]': 'Speed',
      'Torque [Nm]': 'Torque',
      'Tool wear [min]': 'Tool wear',
      'Machine failure': 'Failure',
    }
    return map[name] ?? name
  }

  function cellColor(r: number): string {
    if (r >= 0.5) return 'bg-teal-700 text-white'
    if (r >= 0.2) return 'bg-teal-300 text-teal-950'
    if (r > 0.05) return 'bg-teal-100 text-teal-900'
    if (r >= -0.05) return 'bg-slate-100 text-slate-700'
    if (r > -0.2) return 'bg-amber-100 text-amber-900'
    if (r > -0.5) return 'bg-amber-300 text-amber-950'
    return 'bg-red-600 text-white'
  }

  return (
    <div className="overflow-x-auto">
      <table className="border-collapse text-micro">
        <caption className="sr-only">
          Pearson correlation matrix between the five numeric features and the machine failure
          label, computed on the training partition. Torque and rotational speed are strongly
          negatively correlated; the remaining feature correlations are weak.
        </caption>
        <thead>
          <tr>
            <th scope="col" className="p-1.5" aria-label="Feature" />
            {order.map((col) => (
              <th key={col} scope="col" className="p-1.5 text-center font-semibold text-muted">
                {short(col)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {order.map((row) => (
            <tr key={row}>
              <th scope="row" className="p-1.5 text-left font-semibold text-muted">
                {short(row)}
              </th>
              {order.map((col) => {
                const r = matrix[row]?.[col]
                return (
                  <td
                    key={col}
                    className={cn(
                      'border border-white p-1.5 text-center font-mono text-[11px]',
                      typeof r === 'number' ? cellColor(r) : 'bg-slate-50 text-slate-400',
                    )}
                    title={`${short(row)} vs ${short(col)}: ${typeof r === 'number' ? r.toFixed(4) : 'n/a'}`}
                  >
                    {typeof r === 'number' ? r.toFixed(2) : '—'}
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
      <div className="mt-3 flex flex-wrap items-center gap-3 text-micro text-muted">
        <span className="font-medium">Legend:</span>
        <span className="inline-flex items-center gap-1"><span aria-hidden="true" className="h-3 w-5 rounded bg-red-400" /> strong negative</span>
        <span className="inline-flex items-center gap-1"><span aria-hidden="true" className="h-3 w-5 rounded bg-amber-200" /> negative</span>
        <span className="inline-flex items-center gap-1"><span aria-hidden="true" className="h-3 w-5 rounded bg-slate-100 border border-slate-200" /> near zero</span>
        <span className="inline-flex items-center gap-1"><span aria-hidden="true" className="h-3 w-5 rounded bg-teal-300" /> positive</span>
        <span className="inline-flex items-center gap-1"><span aria-hidden="true" className="h-3 w-5 rounded bg-teal-700" /> strong positive</span>
      </div>
    </div>
  )
}
