import { useCallback, useRef, useState, type DragEvent } from 'react'
import { Download, FileSpreadsheet, UploadCloud, Trash2 } from 'lucide-react'
import { AppShell } from '@/components/layout/AppShell'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'
import { Button } from '@/components/ui/Button'
import { Card, CardBody, CardDescription, CardHeader, CardTitle } from '@/components/ui/Card'
import { Alert, FailureBadge } from '@/components/ui/Badge'
import { StatTile } from '@/components/ui/StatTile'
import { TBody, THead, TableCaption, TableWrap, Td, Th } from '@/components/ui/Table'
import { EmptyState } from '@/components/ui/States'
import { postPredictBatch, getBatchTemplate } from '@/services/api'
import { describeError } from '@/services/apiClient'
import { describePredictFailure } from '@/utils/predictFailure'
import { formatNumber } from '@/utils/format'
import type { BatchPredictionResponse, BatchRowResult } from '@/types/api'

/**
 * Page — Batch Assessment (Stage 5 approved feature 1).
 *
 * Non-persisting CSV batch predictions through POST /api/predict/batch:
 * - accessible file selection with drag-and-drop;
 * - documented limits: UTF-8 CSV, exact six headers, <= 1 MiB, <= 1000 rows;
 * - downloadable backend-generated sample template;
 * - row-wise result table with failure/no-failure filter;
 * - downloadable results CSV with formula-injection protection;
 * - honest service/validation errors; NOTHING is persisted to history.
 */

const MAX_FILE_BYTES = 1024 * 1024
const ACCEPT = '.csv,text/csv'

type Filter = 'all' | 'failure' | 'no_failure'

interface ClientCsvError {
  code: string
  message: string
}

/** Client-side pre-checks only (the backend re-validates everything). */
function localFileCheck(file: File): ClientCsvError | null {
  if (file.size === 0) {
    return { code: 'empty_file', message: 'The selected file is empty.' }
  }
  if (file.size > MAX_FILE_BYTES) {
    return {
      code: 'file_too_large',
      message: `The file is ${formatNumber(file.size)} bytes. The approved limit is 1 MiB (1,048,576 bytes) per upload.`,
    }
  }
  return null
}

/** Formula-injection-safe CSV cell for the downloadable results file. */
function csvCell(value: string | number): string {
  const text = String(value)
  // Prefix dangerous leading characters per OWASP spreadsheet guidance.
  return /^[=+\-@\t\r]/.test(text) ? `'${text}` : text
}

function buildResultsCsv(batch: BatchPredictionResponse): string {
  const header = [
    'row_number', 'machine_type', 'air_temperature', 'process_temperature',
    'rotational_speed', 'torque', 'tool_wear', 'machine_failure', 'prediction_label',
    'failure_score', 'risk_band', 'model_version', 'warnings',
  ]
  const lines = [header.join(',')]
  for (const row of batch.results) {
    const cells = [
      row.row_number, row.machine_type, row.air_temperature, row.process_temperature,
      row.rotational_speed, row.torque, row.tool_wear, row.machine_failure,
      csvCell(row.prediction_label), row.failure_score, row.risk_band,
      csvCell(row.model_version), csvCell(row.warnings.join('; ')),
    ]
    lines.push(cells.map(csvCell).join(','))
  }
  for (const rowError of batch.errors) {
    const messages = rowError.errors.map((e) => `${e.field}: ${e.message}`).join('; ')
    lines.push([csvCell(`row ${rowError.row_number}`), '', '', '', '', '', '', '', csvCell('validation error'), '', '', '', csvCell(messages)].join(','))
  }
  return lines.join('\r\n') + '\r\n'
}

function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  URL.revokeObjectURL(url)
}

export function BatchPage() {
  useDocumentTitle('Batch Assessment')
  const [file, setFile] = useState<File | null>(null)
  const [dragActive, setDragActive] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [uploadError, setUploadError] = useState<{ title: string; message: string; guidance: string[] } | null>(null)
  const [localError, setLocalError] = useState<ClientCsvError | null>(null)
  const [batch, setBatch] = useState<BatchPredictionResponse | null>(null)
  const [filter, setFilter] = useState<Filter>('all')
  const [templateBusy, setTemplateBusy] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)

  const pickFile = useCallback((incoming: File | null | undefined) => {
    setUploadError(null)
    setBatch(null)
    setLocalError(null)
    if (!incoming) return
    const problem = localFileCheck(incoming)
    if (problem) {
      setFile(null)
      setLocalError(problem)
      return
    }
    setFile(incoming)
  }, [])

  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault()
    setDragActive(false)
    if (uploading) return
    const dropped = event.dataTransfer.files?.[0]
    pickFile(dropped)
  }

  async function handleUpload() {
    if (!file || uploading) return
    setUploading(true)
    setUploadError(null)
    setBatch(null)
    try {
      const response = await postPredictBatch(file)
      setBatch(response)
    } catch (error) {
      const failure = describePredictFailure(error)
      setUploadError({ title: failure.title, message: failure.message, guidance: failure.guidance })
    } finally {
      setUploading(false)
    }
  }

  async function handleTemplateDownload() {
    if (templateBusy) return
    setTemplateBusy(true)
    try {
      const { filename, blob } = await getBatchTemplate()
      downloadBlob(blob, filename)
    } catch (error) {
      const described = describeError(error)
      setUploadError({
        title: 'Template download failed',
        message: described.message,
        guidance: ['The sample template comes from the backend; verify the server is reachable and try again.'],
      })
    } finally {
      setTemplateBusy(false)
    }
  }

  function handleResultsDownload() {
    if (!batch) return
    const csv = buildResultsCsv(batch)
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' })
    const now = new Date()
    const pad = (n: number) => String(n).padStart(2, '0')
    const stamp = `${now.getUTCFullYear()}${pad(now.getUTCMonth() + 1)}${pad(now.getUTCDate())}_${pad(now.getUTCHours())}${pad(now.getUTCMinutes())}${pad(now.getUTCSeconds())}Z`
    downloadBlob(blob, `maintain_ai_batch_results_${stamp}.csv`)
  }

  function reset() {
    setFile(null)
    setBatch(null)
    setUploadError(null)
    setLocalError(null)
    setFilter('all')
    if (inputRef.current) inputRef.current.value = ''
  }

  const visibleRows: BatchRowResult[] = (batch?.results ?? []).filter((r) =>
    filter === 'all' ? true : filter === 'failure' ? r.machine_failure === 1 : r.machine_failure === 0,
  )

  return (
    <AppShell
      pageTitle="Batch Assessment"
      breadcrumbs={['MAINTAIN AI', 'Batch Assessment']}
    >
      <div className="space-y-6">
        <Alert tone="info" title="Non-persisting by design">
          Batch assessments run through the same trained pipeline as single predictions but are
          <strong> never written to Prediction History</strong>. Batch uploads cannot silently
          populate the saved record list. The estimated failure score is uncalibrated on the
          synthetic AI4I 2020 benchmark; risk bands are heuristic display buckets — neither is a
          guarantee about real machinery.
        </Alert>

        <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
          {/* ---------------- Left: upload panel ---------------- */}
          <Card>
            <CardHeader>
              <CardTitle>Upload CSV</CardTitle>
              <CardDescription>
                UTF-8 CSV with exactly the six documented headers. Limits: 1 MiB file, 1000 data
                rows. Missing, unexpected or duplicate headers are rejected.
              </CardDescription>
            </CardHeader>
            <CardBody className="space-y-4">
              <div
                onDragOver={(e) => {
                  e.preventDefault()
                  if (!uploading) setDragActive(true)
                }}
                onDragLeave={() => setDragActive(false)}
                onDrop={onDrop}
                className={`rounded-card border-2 border-dashed p-6 text-center transition-colors ${
                  dragActive ? 'border-teal-500 bg-teal-50/60' : 'border-line bg-workspace'
                }`}
              >
                <UploadCloud aria-hidden="true" className="mx-auto h-8 w-8 text-muted" />
                <p className="mt-2 text-caption text-ink">
                  Drag a CSV here, or choose a file below
                </p>
                <p className="mt-1 text-micro text-muted">
                  Requirements: UTF-8 text, comma-separated, exact headers machine_type,
                  air_temperature, process_temperature, rotational_speed, torque, tool_wear.
                </p>
                <label className="mt-3 inline-block cursor-pointer">
                  <span className="sr-only">Choose a CSV file to assess</span>
                  <input
                    ref={inputRef}
                    type="file"
                    accept={ACCEPT}
                    className="block w-64 cursor-pointer rounded-control border border-line bg-white text-caption file:mr-3 file:rounded-control file:border-0 file:bg-teal-700 file:px-3 file:py-1.5 file:text-caption file:font-medium file:text-white"
                    onChange={(e) => pickFile(e.target.files?.[0])}
                    disabled={uploading}
                  />
                </label>
                {file && (
                  <p className="mt-3 text-caption text-ink" aria-live="polite">
                    Selected: <span className="font-medium">{file.name}</span>{' '}
                    <span className="text-muted">({formatNumber(file.size)} bytes)</span>
                  </p>
                )}
              </div>

              {localError && (
                <Alert tone="warning" title={localError.code === 'file_too_large' ? 'File too large' : 'File problem'}>
                  <p>{localError.message}</p>
                  <p className="mt-1">Nothing was uploaded; the backend was not contacted.</p>
                </Alert>
              )}

              <div className="flex flex-wrap items-center gap-3">
                <Button onClick={handleUpload} loading={uploading} disabled={!file}>
                  <FileSpreadsheet aria-hidden="true" className="h-4 w-4" />
                  {uploading ? 'Processing…' : 'Upload and assess'}
                </Button>
                <Button variant="secondary" onClick={reset} disabled={uploading}>
                  <Trash2 aria-hidden="true" className="h-4 w-4" />
                  Clear
                </Button>
                <Button variant="secondary" onClick={handleTemplateDownload} loading={templateBusy}>
                  <Download aria-hidden="true" className="h-4 w-4" />
                  Sample template
                </Button>
              </div>

              <p className="text-micro text-muted">
                The sample template contains the six documented headers plus four clearly-labelled
                illustrative rows (synthetic example values — not real machine measurements and not
                expected outcomes). It is itself a valid upload for a quick trial.
              </p>

              {uploadError && (
                <Alert tone="error" title={uploadError.title}>
                  <p>{uploadError.message}</p>
                  <ul className="mt-2 list-disc space-y-1 pl-4 text-caption">
                    {uploadError.guidance.map((line) => (
                      <li key={line}>{line}</li>
                    ))}
                  </ul>
                </Alert>
              )}

              {uploading && (
                <div role="status" aria-label="Batch processing in progress" className="rounded-card border border-line bg-workspace p-4 text-caption text-muted">
                  Uploading and processing the CSV on the backend. Rows are predicted one by one by
                  the same checksum-verified model; large batches may take a few seconds.
                </div>
              )}
            </CardBody>
          </Card>

          {/* ---------------- Right: results ---------------- */}
          <div className="space-y-4" aria-live="polite">
            {!batch && !uploading && (
              <Card>
                <CardBody>
                  <EmptyState
                    title="No batch results yet"
                    description="Upload a CSV to obtain row-wise predictions. Results are shown here with per-row outcomes, validation errors and downloadable CSV output."
                  />
                </CardBody>
              </Card>
            )}

            {batch && (
              <>
                <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
                  <StatTile label="Rows received" value={formatNumber(batch.total_data_rows)} />
                  <StatTile label="Predicted" value={formatNumber(batch.valid_rows)} tone="teal" />
                  <StatTile
                    label="Rejected rows"
                    value={formatNumber(batch.invalid_rows)}
                    tone={batch.invalid_rows > 0 ? 'critical' : 'default'}
                  />
                  <StatTile label="Persisted records" value="0" sub="Batch never writes to history" />
                </div>

                <Card>
                  <CardHeader>
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <CardTitle>Batch results</CardTitle>
                      <label className="flex items-center gap-2 text-caption">
                        <span className="text-muted">Show</span>
                        <select
                          aria-label="Filter batch results by predicted class"
                          value={filter}
                          onChange={(e) => setFilter(e.target.value as Filter)}
                          className="rounded-control border border-line bg-white px-2 py-1.5 text-caption"
                        >
                          <option value="all">All rows</option>
                          <option value="failure">Failure predicted</option>
                          <option value="no_failure">No failure predicted</option>
                        </select>
                      </label>
                    </div>
                    <CardDescription>
                      Model {batch.model_version} · {formatNumber(batch.valid_rows)} successful
                      predictions · {formatNumber(batch.invalid_rows)} rejected rows
                    </CardDescription>
                  </CardHeader>
                  <CardBody className="px-0 py-0">
                    {visibleRows.length === 0 ? (
                      <EmptyState
                        title={
                          filter === 'all'
                            ? 'No predicted rows'
                            : filter === 'failure'
                              ? 'No rows predicted as Failure'
                              : 'No rows predicted as No Failure'
                        }
                        description={
                          batch.results.length === 0
                            ? 'Every uploaded row was rejected; see the validation errors below.'
                            : 'Change the filter to see the other rows.'
                        }
                      />
                    ) : (
                      <TableWrap>
                        <TableCaption>
                          Row-wise batch outcomes. Predicted classes come from the trained
                          pipeline; scores are uncalibrated model-estimated probabilities on the
                          synthetic benchmark; risk bands are heuristic display buckets.
                        </TableCaption>
                        <THead>
                          <tr>
                            <Th>Row</Th>
                            <Th>Type</Th>
                            <Th align="right">Air K</Th>
                            <Th align="right">Process K</Th>
                            <Th align="right">RPM</Th>
                            <Th align="right">Torque Nm</Th>
                            <Th align="right">Wear min</Th>
                            <Th>Prediction</Th>
                            <Th align="right">Score</Th>
                            <Th>Band</Th>
                            <Th>Warnings</Th>
                          </tr>
                        </THead>
                        <TBody>
                          {visibleRows.map((row) => (
                            <tr key={row.row_number}>
                              <Td mono>{row.row_number}</Td>
                              <Td mono>{row.machine_type}</Td>
                              <Td align="right" mono>{row.air_temperature}</Td>
                              <Td align="right" mono>{row.process_temperature}</Td>
                              <Td align="right" mono>{formatNumber(row.rotational_speed)}</Td>
                              <Td align="right" mono>{row.torque}</Td>
                              <Td align="right" mono>{formatNumber(row.tool_wear)}</Td>
                              <Td>
                                <FailureBadge machineFailure={row.machine_failure} />
                              </Td>
                              <Td align="right" mono>{row.failure_score.toFixed(4)}</Td>
                              <Td>{row.risk_band}</Td>
                              <Td>
                                {row.warnings.length === 0 ? (
                                  <span className="text-micro text-muted">—</span>
                                ) : (
                                  <span className="text-micro text-warning" title={row.warnings.join('; ')}>
                                    {row.warnings.length} warning{row.warnings.length > 1 ? 's' : ''}
                                  </span>
                                )}
                              </Td>
                            </tr>
                          ))}
                        </TBody>
                      </TableWrap>
                    )}
                  </CardBody>
                </Card>

                {batch.errors.length > 0 && (
                  <Card>
                    <CardHeader>
                      <CardTitle>Validation errors ({batch.errors.length} rows)</CardTitle>
                      <CardDescription>
                        Actionable per-row errors. Valid rows were still predicted — batch results
                        are row-wise.
                      </CardDescription>
                    </CardHeader>
                    <CardBody className="px-0 py-0">
                      <TableWrap>
                        <THead>
                          <tr>
                            <Th>Row</Th>
                            <Th>Field</Th>
                            <Th>Code</Th>
                            <Th>Message</Th>
                          </tr>
                        </THead>
                        <TBody>
                          {batch.errors.flatMap((rowError) =>
                            rowError.errors.map((e, i) => (
                              <tr key={`${rowError.row_number}-${i}`}>
                                <Td mono>{rowError.row_number}</Td>
                                <Td mono>{e.field}</Td>
                                <Td mono>{e.code}</Td>
                                <Td>{e.message}</Td>
                              </tr>
                            )),
                          )}
                        </TBody>
                      </TableWrap>
                    </CardBody>
                  </Card>
                )}

                <div className="flex flex-wrap items-center gap-3">
                  <Button onClick={handleResultsDownload}>
                    <Download aria-hidden="true" className="h-4 w-4" />
                    Download results CSV
                  </Button>
                  <p className="text-micro text-muted">
                    The download is protected against spreadsheet formula injection (text cells
                    starting with =, +, - or @ are prefixed with an apostrophe).
                  </p>
                </div>

                <p className="text-micro text-muted">{batch.scope_note}</p>
              </>
            )}
          </div>
        </div>
      </div>
    </AppShell>
  )
}
