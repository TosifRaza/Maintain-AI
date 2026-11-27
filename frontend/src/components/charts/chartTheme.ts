/**
 * Shared Recharts theme for MAINTAIN AI (Stage 4).
 * Restrained enterprise palette: navy for primary series, teal accents,
 * muted grid lines, no decorative gradients.
 */
export const CHART_COLORS = {
  primary: '#0F172A', // navy
  accent: '#0D9488', // industrial teal
  teal: '#0D9488',
  slate: '#94A3B8',
  success: '#16A34A',
  warning: '#D97706',
  critical: '#DC2626',
  muted: '#64748B',
  grid: '#E2E8F0',
}

export const MODEL_COLORS: Record<string, string> = {
  'Logistic Regression': '#94A3B8',
  'Decision Tree': '#0D9488',
  'Random Forest': '#0F172A',
  'Dummy (majority class)': '#CBD5E1',
}

export const AXIS_LABEL_STYLE = { fontSize: 12, fill: '#64748B' } as const

/** Class colours for failure composition charts. */
export const CLASS_COLORS = { failure: '#DC2626', noFailure: '#16A34A' } as const

export const TOOLTIP_STYLE = {
  contentStyle: {
    background: '#FFFFFF',
    border: '1px solid #E2E8F0',
    borderRadius: 8,
    fontSize: 13,
    boxShadow: '0 8px 24px rgb(15 23 42 / 0.14)',
  },
  labelStyle: { color: '#0F172A', fontWeight: 600 },
} as const

export function formatAxisPercent(value: number): string {
  return value.toFixed(2)
}
