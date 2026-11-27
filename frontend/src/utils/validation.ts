/**
 * MAINTAIN AI — frontend form validation for POST /api/predict (Stage 4).
 *
 * Mirrors the backend contract (contracts/predict_request.schema.json) for
 * early user feedback:
 * - every field is required; empty input is NEVER converted to zero;
 * - values arrive as strings from text inputs and are parsed strictly;
 * - non-finite numbers are rejected;
 * - domain constraints: temperatures and rotational speed > 0,
 *   torque and tool wear >= 0, machine type in {L, M, H}.
 *
 * Valid values that fall outside the *training distribution* are NOT
 * rejected here — only the backend can annotate them with reliability
 * warnings, and the UI must not prevent a contract-valid request.
 */

import type { MachineType, PredictRequest } from '@/types/api'

export type PredictFieldKey = 'machine_type' | 'air_temperature' | 'process_temperature' | 'rotational_speed' | 'torque' | 'tool_wear'

export type PredictFormValues = Record<PredictFieldKey, string>

export const EMPTY_PREDICT_FORM: PredictFormValues = {
  machine_type: '',
  air_temperature: '',
  process_temperature: '',
  rotational_speed: '',
  torque: '',
  tool_wear: '',
}

export interface PredictFieldError {
  message: string
}

export type PredictFormErrors = Partial<Record<PredictFieldKey, PredictFieldError>>

const NUMBER_RE = /^-?\d+(\.\d+)?$/

function parseNumber(raw: string): { value: number } | { error: string } {
  const trimmed = raw.trim()
  if (trimmed.length === 0) {
    return { error: 'This field is required. Enter a real measurement — empty input is not treated as zero.' }
  }
  if (!NUMBER_RE.test(trimmed)) {
    return { error: 'Enter a plain number (digits, optional minus sign and decimals). Text, units, booleans and special values like NaN are not accepted.' }
  }
  const value = Number(trimmed)
  if (!Number.isFinite(value)) {
    return { error: 'The value must be a finite number.' }
  }
  return { value }
}

const CONSTRAINTS: Record<
  Exclude<PredictFieldKey, 'machine_type'>,
  { minExclusive?: number; minInclusive?: number; unit: string; positiveHint: string }
> = {
  air_temperature: {
    minExclusive: 0,
    unit: 'kelvin [K]',
    positiveHint: 'Air temperature is an absolute temperature in kelvin and must be greater than 0 K.',
  },
  process_temperature: {
    minExclusive: 0,
    unit: 'kelvin [K]',
    positiveHint: 'Process temperature is an absolute temperature in kelvin and must be greater than 0 K.',
  },
  rotational_speed: {
    minExclusive: 0,
    unit: 'rpm',
    positiveHint: 'Rotational speed must be greater than 0 rpm.',
  },
  torque: {
    minInclusive: 0,
    unit: 'Nm',
    positiveHint: 'Torque cannot be negative (0 Nm or more).',
  },
  tool_wear: {
    minInclusive: 0,
    unit: 'minutes',
    positiveHint: 'Tool wear cannot be negative (0 minutes or more).',
  },
}

/**
 * Validates the whole form. Returns (errors, request) — `request` is present
 * only when every field passes, with real JSON numbers (never strings).
 */
export function validatePredictForm(values: PredictFormValues): {
  errors: PredictFormErrors
  request?: PredictRequest
} {
  const errors: PredictFormErrors = {}

  const typeRaw = values.machine_type.trim().toUpperCase()
  if (typeRaw.length === 0) {
    errors.machine_type = { message: 'Select a machine type (L, M or H).' }
  } else if (!['L', 'M', 'H'].includes(typeRaw)) {
    errors.machine_type = { message: 'Machine type must be L, M or H.' }
  }

  const parsed: Partial<Record<Exclude<PredictFieldKey, 'machine_type'>, number>> = {}
  for (const key of Object.keys(CONSTRAINTS) as Array<Exclude<PredictFieldKey, 'machine_type'>>) {
    const result = parseNumber(values[key])
    if ('error' in result) {
      errors[key] = { message: result.error }
      continue
    }
    const constraint = CONSTRAINTS[key]
    if (constraint.minExclusive !== undefined && result.value <= constraint.minExclusive) {
      errors[key] = { message: constraint.positiveHint }
      continue
    }
    if (constraint.minInclusive !== undefined && result.value < constraint.minInclusive) {
      errors[key] = { message: constraint.positiveHint }
      continue
    }
    parsed[key] = result.value
  }

  if (Object.keys(errors).length > 0) {
    return { errors }
  }

  // All fields valid — build the request with actual JSON numbers.
  return {
    errors,
    request: {
      machine_type: typeRaw as MachineType,
      air_temperature: parsed.air_temperature as number,
      process_temperature: parsed.process_temperature as number,
      rotational_speed: parsed.rotational_speed as number,
      torque: parsed.torque as number,
      tool_wear: parsed.tool_wear as number,
    },
  }
}

/**
 * Illustrative sample inputs (clearly labelled in the UI as synthetic
 * examples — not real machine measurements and not expected outcomes).
 */
export const SAMPLE_INPUTS: Array<{ label: string; values: PredictFormValues }> = [
  {
    label: 'Example A — low quality variant (L)',
    values: {
      machine_type: 'L',
      air_temperature: '298.1',
      process_temperature: '308.6',
      rotational_speed: '1551',
      torque: '42.8',
      tool_wear: '0',
    },
  },
  {
    label: 'Example B — high quality variant (H), worn tool',
    values: {
      machine_type: 'H',
      air_temperature: '303.8',
      process_temperature: '312.9',
      rotational_speed: '1361',
      torque: '68.3',
      tool_wear: '214',
    },
  },
]

/**
 * Training-range guidance derived from the live GET /api/data/summary
 * response (training_partition.descriptive_stats) — passed in by the page so
 * nothing is hardcoded. Used only to render *guidance* text next to inputs.
 */
export function trainingRangeHint(
  key: Exclude<PredictFieldKey, 'machine_type'>,
  stats?: { min: number; max: number },
): string | null {
  if (!stats) return null
  const unit = key === 'tool_wear' ? 'minutes' : key === 'torque' ? 'Nm' : key === 'rotational_speed' ? 'rpm' : 'K'
  return `Training data range: ${stats.min} – ${stats.max} ${unit}. Values outside this range are still accepted and flagged with a reliability warning by the model.`
}
