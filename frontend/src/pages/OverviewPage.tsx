import { Link } from 'react-router-dom'
import { Plus } from 'lucide-react'
import { AppShell } from '@/components/layout/AppShell'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'
import { useApiQuery } from '@/hooks/useApiQuery'
import { getDataSummary, getModelMetrics, getPredictions } from '@/services/api'
import { Card, CardBody, CardHeader, CardTitle, CardDescription } from '@/components/ui/Card'
import { StatTile } from '@/components/ui/StatTile'
import { SkeletonStatTiles, SkeletonTable } from '@/components/ui/Skeleton'
import { ErrorState, EmptyState } from '@/components/ui/States'
import { THead, TBody, Th, Td, TableWrap } from '@/components/ui/Table'
import { FailureBadge, Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { ChartCard } from '@/components/charts/ChartCard'
import { DonutChart } from '@/components/charts/DonutChart'
import { CLASS_COLORS } from '@/components/charts/chartTheme'
import { GroupedBarChart } from '@/components/charts/GroupedBarChart'
import { HorizontalBarChart } from '@/components/charts/HorizontalBarChart'
import { formatNumber, formatPercent, formatMetric, formatUtcTimestamp, truncate } from '@/utils/format'

/**
 * Page 1 — Operations Overview dashboard.
 * Every number comes from the actual API (data summary / model metrics /
 * prediction history); a clear distinction is kept between historical
 * benchmark metrics and the user's own saved assessments.
 */
export function OverviewPage() {
  useDocumentTitle('Operations Overview')
  const summary = useApiQuery((signal) => getDataSummary({ signal }), [])
  const metrics = useApiQuery((signal) => getModelMetrics({ signal }), [])
  const recent = useApiQuery((signal) => getPredictions({ limit: 5 }, { signal }), [])

  const kpisLoading = summary.loading || metrics.loading
  const kpisError = summary.error ?? metrics.error

  const tuned = metrics.data?.tuned_cv
  const heldout = metrics.data?.heldout
  const selected = metrics.data?.selected_model
  const classCounts = summary.data?.class_counts
  const rates = summary.data?.training_partition.failure_rate_by_type

  return (
    <AppShell
      pageTitle="Operations Overview"
      breadcrumbs={['MAINTAIN AI', 'Overview']}
      actions={
        <Link to="/predict">
          <Button size="sm">
            <Plus aria-hidden="true" className="h-4 w-4" />
            New Assessment
          </Button>
        </Link>
      }
    >
      <div className="space-y-6">
        {/* Purpose statement */}
        <p className="max-w-3xl text-body text-muted">
          Assess machine failure risk with the checksum-verified Decision Tree trained on the
          AI4I 2020 benchmark, review the dataset behind the model, and inspect every saved
          assessment. The dashboard below shows historical benchmark evidence, not live factory
          telemetry.
        </p>

        {/* KPI row — historical benchmark evidence */}
        <section aria-labelledby="kpi-heading" className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <h2 id="kpi-heading" className="text-headline text-ink">
              Historical benchmark metrics
            </h2>
            <Badge tone="neutral">Stored Stage 1/2 artifacts — not live measurements</Badge>
          </div>
          {kpisError ? (
            <Card>
              <ErrorState error={kpisError} retry={() => { summary.refetch(); metrics.refetch() }} />
            </Card>
          ) : kpisLoading ? (
            <SkeletonStatTiles count={5} />
          ) : (
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-5">
              <StatTile
                label="Dataset records"
                value={formatNumber(summary.data?.rows ?? 0)}
                sub={`${summary.data?.columns ?? 0} columns · UCI AI4I 2020`}
                scope="Full dataset integrity statistics"
              />
              <StatTile
                label="Failure records"
                value={formatNumber(classCounts?.full_dataset?.['1'] ?? 0)}
                sub={`${formatPercent(classCounts?.full_dataset_failure_rate ?? 0)} of all rows`}
                tone="critical"
                scope="Full dataset integrity statistics"
              />
              <StatTile
                label="Selected model"
                value={selected?.display_name ?? '—'}
                sub={`Locked ${selected?.decision_timestamp_utc?.slice(0, 10) ?? ''}`}
                tone="teal"
                scope="Model selection lock (training CV evidence)"
                hint={metrics.data?.selected_model.selection_rule}
              />
              <StatTile
                label="Held-out test accuracy"
                value={heldout ? formatMetric(heldout.metrics.accuracy) : '—'}
                sub={`${formatNumber(heldout?.n_test_rows ?? 0)} rows · evaluated once`}
                scope="Held-out partition bookkeeping"
              />
              <StatTile
                label="Failure recall (held-out)"
                value={heldout ? formatMetric(heldout.metrics.recall) : '—'}
                sub={`F1 ${heldout ? formatMetric(heldout.metrics.f1) : '—'} · precision ${heldout ? formatMetric(heldout.metrics.precision) : '—'}`}
                tone="success"
                scope="Held-out partition bookkeeping"
              />
            </div>
          )}
        </section>

        {/* Charts */}
        <section aria-labelledby="charts-heading" className="space-y-3">
          <h2 id="charts-heading" className="text-headline text-ink">
            Dataset and model evidence
          </h2>
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
            {summary.loading ? (
              <Card>
                <SkeletonTable rows={4} />
              </Card>
            ) : summary.error ? (
              <Card>
                <ErrorState error={summary.error} retry={summary.refetch} />
              </Card>
            ) : (
              classCounts && (
                <ChartCard
                  title="Failure vs no-failure composition"
                  description="All 10,000 official records"
                  scope="Full dataset integrity statistics"
                  summary={`Donut chart of the full dataset composition: ${formatNumber(classCounts.full_dataset['0'])} rows with no failure and ${formatNumber(classCounts.full_dataset['1'])} rows with failure, a failure rate of ${formatPercent(classCounts.full_dataset_failure_rate)}.`}
                >
                  <DonutChart
                    data={[
                      { name: 'No failure', value: classCounts.full_dataset['0'], color: CLASS_COLORS.noFailure },
                      { name: 'Failure', value: classCounts.full_dataset['1'], color: CLASS_COLORS.failure },
                    ]}
                  />
                </ChartCard>
              )
            )}

            {metrics.loading ? (
              <Card>
                <SkeletonTable rows={4} />
              </Card>
            ) : metrics.error ? (
              <Card>
                <ErrorState error={metrics.error} retry={metrics.refetch} />
              </Card>
            ) : (
              tuned && (
                <ChartCard
                  title="Tuned cross-validation F1-score by model"
                  description="GridSearchCV best point, mean failure-class F1 over five training folds"
                  scope={metrics.data?.scope_labels.tuned_cv}
                  summary={`Bar chart of tuned five-fold cross-validation F1 on the training partition: Logistic Regression ${tuned.logistic_regression.best_mean_cv_f1.toFixed(4)}, Decision Tree ${tuned.decision_tree.best_mean_cv_f1.toFixed(4)}, Random Forest ${tuned.random_forest.best_mean_cv_f1.toFixed(4)}. The Decision Tree won the selection lock.`}
                >
                  <GroupedBarChart
                    data={[
                      {
                        name: 'Logistic Regression',
                        f1: tuned.logistic_regression.best_mean_cv_f1,
                        std: tuned.logistic_regression.std_cv_f1_at_best,
                      },
                      {
                        name: 'Decision Tree',
                        f1: tuned.decision_tree.best_mean_cv_f1,
                        std: tuned.decision_tree.std_cv_f1_at_best,
                      },
                      {
                        name: 'Random Forest',
                        f1: tuned.random_forest.best_mean_cv_f1,
                        std: tuned.random_forest.std_cv_f1_at_best,
                      },
                    ]}
                    series={[{ key: 'f1', label: 'Mean tuned CV F1 (failure class)', color: '#0D9488' }]}
                    valueFormat={(v) => v.toFixed(4)}
                    yAxisLabel="F1 (failure class)"
                  />
                </ChartCard>
              )
            )}

            {summary.loading ? (
              <Card>
                <SkeletonTable rows={4} />
              </Card>
            ) : summary.error ? (
              <Card>
                <ErrorState error={summary.error} retry={summary.refetch} />
              </Card>
            ) : (
              rates && (
                <ChartCard
                  title="Failure frequency by machine type"
                  description="Training partition only — exploratory analysis"
                  scope="Training partition exploratory analysis"
                  summary={`Bar chart of failure rate per machine quality variant on the training partition: L ${formatPercent(rates.L.rate)} (${rates.L.failures} of ${formatNumber(rates.L.rows)} rows), M ${formatPercent(rates.M.rate)} (${rates.M.failures} of ${formatNumber(rates.M.rows)}), H ${formatPercent(rates.H.rate)} (${rates.H.failures} of ${formatNumber(rates.H.rows)}).`}
                >
                  <HorizontalBarChart
                    data={[
                      { name: 'L — Low', value: rates.L.rate },
                      { name: 'M — Medium', value: rates.M.rate },
                      { name: 'H — High', value: rates.H.rate },
                    ]}
                    valueFormat={(v) => formatPercent(v)}
                    withErrorBar={false}
                  />
                </ChartCard>
              )
            )}

            {/* Recent saved assessments */}
            <Card>
              <CardHeader>
                <CardTitle>Recent saved assessments</CardTitle>
                <CardDescription>Your last predictions, newest first (from the backend database)</CardDescription>
              </CardHeader>
              {recent.loading ? (
                <SkeletonTable rows={3} />
              ) : recent.error ? (
                <ErrorState error={recent.error} retry={recent.refetch} />
              ) : recent.data && recent.data.items.length === 0 ? (
                <EmptyState
                  title="No assessments yet"
                  description="Machine assessments you submit are stored in the backend database and will appear here. Start with an illustrative example on the prediction page."
                  action={
                    <Link to="/predict">
                      <Button variant="primary" size="sm">Run first assessment</Button>
                    </Link>
                  }
                />
              ) : (
                recent.data && (
                  <CardBody className="px-0 py-0">
                    <TableWrap>
                      <THead>
                        <tr>
                          <Th>Time (UTC)</Th>
                          <Th>Type</Th>
                          <Th align="right">Score</Th>
                          <Th>Class</Th>
                          <Th>Band</Th>
                        </tr>
                      </THead>
                      <TBody>
                        {recent.data.items.map((item) => (
                          <tr key={item.id}>
                            <Td>{formatUtcTimestamp(item.created_at)}</Td>
                            <Td>{item.machine_type}</Td>
                            <Td align="right" mono>{item.failure_score.toFixed(6)}</Td>
                            <Td>
                              <FailureBadge machineFailure={item.machine_failure} />
                            </Td>
                            <Td>{item.risk_band}</Td>
                          </tr>
                        ))}
                      </TBody>
                    </TableWrap>
                    <div className="px-6 py-3">
                      <Link to="/history" className="text-caption font-medium text-teal-700 hover:underline">
                        View full prediction history →
                      </Link>
                      <span className="ml-3 text-micro text-muted">
                        {truncate(`Latest model: ${recent.data.items[0]?.model_version ?? ''}`, 60)}
                      </span>
                    </div>
                  </CardBody>
                )
              )}
            </Card>
          </div>
        </section>
      </div>
    </AppShell>
  )
}
