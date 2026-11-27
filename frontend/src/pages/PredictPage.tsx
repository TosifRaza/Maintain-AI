import { useState, type FormEvent } from 'react'
import { Activity, RotateCcw, Info } from 'lucide-react'
import { AppShell } from '@/components/layout/AppShell'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'
import { Button } from '@/components/ui/Button'
import { Card, CardBody, CardHeader, CardTitle, CardDescription } from '@/components/ui/Card'
import { TextField, SelectField } from '@/components/ui/Input'
import { Alert, Badge } from '@/components/ui/Badge'
import { ScoreGauge } from '@/components/ui/ScoreGauge'
import { SkeletonText } from '@/components/ui/Skeleton'
import { useApiQuery } from '@/hooks/useApiQuery'
import { getDataSummary, postPredict } from '@/services/api'
import { describeError } from '@/services/apiClient'
import {
  EMPTY_PREDICT_FORM,
  SAMPLE_INPUTS,
  validatePredictForm,
  trainingRangeHint,
  type PredictFormErrors,
  type PredictFormValues,
} from '@/utils/validation'
import { formatUtcTimestamp, FEATURE_LABELS } from '@/utils/format'
import type { PredictResponse } from '@/types/api'

/**
 * Page 2 — Machine health assessment (primary functionality).
 *
 * Rules implemented exactly as authorized:
 * - the predicted class comes from the backend's machine_failure field
 *   (never computed from the risk band in the frontend);
 * - the score gauge is a display bucket, clearly marked uncalibrated;
 * - no automatic retry of POST /api/predict (a retry could persist a
 *   duplicate assessment);
 * - contract-invalid values are rejected locally; valid out-of-distribution
 *   values are allowed and the backend's reliability warnings are displayed;
 * - if the model is unavailable (503), the actual error is shown and no
 *   substitute prediction is produced.
 */
export function PredictPage() {
  useDocumentTitle('Failure Prediction')
  const [values, setValues] = useState<PredictFormValues>({ ...EMPTY_PREDICT_FORM })
  const [errors, setErrors] = useState<PredictFormErrors>({})
  const [submitting, setSubmitting] = useState(false)
  const [result, setResult] = useState<PredictResponse | null>(null)
  const [formError, setFormError] = useState<{ title: string; message: string; status?: number } | null>(null)

  // Training-range guidance from the actual data summary (may be null while
  // loading — the form still works without it; guidance is optional).
  const summary = useApiQuery((signal) => getDataSummary({ signal }), [])
  const stats = summary.data?.training_partition.descriptive_stats

  function setField(key: keyof PredictFormValues, value: string) {
    setValues((v) => ({ ...v, [key]: value }))
    setErrors((e) => ({ ...e, [key]: undefined }))
  }

  function loadSample(index: number) {
    const sample = SAMPLE_INPUTS[index]
    if (!sample) return
    setValues({ ...sample.values })
    setErrors({})
    setFormError(null)
    // Result stays until Reset is used; the sample only pre-fills the form.
  }

  function reset() {
    setValues({ ...EMPTY_PREDICT_FORM })
    setErrors({})
    setResult(null)
    setFormError(null)
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (submitting) return // duplicate-submit prevention

    const { errors: fieldErrors, request } = validatePredictForm(values)
    setErrors(fieldErrors)
    if (!request) {
      setResult(null)
      return
    }

    setSubmitting(true)
    setFormError(null)
    try {
      const prediction = await postPredict(request)
      setResult(prediction)
    } catch (error) {
      const described = describeError(error)
      setResult(null)
      setFormError({
        title: described.kind === 'http' && described.status === 422 ? 'The backend rejected the input' : 'Assessment could not be completed',
        message: described.message,
        status: described.status,
      })
      // HTTP 422 field mapping: mark the fields the backend named.
      if (described.kind === 'http' && described.fields && described.fields.length > 0) {
        const backendErrors: PredictFormErrors = {}
        for (const field of described.fields) {
          if (field in EMPTY_PREDICT_FORM) {
            backendErrors[field as keyof PredictFormValues] = { message: described.message }
          }
        }
        if (Object.keys(backendErrors).length > 0) setErrors(backendErrors)
      }
    } finally {
      setSubmitting(false)
    }
  }

  const hasErrors = Object.values(errors).some(Boolean)

  return (
    <AppShell
      pageTitle="Machine Health Assessment"
      breadcrumbs={['MAINTAIN AI', 'Failure Prediction']}
    >
      <div className="space-y-6">
        <p className="max-w-3xl text-body text-muted">
          Enter the six process parameters of a machine record and submit an assessment. The
          request goes to the FastAPI backend, which loads the checksum-verified Decision Tree
          once at startup and persists every successful assessment. This page never computes a
          substitute prediction locally.
        </p>

        <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
          {/* ---------------- Left: input form ---------------- */}
          <Card>
            <CardHeader>
              <CardTitle>Machine input</CardTitle>
              <CardDescription>
                Six parameters, exactly as the model was trained to read them. Units are shown per field.
              </CardDescription>
            </CardHeader>
            <CardBody>
              <form onSubmit={handleSubmit} noValidate aria-label="Machine health assessment form">
                <div className="space-y-4">
                  <SelectField
                    label="Machine type"
                    value={values.machine_type}
                    onChange={(e) => setField('machine_type', e.target.value)}
                    error={errors.machine_type?.message}
                    hint="L = Low quality variant · M = Medium · H = High (as recorded in the dataset)"
                  >
                    <option value="">Select type…</option>
                    <option value="L">L — Low quality variant</option>
                    <option value="M">M — Medium quality variant</option>
                    <option value="H">H — High quality variant</option>
                  </SelectField>

                  <TextField
                    label="Air temperature"
                    unit="kelvin [K]"
                    type="inputmode-decimal"
                    value={values.air_temperature}
                    onChange={(e) => setField('air_temperature', e.target.value)}
                    error={errors.air_temperature?.message}
                    hint={trainingRangeHint('air_temperature', stats?.['Air temperature [K]']) ?? 'Ambient temperature in kelvin; must be greater than 0 K.'}
                  />
                  <TextField
                    label="Process temperature"
                    unit="kelvin [K]"
                    type="inputmode-decimal"
                    value={values.process_temperature}
                    onChange={(e) => setField('process_temperature', e.target.value)}
                    error={errors.process_temperature?.message}
                    hint={trainingRangeHint('process_temperature', stats?.['Process temperature [K]']) ?? 'Process (tool) temperature in kelvin; must be greater than 0 K.'}
                  />
                  <TextField
                    label="Rotational speed"
                    unit="rpm"
                    type="inputmode-decimal"
                    value={values.rotational_speed}
                    onChange={(e) => setField('rotational_speed', e.target.value)}
                    error={errors.rotational_speed?.message}
                    hint={trainingRangeHint('rotational_speed', stats?.['Rotational speed [rpm]']) ?? 'Spindle rotational speed in rpm; must be greater than 0.'}
                  />
                  <TextField
                    label="Torque"
                    unit="Nm"
                    type="inputmode-decimal"
                    value={values.torque}
                    onChange={(e) => setField('torque', e.target.value)}
                    error={errors.torque?.message}
                    hint={trainingRangeHint('torque', stats?.['Torque [Nm]']) ?? 'Torque in newton-metres; 0 or more.'}
                  />
                  <TextField
                    label="Tool wear"
                    unit="minutes"
                    type="inputmode-decimal"
                    value={values.tool_wear}
                    onChange={(e) => setField('tool_wear', e.target.value)}
                    error={errors.tool_wear?.message}
                    hint={trainingRangeHint('tool_wear', stats?.['Tool wear [min]']) ?? 'Minutes of tool use at the moment of the process; 0 or more.'}
                  />
                </div>

                <div className="mt-6 flex flex-wrap items-center gap-3">
                  <Button type="submit" loading={submitting}>
                    <Activity aria-hidden="true" className="h-4 w-4" />
                    {submitting ? 'Assessing…' : 'Analyse Machine'}
                  </Button>
                  <Button type="button" variant="secondary" onClick={reset} disabled={submitting}>
                    <RotateCcw aria-hidden="true" className="h-4 w-4" />
                    Reset
                  </Button>
                </div>
              </form>

              {/* Illustrative samples */}
              <div className="mt-6 border-t border-line pt-4">
                <p className="text-caption font-semibold text-ink">
                  Illustrative sample inputs
                  <span className="ml-2 font-normal text-muted">(synthetic examples, labelled as such — not real machine measurements and not expected outcomes)</span>
                </p>
                <div className="mt-2 flex flex-wrap gap-2">
                  {SAMPLE_INPUTS.map((sample, i) => (
                    <Button key={sample.label} type="button" variant="secondary" size="sm" onClick={() => loadSample(i)} disabled={submitting}>
                      {sample.label}
                    </Button>
                  ))}
                </div>
              </div>
            </CardBody>
          </Card>

          {/* ---------------- Right: result panel ---------------- */}
          <div className="space-y-4" aria-live="polite">
            {formError && (
              <Alert
                tone={formError.status === 422 ? 'warning' : 'error'}
                title={formError.title}
              >
                <p>{formError.message}</p>
                {formError.status === 503 && (
                  <p className="mt-1">
                    The model service is unavailable, so no prediction was produced and nothing
                    was saved. This interface never fabricates a substitute result; restore the
                    backend/model artifacts and submit again.
                  </p>
                )}
                {formError.status === 422 && (
                  <p className="mt-1">
                    Invalid requests are never stored in prediction history.
                  </p>
                )}
              </Alert>
            )}

            {result ? (
              <>
                {/* Primary verdict — class from machine_failure, never derived locally */}
                <Card>
                  <CardHeader>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <CardTitle>Assessment result</CardTitle>
                      {result.machine_failure === 1 ? (
                        <Badge tone="critical" dot>Failure predicted</Badge>
                      ) : (
                        <Badge tone="success" dot>No Failure predicted</Badge>
                      )}
                    </div>
                    <CardDescription>
                      Prediction ID {result.prediction_id} · {formatUtcTimestamp(result.created_at)} · model{' '}
                      <span className="font-mono">{result.model_version}</span>
                    </CardDescription>
                  </CardHeader>
                  <CardBody className="space-y-5">
                    <ScoreGauge score={result.failure_score} band={result.risk_band} />

                    <p className="text-micro text-muted">{result.score_terminology}</p>

                    <Alert tone={result.machine_failure === 1 ? 'error' : 'info'} title="How to read this">
                      {result.machine_failure === 1 ? (
                        <>
                          The model flags this machine record as a failure case. Treat this as a
                          prompt for inspection, not as an automated maintenance instruction — the
                          risk band is a heuristic display bucket and the score is uncalibrated.
                        </>
                      ) : (
                        <>
                          No Failure does not guarantee safe operation. The model can miss
                          failures (18 of 68 test failures were missed in the single held-out
                          evaluation), it was trained on synthetic benchmark data, and a low
                          estimated score is not a safety certificate.
                        </>
                      )}
                    </Alert>

                    <div>
                      <h3 className="text-caption font-semibold text-ink">Server-generated maintenance recommendation</h3>
                      <p className="mt-1 text-caption text-muted">{result.recommendation}</p>
                    </div>

                    {result.warnings.length > 0 && (
                      <Alert tone="warning" title="Reliability warnings (out-of-training-range inputs)">
                        <ul className="list-disc space-y-1 pl-4">
                          {result.warnings.map((w) => (
                            <li key={w}>{w}</li>
                          ))}
                        </ul>
                      </Alert>
                    )}
                  </CardBody>
                </Card>

                <Alert tone="info" title="Saved and traceable">
                  This assessment is stored in the backend database and appears under Prediction
                  History. The estimated failure score is an uncalibrated model-estimated
                  probability on the synthetic AI4I 2020 benchmark — not a calibrated real-world
                  failure probability.
                </Alert>
              </>
            ) : (
              <Card aria-live="polite">
                <CardHeader>
                  <CardTitle>{submitting ? 'Assessing machine…' : 'Result'}</CardTitle>
                  <CardDescription>
                    {submitting
                      ? 'The backend is processing the request. This may take a moment; the form is disabled to prevent duplicate submissions.'
                      : 'Awaiting input — submit the form to obtain a real prediction from the backend.'}
                  </CardDescription>
                </CardHeader>
                <CardBody>
                  {submitting ? (
                    <div role="status" aria-label="Prediction in progress" className="space-y-4">
                      <SkeletonText lines={2} />
                      <div className="h-6 w-full rounded-full bg-slate-100" />
                      <SkeletonText lines={3} />
                    </div>
                  ) : hasErrors ? (
                    <Alert tone="warning" title="Check the highlighted fields">
                      Every field must contain a valid value before the backend can be called.
                      Empty input is not treated as zero, and non-finite or out-of-domain values
                      (temperatures and speed must be positive, torque and tool wear cannot be
                      negative) are rejected locally by the same rules the backend enforces.
                    </Alert>
                  ) : (
                    <div className="flex items-start gap-3 rounded-card border border-dashed border-line bg-workspace p-6">
                      <Info aria-hidden="true" className="mt-0.5 h-5 w-5 shrink-0 text-muted" />
                      <div className="text-caption text-muted">
                        <p className="font-medium text-ink">No result yet.</p>
                        <p className="mt-1">
                          Fill the six fields on the left (or load a labelled illustrative sample)
                          and select Analyse Machine. The verdict, estimated score, risk band,
                          model version and any reliability warnings will be rendered here
                          directly from the server response.
                        </p>
                      </div>
                    </div>
                  )}
                </CardBody>
              </Card>
            )}

            {/* Standing honesty note */}
            <Card>
              <CardBody className="text-micro text-muted">
                <p className="font-medium text-ink">Model and score limitations</p>
                <ul className="mt-1 list-disc space-y-1 pl-4">
                  <li>Estimated failure score: uncalibrated model output on synthetic benchmark data.</li>
                  <li>Risk bands (Low &lt; 0.30, Moderate 0.30–&lt;0.70, High ≥ 0.70) are display buckets, not calibrated probabilities.</li>
                  <li>The predicted class always comes from the trained pipeline; it is never derived from the band.</li>
                  <li>Valid values outside the training distribution are accepted and flagged with warnings — they are never clipped or rejected.</li>
                  <li>Feature names come from the approved six-field contract ({FEATURE_LABELS.machine_type}, {FEATURE_LABELS.air_temperature}, …).</li>
                </ul>
              </CardBody>
            </Card>
          </div>
        </div>
      </div>
    </AppShell>
  )
}
