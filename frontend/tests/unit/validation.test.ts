import { describe, it, expect } from 'vitest'
import {
  EMPTY_PREDICT_FORM,
  SAMPLE_INPUTS,
  validatePredictForm,
  trainingRangeHint,
} from '@/utils/validation'
import type { PredictFormValues } from '@/utils/validation'

describe('frontend form validation (mirrors the backend contract)', () => {
  const validValues: PredictFormValues = {
    machine_type: 'L',
    air_temperature: '298.1',
    process_temperature: '308.6',
    rotational_speed: '1551',
    torque: '42.8',
    tool_wear: '0',
  }

  it('accepts a fully valid form and converts strings to JSON numbers', () => {
    const { errors, request } = validatePredictForm({ ...validValues })
    expect(Object.keys(errors)).toHaveLength(0)
    expect(request).toEqual({
      machine_type: 'L',
      air_temperature: 298.1,
      process_temperature: 308.6,
      rotational_speed: 1551,
      torque: 42.8,
      tool_wear: 0,
    })
    // All values must be actual numbers, not numeric strings.
    expect(typeof request?.air_temperature).toBe('number')
    expect(typeof request?.torque).toBe('number')
  })

  it('rejects empty input and never converts empty strings to zero', () => {
    const { errors } = validatePredictForm({ ...EMPTY_PREDICT_FORM })
    expect(errors.machine_type?.message).toMatch(/select a machine type/i)
    for (const key of ['air_temperature', 'process_temperature', 'rotational_speed', 'torque', 'tool_wear']) {
      expect(errors[key as keyof typeof errors]?.message).toMatch(/required/i)
    }
  })

  it('rejects non-numeric text and special values', () => {
    for (const bad of ['abc', 'NaN', 'Infinity', '40Nm', 'true']) {
      const { errors } = validatePredictForm({ ...validValues, torque: bad })
      expect(errors.torque?.message).toMatch(/plain number/i)
    }
  })

  it('rejects negative torque and tool wear (domain constraint)', () => {
    expect(validatePredictForm({ ...validValues, torque: '-1' }).errors.torque?.message).toMatch(/cannot be negative/i)
    expect(validatePredictForm({ ...validValues, tool_wear: '-5' }).errors.tool_wear?.message).toMatch(/cannot be negative/i)
  })

  it('rejects non-positive temperatures and rotational speed', () => {
    expect(validatePredictForm({ ...validValues, air_temperature: '0' }).errors.air_temperature?.message).toMatch(/greater than 0/i)
    expect(validatePredictForm({ ...validValues, process_temperature: '-10' }).errors.process_temperature?.message).toMatch(/greater than 0/i)
    expect(validatePredictForm({ ...validValues, rotational_speed: '0' }).errors.rotational_speed?.message).toMatch(/greater than 0/i)
  })

  it('rejects unknown machine types', () => {
    expect(validatePredictForm({ ...validValues, machine_type: 'X' }).errors.machine_type?.message).toMatch(/L, M or H/i)
  })

  it('does NOT reject valid values outside the training distribution', () => {
    // torque 95 exceeds the training max (76.6) but is contract-valid: the
    // frontend must allow it; the backend annotates it with a warning.
    const { errors, request } = validatePredictForm({
      ...validValues,
      torque: '95',
      tool_wear: '300',
    })
    expect(Object.keys(errors)).toHaveLength(0)
    expect(request?.torque).toBe(95)
    expect(request?.tool_wear).toBe(300)
  })

  it('provides labelled illustrative samples (never presented as real measurements)', () => {
    expect(SAMPLE_INPUTS).toHaveLength(2)
    for (const sample of SAMPLE_INPUTS) {
      const { errors, request } = validatePredictForm(sample.values)
      expect(Object.keys(errors)).toHaveLength(0)
      expect(request).toBeDefined()
    }
  })

  it('builds training-range guidance from API stats when present', () => {
    const hint = trainingRangeHint('torque', { min: 3.8, max: 76.6 })
    expect(hint).toContain('3.8')
    expect(hint).toContain('76.6')
    expect(trainingRangeHint('torque', undefined)).toBeNull()
  })
})
