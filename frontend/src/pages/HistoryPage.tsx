import { useMemo, useState } from 'react'
import { Download, RefreshCw } from 'lucide-react'
import { AppShell } from '@/components/layout/AppShell'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'
import { useApiQuery, type ApiQueryState } from '@/hooks/useApiQuery'
import { getPredictions, exportPredictionsCsv } from '@/services/api'
import { Card, CardBody, CardHeader, CardTitle, CardDescription } from '@/components/ui/Card'
import { Button } from '@/components/ui/Button'
import { Badge, FailureBadge, Alert } from '@/components/ui/Badge'
import { THead, TBody, Th, Td, TableWrap } from '@/components/ui/Table'
import { SkeletonTable } from '@/components/ui/Skeleton'
import { ErrorState, EmptyState } from '@/components/ui/States'
import { Dialog } from '@/components/ui/Dialog'
import { TextField, SelectField } from '@/components/ui/Input'
import { formatUtcTimestamp, formatNumber, truncate } from '@/utils/format'
import { riskBandTone } from '@/utils/riskBand'
import type { PredictionListParams, PredictionRecord, PredictionsPage } from '@/types/api'

const PAGE_SIZES = [10, 20, 50, 100]

type ClassFilter = 'all' | 'failure' | 'no_failure'

/**
 * Page 5 — Prediction History.
 * Backend-backed pagination (limit/offset, newest first with id
 * tie-breaker), machine_failure filtering, CSV export of the *same filtered
 * set* (the export endpoint supports the machine_failure filter only —
 * pagination parameters are intentionally not sent), details dialog, and
 * clearly-labelled page-only client search.
 */
export function HistoryPage() {
  useDocumentTitle('Prediction History')

  const [pageSize, setPageSize] = useState(20)
  const [page, setPage] = useState(0) // zero-based offset in pages
  const [classFilter, setClassFilter] = useState<ClassFilter>('all')
  const [pageSearch, setPageSearch] = useState('') // client-side, loaded page only
  const [detail, setDetail] = useState<PredictionRecord | null>(null)
  const [exporting, setExporting] = useState(false)
  const [exportMessage, setExportMessage] = useState<{ tone: 'success' | 'error'; text: string } | null>(null)

  const params: PredictionListParams = useMemo(
    () => ({
      limit: pageSize,
      offset: page * pageSize,
      machine_failure: classFilter === 'all' ? undefined : classFilter === 'failure' ? 1 : 0,
    }),
    [pageSize, page, classFilter],
  )

  const history: ApiQueryState<PredictionsPage> = useApiQuery(
    (signal) => getPredictions(params, { signal }),
    [params.limit, params.offset, params.machine_failure],
  )

  const items = useMemo(() => history.data?.items ?? [], [history.data])
  const filteredItems = useMemo(() => {
    const q = pageSearch.trim().toLowerCase()
    if (q.length === 0) return items
    return items.filter((it) =>
      [
        String(it.id),
        it.machine_type,
        String(it.failure_score),
        it.risk_band,
        it.model_version,
        it.machine_failure === 1 ? 'failure' : 'no failure',
      ]
        .join(' ')
        .toLowerCase()
        .includes(q),
    )
  }, [items, pageSearch])

  const total = history.data?.total ?? 0
  const totalPages = Math.max(1, Math.ceil(total / pageSize))

  async function handleExport() {
    if (exporting) return
    setExporting(true)
    setExportMessage(null)
    try {
      const { filename, blob } = await exportPredictionsCsv({
        machine_failure: params.machine_failure,
      })
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = filename
      document.body.appendChild(a)
      a.click()
      a.remove()
      URL.revokeObjectURL(url)
      setExportMessage({
        tone: 'success',
        text: `Exported "${filename}" from the backend (${classFilter === 'failure' ? 'failure records only' : classFilter === 'no_failure' ? 'no-failure records only' : 'all records'}). The CSV was sanitized by the backend against spreadsheet formula injection.`,
      })
    } catch (error) {
      const message = error instanceof Error ? error.message : 'Export failed.'
      setExportMessage({ tone: 'error', text: `CSV export failed: ${message}` })
    } finally {
      setExporting(false)
    }
  }

  return (
    <AppShell pageTitle="Prediction History" breadcrumbs={['MAINTAIN AI', 'Prediction History']}>
      <div className="space-y-4">
        <p className="max-w-3xl text-body text-muted">
          Every successful assessment submitted through this application is stored by the backend
          and listed here newest first (ordering: <span className="font-mono">{history.data?.ordering ?? 'created_at DESC, id DESC'}</span>).
          Invalid requests are never stored.
        </p>

        {/* Toolbar */}
        <Card>
          <CardBody className="flex flex-wrap items-end gap-4">
            <div className="w-40">
              <SelectField
                label="Prediction class"
                value={classFilter}
                onChange={(e) => {
                  setClassFilter(e.target.value as ClassFilter)
                  setPage(0)
                }}
                aria-label="Filter by prediction class"
              >
                <option value="all">All predictions</option>
                <option value="failure">Failure only</option>
                <option value="no_failure">No failure only</option>
              </SelectField>
            </div>
            <div className="w-36">
              <SelectField
                label="Page size"
                value={String(pageSize)}
                onChange={(e) => {
                  setPageSize(Number(e.target.value))
                  setPage(0)
                }}
                aria-label="Rows per page"
              >
                {PAGE_SIZES.map((size) => (
                  <option key={size} value={size}>{size} per page</option>
                ))}
              </SelectField>
            </div>
            <div className="w-56">
              <TextField
                label="Search this page"
                type="text"
                value={pageSearch}
                onChange={(e) => setPageSearch(e.target.value)}
                hint="Filters the currently loaded page only — not the full history (no server-side search endpoint in the approved contract)."
              />
            </div>
            <div className="ml-auto flex items-center gap-2">
              <Button variant="secondary" size="md" onClick={history.refetch} loading={history.loading}>
                <RefreshCw aria-hidden="true" className="h-4 w-4" />
                Refresh
              </Button>
              <Button variant="primary" size="md" onClick={handleExport} loading={exporting}>
                <Download aria-hidden="true" className="h-4 w-4" />
                Export CSV
              </Button>
            </div>
          </CardBody>
        </Card>

        {exportMessage && (
          <Alert tone={exportMessage.tone === 'success' ? 'success' : 'error'}>
            {exportMessage.text}
          </Alert>
        )}

        {/* Table */}
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <CardTitle>Saved assessments</CardTitle>
              <Badge tone="neutral">
                {formatNumber(total)} record{total === 1 ? '' : 's'} in the database
              </Badge>
            </div>
            <CardDescription>
              Click a row for full details, warnings and the server-generated recommendation.
            </CardDescription>
          </CardHeader>

          {history.loading ? (
            <SkeletonTable rows={6} />
          ) : history.error ? (
            <ErrorState error={history.error} retry={history.refetch} title="History unavailable" />
          ) : items.length === 0 ? (
            <EmptyState
              title={classFilter === 'all' ? 'No predictions yet' : 'No records match this filter'}
              description={
                classFilter === 'all'
                  ? 'Assessments you submit on the Failure Prediction page are stored in the backend database and appear here.'
                  : `No ${classFilter === 'failure' ? 'Failure' : 'No failure'} records exist yet. Change the filter or submit new assessments.`
              }
            />
          ) : (
            <CardBody className="px-0 py-0">
              <TableWrap>
                <THead>
                  <tr>
                    <Th>ID</Th>
                    <Th>Time (UTC)</Th>
                    <Th>Type</Th>
                    <Th align="right">Air [K]</Th>
                    <Th align="right">Proc [K]</Th>
                    <Th align="right">Speed [rpm]</Th>
                    <Th align="right">Torque [Nm]</Th>
                    <Th align="right">Wear [min]</Th>
                    <Th>Class</Th>
                    <Th align="right">Score</Th>
                    <Th>Band</Th>
                    <Th>Model version</Th>
                  </tr>
                </THead>
                <TBody>
                  {filteredItems.map((item) => (
                    <tr
                      key={item.id}
                      className="cursor-pointer hover:bg-workspace"
                      tabIndex={0}
                      role="button"
                      aria-label={`Open details of prediction ${item.id}`}
                      onClick={() => setDetail(item)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault()
                          setDetail(item)
                        }
                      }}
                    >
                      <Td mono>{item.id}</Td>
                      <Td>{formatUtcTimestamp(item.created_at)}</Td>
                      <Td>{item.machine_type}</Td>
                      <Td align="right" mono>{item.air_temperature}</Td>
                      <Td align="right" mono>{item.process_temperature}</Td>
                      <Td align="right" mono>{formatNumber(item.rotational_speed)}</Td>
                      <Td align="right" mono>{item.torque}</Td>
                      <Td align="right" mono>{item.tool_wear}</Td>
                      <Td><FailureBadge machineFailure={item.machine_failure} /></Td>
                      <Td align="right" mono>{item.failure_score.toFixed(6)}</Td>
                      <Td><Badge tone={riskBandTone(item.risk_band)}>{item.risk_band}</Badge></Td>
                      <Td mono>{truncate(item.model_version, 34)}</Td>
                    </tr>
                  ))}
                </TBody>
              </TableWrap>

              {pageSearch.trim().length > 0 && (
                <p className="border-t border-line px-6 py-2 text-micro text-muted" role="status">
                  Client-side search active on the loaded page only: showing {filteredItems.length} of{' '}
                  {items.length} rows on this page. Use the class filter above for database-wide filtering.
                </p>
              )}

              {/* Pagination */}
              <nav aria-label="Pagination" className="flex flex-wrap items-center justify-between gap-3 border-t border-line px-6 py-3">
                <p className="text-caption text-muted">
                  Page <strong>{page + 1}</strong> of {formatNumber(totalPages)} · showing{' '}
                  {formatNumber(items.length)} of {formatNumber(total)} record{total === 1 ? '' : 's'}
                </p>
                <div className="flex items-center gap-2">
                  <Button variant="secondary" size="sm" disabled={page === 0} onClick={() => setPage(0)} aria-label="Go to first page">
                    First
                  </Button>
                  <Button variant="secondary" size="sm" disabled={page === 0} onClick={() => setPage(page - 1)} aria-label="Go to previous page">
                    Previous
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={page + 1 >= totalPages}
                    onClick={() => setPage(page + 1)}
                    aria-label="Go to next page"
                  >
                    Next
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={page + 1 >= totalPages}
                    onClick={() => setPage(totalPages - 1)}
                    aria-label="Go to last page"
                  >
                    Last
                  </Button>
                </div>
              </nav>
            </CardBody>
          )}
        </Card>
      </div>

      {/* Details dialog */}
      <Dialog open={detail !== null} onClose={() => setDetail(null)} title={detail ? `Prediction #${detail.id}` : ''}>
        {detail && (
          <div className="space-y-5">
            <div className="flex flex-wrap items-center gap-3">
              <FailureBadge machineFailure={detail.machine_failure} />
              <Badge tone={riskBandTone(detail.risk_band)} dot>
                {detail.risk_band} band
              </Badge>
              <span className="font-mono text-body">{detail.failure_score.toFixed(6)}</span>
              <span className="text-micro text-muted">estimated failure score (uncalibrated)</span>
            </div>

            <dl className="grid grid-cols-1 gap-x-8 gap-y-2 text-caption sm:grid-cols-2">
              <div className="flex gap-2"><dt className="w-44 shrink-0 text-muted">Machine type</dt><dd>{detail.machine_type}</dd></div>
              <div className="flex gap-2"><dt className="w-44 shrink-0 text-muted">Created (UTC)</dt><dd>{formatUtcTimestamp(detail.created_at)}</dd></div>
              <div className="flex gap-2"><dt className="w-44 shrink-0 text-muted">Air temperature</dt><dd>{detail.air_temperature} K</dd></div>
              <div className="flex gap-2"><dt className="w-44 shrink-0 text-muted">Process temperature</dt><dd>{detail.process_temperature} K</dd></div>
              <div className="flex gap-2"><dt className="w-44 shrink-0 text-muted">Rotational speed</dt><dd>{formatNumber(detail.rotational_speed)} rpm</dd></div>
              <div className="flex gap-2"><dt className="w-44 shrink-0 text-muted">Torque</dt><dd>{detail.torque} Nm</dd></div>
              <div className="flex gap-2"><dt className="w-44 shrink-0 text-muted">Tool wear</dt><dd>{detail.tool_wear} min</dd></div>
              <div className="flex gap-2"><dt className="w-44 shrink-0 text-muted">Model version</dt><dd className="font-mono">{detail.model_version}</dd></div>
            </dl>

            {detail.warnings.length > 0 ? (
              <Alert tone="warning" title="Reliability warnings">
                <ul className="list-disc space-y-1 pl-4">
                  {detail.warnings.map((w) => (
                    <li key={w}>{w}</li>
                  ))}
                </ul>
              </Alert>
            ) : (
              <Alert tone="info">All six inputs were inside the training range; no reliability warnings were raised for this record.</Alert>
            )}

            <div>
              <h3 className="text-caption font-semibold text-ink">Server-generated recommendation</h3>
              <p className="mt-1 text-caption text-muted">{detail.recommendation}</p>
            </div>

            <p className="text-micro text-muted">
              The predicted class comes from the trained Decision Tree pipeline; the risk band is a
              heuristic display bucket derived from the uncalibrated estimated score. No Failure
              does not guarantee safe operation.
            </p>
          </div>
        )}
      </Dialog>
    </AppShell>
  )
}
