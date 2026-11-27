import { useCallback, useEffect, useRef, useState } from 'react'
import { Pause, Play, RotateCcw, Square } from 'lucide-react'
import { AppShell } from '@/components/layout/AppShell'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'
import { useApiQuery } from '@/hooks/useApiQuery'
import { Button } from '@/components/ui/Button'
import { Card, CardBody, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card'
import { Alert, Badge, FailureBadge } from '@/components/ui/Badge'
import { ScoreGauge } from '@/components/ui/ScoreGauge'
import { SkeletonText } from '@/components/ui/Skeleton'
import { ErrorState, EmptyState } from '@/components/ui/States'
import { TBody, THead, TableCaption, TableWrap, Td, Th } from '@/components/ui/Table'
import { getReplayMeta, getReplayRecord } from '@/services/api'
import { formatNumber } from '@/utils/format'
import type { ReplayRecord } from '@/types/api'

/**
 * Page — Simulated Machine Monitoring (Stage 5 approved feature 2).
 *
 * EXPLICITLY SIMULATED replay of actual training-partition records from the
 * official AI4I 2020 dataset, served read-only by the backend and scored by
 * the same trained pipeline as every other assessment:
 * - permanent SIMULATED DATA labelling (never presented as live monitoring);
 * - Start / Pause / Resume / Reset controls with adjustable replay speed;
 * - strictly sequential requests (no overlap, no uncontrolled polling);
 * - all in-flight requests are aborted on unmount or reset;
 * - replay assessments are never persisted to Prediction History;
 * - honest loading / error / completed-sequence states;
 * - no claim of future failure times, sensor connectivity, machine control
 *   or guaranteed safety anywhere on this page.
 */

type Phase = 'idle' | 'playing' | 'paused' | 'completed' | 'error'

const SPEEDS = [
  { label: 'Slow (1 record / 2s)', value: 2000 },
  { label: 'Normal (1 record / 1s)', value: 1000 },
  { label: 'Fast (1 record / 0.4s)', value: 400 },
] as const

const MAX_RECENT = 12
const MAX_EVENTS = 30

interface ReplayEvent {
  key: string
  recordIndex: number
  udi: number
  text: string
  kind: 'warning' | 'failure'
}

export function MonitoringPage() {
  useDocumentTitle('Simulated Monitoring')
  const meta = useApiQuery((signal) => getReplayMeta({ signal }), [])

  const [phase, setPhase] = useState<Phase>('idle')
  const [current, setCurrent] = useState<ReplayRecord | null>(null)
  const [recent, setRecent] = useState<ReplayRecord[]>([])
  const [events, setEvents] = useState<ReplayEvent[]>([])
  const [speed, setSpeed] = useState<number>(SPEEDS[1].value)
  const [loadError, setLoadError] = useState<string | null>(null)

  // Refs mirror the mutable runtime state so the async loop never goes stale
  // and requests can never overlap (the next fetch is scheduled only after
  // the previous one settles).
  const phaseRef = useRef<Phase>('idle')
  const indexRef = useRef(0)
  const totalRef = useRef<number | null>(null)
  const abortRef = useRef<AbortController | null>(null)
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null)
  const speedRef = useRef<number>(SPEEDS[1].value)

  const setPhaseBoth = useCallback((next: Phase) => {
    phaseRef.current = next
    setPhase(next)
  }, [])

  const clearTimer = useCallback(() => {
    if (timerRef.current !== null) {
      clearTimeout(timerRef.current)
      timerRef.current = null
    }
  }, [])

  const stopNetwork = useCallback(() => {
    clearTimer()
    abortRef.current?.abort()
    abortRef.current = null
  }, [clearTimer])

  // Hard guarantee: leaving the page (or losing the meta query) stops every
  // in-flight replay request and timer.
  useEffect(() => {
    return () => {
      stopNetwork()
    }
  }, [stopNetwork])

  const step = useCallback(async () => {
    if (phaseRef.current !== 'playing') return
    const total = totalRef.current
    if (total === null) return
    const index = indexRef.current
    if (index >= total) {
      setPhaseBoth('completed')
      return
    }

    abortRef.current?.abort()
    const controller = new AbortController()
    abortRef.current = controller
    try {
      const record = await getReplayRecord(index, { signal: controller.signal })
      if (controller.signal.aborted || phaseRef.current !== 'playing') return

      setCurrent(record)
      setRecent((prev) => [record, ...prev].slice(0, MAX_RECENT))

      if (record.inference.machine_failure === 1 || record.inference.warnings.length > 0) {
        setEvents((prev) => {
          const text =
            record.inference.machine_failure === 1
              ? `Failure predicted (score ${record.inference.failure_score.toFixed(4)}, band ${record.inference.risk_band})`
              : record.inference.warnings.join(' · ')
          const event: ReplayEvent = {
            key: `${record.index}-${record.source.dataset_row_udi}`,
            recordIndex: record.index,
            udi: record.source.dataset_row_udi,
            text,
            kind: record.inference.machine_failure === 1 ? 'failure' : 'warning',
          }
          return [event, ...prev].slice(0, MAX_EVENTS)
        })
      }

      indexRef.current = index + 1
      if (indexRef.current >= total) {
        setPhaseBoth('completed')
        return
      }
      clearTimer()
      timerRef.current = setTimeout(() => {
        void step()
      }, speedRef.current)
    } catch (error) {
      if (controller.signal.aborted || phaseRef.current !== 'playing') return
      if (error instanceof DOMException && error.name === 'AbortError') return
      setLoadError(
        error instanceof Error
          ? error.message
          : 'The replay request failed for an unexpected reason.',
      )
      setPhaseBoth('error')
    }
  }, [clearTimer, setPhaseBoth])

  function start() {
    if (phase === 'playing' || meta.data === null) return
    stopNetwork()
    indexRef.current = 0
    setCurrent(null)
    setRecent([])
    setEvents([])
    setLoadError(null)
    totalRef.current = meta.data.total_records
    speedRef.current = speed
    setPhaseBoth('playing')
    void step()
  }

  function pause() {
    if (phase !== 'playing') return
    clearTimer()
    setPhaseBoth('paused')
    // An in-flight request is allowed to finish (its result is shown) but no
    // further request is scheduled while paused.
  }

  function resume() {
    if (phase !== 'paused') return
    speedRef.current = speed
    setPhaseBoth('playing')
    void step()
  }

  function reset() {
    stopNetwork()
    indexRef.current = 0
    totalRef.current = meta.data?.total_records ?? null
    setCurrent(null)
    setRecent([])
    setEvents([])
    setLoadError(null)
    setPhaseBoth('idle')
  }

  function changeSpeed(value: number) {
    setSpeed(value)
    speedRef.current = value
  }

  const total = meta.data?.total_records ?? 0
  const played = current ? current.index + 1 : 0
  const progressPct = total > 0 ? Math.round((played / total) * 100) : 0

  return (
    <AppShell
      pageTitle="Simulated Monitoring"
      breadcrumbs={['MAINTAIN AI', 'Simulated Monitoring']}
      actions={<Badge tone="warning" dot>SIMULATED DATA</Badge>}
    >
      <div className="space-y-6">
        {/* Permanent simulated-data disclosure — always visible, not dismissible */}
        <Alert tone="warning" title="SIMULATED DATA — this is not live industrial monitoring">
          <p>
            This page replays a documented sequence of actual records from the TRAINING partition
            of the official AI4I 2020 synthetic benchmark dataset, in original file order. It is
            NOT live sensor monitoring, NOT a chronological history of one physical machine and
            NOT a forecast of future failures. Replay assessments are computed by the same trained
            pipeline as single predictions and are never persisted to Prediction History. No claim
            is made about exact future failure times, real sensor connectivity, automated machine
            control or guaranteed machine safety.
          </p>
        </Alert>

        {meta.loading && (
          <Card>
            <CardBody>
              <SkeletonText lines={6} />
            </CardBody>
          </Card>
        )}

        {meta.error && (
          <Card>
            <CardBody>
              <ErrorState
                error={meta.error}
                retry={meta.refetch}
                title="Simulated replay unavailable"
              />
            </CardBody>
          </Card>
        )}

        {meta.data && (
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,7fr)_minmax(0,5fr)]">
            {/* ------------- Left: live record panel ------------- */}
            <Card>
              <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <CardTitle>Replay record</CardTitle>
                  <Badge tone={phase === 'playing' ? 'teal' : phase === 'error' ? 'critical' : 'neutral'}>
                    {phase === 'idle' && 'Ready'}
                    {phase === 'playing' && 'Replaying'}
                    {phase === 'paused' && 'Paused'}
                    {phase === 'completed' && 'Sequence completed'}
                    {phase === 'error' && 'Stopped (error)'}
                  </Badge>
                </div>
                <CardDescription>
                  {phase === 'idle'
                    ? `Press Start to replay ${formatNumber(total)} training-partition records through the model (${meta.data.model_version}).`
                    : `Record ${formatNumber(played)} of ${formatNumber(total)} · source dataset row UDI ${current?.source.dataset_row_udi ?? '—'} · training partition`}
                </CardDescription>
              </CardHeader>
              <CardBody className="space-y-5">
                {/* Controls */}
                <div className="flex flex-wrap items-center gap-3">
                  {phase === 'idle' || phase === 'completed' || phase === 'error' ? (
                    <Button onClick={start} disabled={meta.loading}>
                      <Play aria-hidden="true" className="h-4 w-4" />
                      Start
                    </Button>
                  ) : phase === 'paused' ? (
                    <Button onClick={resume}>
                      <Play aria-hidden="true" className="h-4 w-4" />
                      Resume
                    </Button>
                  ) : (
                    <Button onClick={pause} variant="secondary">
                      <Pause aria-hidden="true" className="h-4 w-4" />
                      Pause
                    </Button>
                  )}
                  <Button variant="secondary" onClick={reset} disabled={phase === 'idle'}>
                    <RotateCcw aria-hidden="true" className="h-4 w-4" />
                    Reset
                  </Button>
                  <label className="ml-auto flex items-center gap-2 text-caption">
                    <span className="text-muted">Speed</span>
                    <select
                      aria-label="Replay speed"
                      value={speed}
                      onChange={(e) => changeSpeed(Number(e.target.value))}
                      className="rounded-control border border-line bg-white px-2 py-1.5 text-caption"
                    >
                      {SPEEDS.map((s) => (
                        <option key={s.value} value={s.value}>
                          {s.label}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>

                {/* Progress */}
                <div>
                  <div
                    className="h-2 w-full overflow-hidden rounded-full bg-slate-100"
                    role="progressbar"
                    aria-valuemin={0}
                    aria-valuemax={total}
                    aria-valuenow={played}
                    aria-label="Replay progress"
                  >
                    <div
                      className="h-full rounded-full bg-teal-600 transition-all duration-500 motion-reduce:transition-none"
                      style={{ width: `${progressPct}%` }}
                    />
                  </div>
                  <p className="mt-1 text-micro text-muted">
                    {progressPct}% of the sequence · sequence: {meta.data.sequence}
                  </p>
                </div>

                {/* Loading / error / completed states */}
                {phase === 'error' && (
                  <Alert tone="error" title="Replay stopped by an error">
                    <p>{loadError}</p>
                    <p className="mt-1">
                      The replay stopped honestly — no substitute record is shown. Press Start to
                      restart from the beginning.
                    </p>
                  </Alert>
                )}
                {phase === 'completed' && (
                  <Alert tone="info" title="Replay sequence completed">
                    All {formatNumber(total)} training-partition records have been replayed. Press
                    Start to replay the sequence again, or Reset to clear the panel.
                  </Alert>
                )}

                {/* Current record */}
                {phase === 'idle' && current === null && (
                  <EmptyState
                    title="No replay running"
                    description="Start the simulated replay to watch actual dataset records flow through the trained model. The readings below are historical benchmark data, not live sensors."
                  />
                )}
                {current === null && phase !== 'idle' && (
                  <div role="status" aria-label="Fetching next replay record" className="rounded-card border border-line bg-workspace p-6">
                    <SkeletonText lines={4} />
                  </div>
                )}
                {current && (
                  <div className="space-y-4">
                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                      <Reading label="Machine type" value={current.inputs.machine_type} />
                      <Reading label="Air temperature" value={`${current.inputs.air_temperature} K`} />
                      <Reading label="Process temperature" value={`${current.inputs.process_temperature} K`} />
                      <Reading label="Rotational speed" value={`${formatNumber(current.inputs.rotational_speed)} rpm`} />
                      <Reading label="Torque" value={`${current.inputs.torque} Nm`} />
                      <Reading label="Tool wear" value={`${formatNumber(current.inputs.tool_wear)} min`} />
                    </div>

                    <div className="rounded-card border border-line bg-workspace p-4">
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <div className="flex items-center gap-3">
                          <FailureBadge machineFailure={current.inference.machine_failure} />
                          <span className="text-caption text-muted">
                            band <strong>{current.inference.risk_band}</strong> (heuristic) ·
                            score <span className="font-mono">{current.inference.failure_score.toFixed(4)}</span>
                          </span>
                        </div>
                        <span className="text-micro text-muted">
                          dataset recorded label: {current.recorded.machine_failure === 1 ? 'failure' : 'no failure'} (transparency only)
                        </span>
                      </div>
                      <div className="mt-3">
                        <ScoreGauge
                          score={current.inference.failure_score}
                          band={current.inference.risk_band}
                        />
                      </div>
                      {current.inference.warnings.length > 0 && (
                        <ul className="mt-2 list-disc pl-4 text-micro text-muted">
                          {current.inference.warnings.map((w) => (
                            <li key={w}>{w}</li>
                          ))}
                        </ul>
                      )}
                    </div>
                  </div>
                )}
              </CardBody>
            </Card>

            {/* ------------- Right: recent measurements + events ------------- */}
            <div className="space-y-4" aria-live="polite">
              <Card>
                <CardHeader>
                  <CardTitle>Recent replay measurements</CardTitle>
                  <CardDescription>
                    Last {Math.min(recent.length, MAX_RECENT)} replayed records, newest first.
                  </CardDescription>
                </CardHeader>
                <CardBody className="px-0 py-0">
                  {recent.length === 0 ? (
                    <EmptyState
                      title="Nothing replayed yet"
                      description="Measurements appear here as the simulated replay progresses."
                    />
                  ) : (
                    <TableWrap>
                      <TableCaption>
                        Actual dataset readings with the model's live inference for each record.
                      </TableCaption>
                      <THead>
                        <tr>
                          <Th>#</Th>
                          <Th>UDI</Th>
                          <Th>Type</Th>
                          <Th align="right">RPM</Th>
                          <Th align="right">Torque</Th>
                          <Th align="right">Wear</Th>
                          <Th>Prediction</Th>
                        </tr>
                      </THead>
                      <TBody>
                        {recent.map((r) => (
                          <tr key={`${r.index}-${r.source.dataset_row_udi}`}>
                            <Td mono>{r.index + 1}</Td>
                            <Td mono>{r.source.dataset_row_udi}</Td>
                            <Td mono>{r.inputs.machine_type}</Td>
                            <Td align="right" mono>{formatNumber(r.inputs.rotational_speed)}</Td>
                            <Td align="right" mono>{r.inputs.torque}</Td>
                            <Td align="right" mono>{formatNumber(r.inputs.tool_wear)}</Td>
                            <Td>
                              <FailureBadge machineFailure={r.inference.machine_failure} />
                            </Td>
                          </tr>
                        ))}
                      </TBody>
                    </TableWrap>
                  )}
                </CardBody>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Prediction warning events</CardTitle>
                  <CardDescription>
                    Records where the model predicted Failure or raised reliability warnings.
                  </CardDescription>
                </CardHeader>
                <CardBody>
                  {events.length === 0 ? (
                    <p className="text-caption text-muted" role="status">
                      No warning events yet. Events appear here as soon as the model flags a
                      record or reports out-of-range inputs.
                    </p>
                  ) : (
                    <ul className="space-y-2" aria-label="Prediction warning events">
                      {events.map((event) => (
                        <li
                          key={event.key}
                          className={`flex items-start gap-2 rounded-control border p-2 text-caption ${
                            event.kind === 'failure'
                              ? 'border-red-200 bg-red-50 text-red-900'
                              : 'border-amber-200 bg-amber-50 text-amber-900'
                          }`}
                        >
                          <Square aria-hidden="true" className="mt-0.5 h-3 w-3 shrink-0" />
                          <span>
                            <span className="font-mono">#{event.recordIndex + 1}</span> (UDI{' '}
                            <span className="font-mono">{event.udi}</span>) — {event.text}
                          </span>
                        </li>
                      ))}
                    </ul>
                  )}
                </CardBody>
              </Card>

              <p className="text-micro text-muted">{meta.data.scope_note}</p>
              <p className="text-micro text-muted">{meta.data.provenance_note}</p>
            </div>
          </div>
        )}
      </div>
    </AppShell>
  )
}

function Reading({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-control border border-line bg-white p-3">
      <p className="text-micro font-semibold uppercase tracking-wide text-muted">{label}</p>
      <p className="mt-1 font-mono text-body text-ink">{value}</p>
    </div>
  )
}
