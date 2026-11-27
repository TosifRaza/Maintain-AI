/**
 * MAINTAIN AI — display formatting helpers (Stage 4).
 *
 * Pure formatting only: no value is invented or rounded into existence.
 * Percentages are computed from actual numbers; metrics are displayed to
 * four decimal places exactly as recorded by the Stage 2 evaluation.
 */

const METRIC_KEYS: Record<string, string> = {
  accuracy: 'Accuracy',
  precision: 'Precision',
  recall: 'Recall',
  f1: 'F1-score',
  average_precision: 'Average precision (AP)',
  roc_auc: 'ROC-AUC',
}

export function metricLabel(key: string): string {
  return METRIC_KEYS[key] ?? key
}

/** Format a 0–1 metric to 4 fixed decimals (e.g. 0.9860). */
export function formatMetric(value: number): string {
  return value.toFixed(4)
}

/** Format a score in 0–1 as a percentage string with 2 decimals. */
export function formatPercent(value: number, digits = 2): string {
  return `${(value * 100).toFixed(digits)}%`
}

/** Format mean ± std metrics (e.g. "0.7271 ± 0.0442"). */
export function formatMeanStd(mean: number, std: number): string {
  return `${mean.toFixed(4)} ± ${std.toFixed(4)}`
}

/** Format a general number with thousands separators. */
export function formatNumber(value: number): string {
  return new Intl.NumberFormat('en-US').format(value)
}

/** Format an ISO 8601 UTC timestamp into a readable UTC string. */
export function formatUtcTimestamp(iso: string): string {
  const date = new Date(iso)
  if (Number.isNaN(date.getTime())) return iso
  const pad = (n: number) => String(n).padStart(2, '0')
  return (
    `${date.getUTCFullYear()}-${pad(date.getUTCMonth() + 1)}-${pad(date.getUTCDate())} ` +
    `${pad(date.getUTCHours())}:${pad(date.getUTCMinutes())}:${pad(date.getUTCSeconds())} UTC`
  )
}

/** Display labels for raw feature keys used in the UI. */
export const FEATURE_LABELS: Record<string, string> = {
  machine_type: 'Machine type',
  air_temperature: 'Air temperature [K]',
  process_temperature: 'Process temperature [K]',
  rotational_speed: 'Rotational speed [rpm]',
  torque: 'Torque [Nm]',
  tool_wear: 'Tool wear [min]',
  'Type': 'Machine type (Type)',
  'Air temperature [K]': 'Air temperature [K]',
  'Process temperature [K]': 'Process temperature [K]',
  'Rotational speed [rpm]': 'Rotational speed [rpm]',
  'Torque [Nm]': 'Torque [Nm]',
  'Tool wear [min]': 'Tool wear [min]',
  'Machine failure': 'Machine failure',
}

/** Failure-class display naming (0 = No failure, 1 = Failure). */
export function classLabel(machineFailure: 0 | 1 | number): string {
  return machineFailure === 1 ? 'Failure' : 'No failure'
}

export function machineTypeLabel(type: string): string {
  switch (type) {
    case 'L':
      return 'L — Low quality variant'
    case 'M':
      return 'M — Medium quality variant'
    case 'H':
      return 'H — High quality variant'
    default:
      return type
  }
}

/** Truncate long text for table cells (full text stays in the details view). */
export function truncate(text: string, max = 64): string {
  return text.length > max ? `${text.slice(0, max - 1)}…` : text
}
