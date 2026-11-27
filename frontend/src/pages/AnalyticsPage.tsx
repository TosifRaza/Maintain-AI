import { ExternalLink } from 'lucide-react'
import { AppShell } from '@/components/layout/AppShell'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'
import { useApiQuery } from '@/hooks/useApiQuery'
import { getDataSummary } from '@/services/api'
import { Card, CardBody, CardHeader, CardTitle, CardDescription } from '@/components/ui/Card'
import { StatTile } from '@/components/ui/StatTile'
import { SkeletonTable, SkeletonText } from '@/components/ui/Skeleton'
import { ErrorState } from '@/components/ui/States'
import { THead, TBody, Th, Td, TableWrap, TableCaption } from '@/components/ui/Table'

import { Alert } from '@/components/ui/Badge'
import { ChartCard } from '@/components/charts/ChartCard'
import { LazyCorrelationHeatmap, LazyDonutChart, LazyHorizontalBarChart } from '@/components/charts/lazyCharts'
import { ChartArtifact } from '@/components/charts/ChartArtifact'
import { CLASS_COLORS } from '@/components/charts/chartTheme'
import { FiveNumberSummary, ClassMeanBars } from '@/components/charts/FiveNumberSummary'
import { formatNumber, formatPercent } from '@/utils/format'

const FEATURE_KEYS = [
  'Air temperature [K]',
  'Process temperature [K]',
  'Rotational speed [rpm]',
  'Torque [Nm]',
  'Tool wear [min]',
] as const

/**
 * Page 3 — Dataset Analytics.
 * Research workspace built strictly from GET /api/data/summary (stored Stage
 * 1 artifacts). Scope labels distinguish full-dataset integrity statistics
 * from training-partition exploratory analysis and held-out bookkeeping.
 * Chart types whose source data is not served by the API (pixel histograms,
 * individual-record scatter) are documented as unavailable instead of being
 * fabricated from summary statistics.
 */
export function AnalyticsPage() {
  useDocumentTitle('Dataset Analytics')
  const summary = useApiQuery((signal) => getDataSummary({ signal }), [])

  if (summary.loading) {
    return (
      <AppShell pageTitle="Dataset Analytics" breadcrumbs={['MAINTAIN AI', 'Dataset Analytics']}>
        <div className="space-y-4">
          <SkeletonText lines={2} />
          <SkeletonStatTilesGrid />
          <Card>
            <SkeletonTable rows={6} />
          </Card>
        </div>
      </AppShell>
    )
  }

  if (summary.error || !summary.data) {
    return (
      <AppShell pageTitle="Dataset Analytics" breadcrumbs={['MAINTAIN AI', 'Dataset Analytics']}>
        <Card>
          <ErrorState
            error={summary.error ?? { kind: 'unexpected', message: 'Data summary unavailable.' }}
            retry={summary.refetch}
            title="Dataset analytics unavailable"
          />
        </Card>
      </AppShell>
    )
  }

  const d = summary.data
  const tp = d.training_partition
  const fullCounts = d.class_counts.full_dataset
  const fullTypes = d.class_counts.machine_type_counts_full_dataset

  return (
    <AppShell pageTitle="Dataset Analytics" breadcrumbs={['MAINTAIN AI', 'Dataset Analytics']}>
      <div className="space-y-8">
        <p className="max-w-3xl text-body text-muted">
          Every figure on this page is served from the stored Stage 1 artifacts of the official
          UCI AI4I 2020 Predictive Maintenance dataset. Statistics carry explicit scope labels:
          integrity counts cover the full dataset; exploratory analysis was computed on the
          locked training partition only; the held-out partition appears as bookkeeping counts.
        </p>

        {/* ---------------- Dataset overview ---------------- */}
        <section aria-labelledby="ds-source" className="space-y-4">
          <h2 id="ds-source" className="text-headline text-ink">Dataset overview</h2>
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <StatTile
              label="Records"
              value={formatNumber(d.rows)}
              sub={`${d.columns} columns`}
              scope="Full dataset integrity statistics"
            />
            <StatTile
              label="Missing values"
              value={formatNumber(d.missing.missing_values_total)}
              sub="across all cells"
              scope="Full dataset integrity statistics"
            />
            <StatTile
              label="Exact duplicate rows"
              value={formatNumber(d.duplicates.exact_duplicate_rows)}
              sub={`${formatNumber(d.duplicates.duplicate_feature_vector_rows)} duplicate six-feature vectors`}
              scope="Full dataset integrity statistics"
            />
            <StatTile
              label="Deterministic split"
              value={`${formatNumber(d.split.train_rows)} / ${formatNumber(d.split.test_rows)}`}
              sub={`test_size ${d.split.test_size} · random_state ${d.split.random_state} · overlap ${d.split.overlap_rows} rows`}
              scope="Held-out partition bookkeeping"
            />
          </div>

          <Card>
            <CardHeader>
              <CardTitle>Source and citation</CardTitle>
              <CardDescription>Official dataset used for all stages; no substitute data was ever loaded.</CardDescription>
            </CardHeader>
            <CardBody>
              <dl className="grid grid-cols-1 gap-x-8 gap-y-2 text-caption sm:grid-cols-2">
                <div className="flex gap-2"><dt className="w-32 shrink-0 text-muted">Name</dt><dd className="text-ink">{d.source.name}</dd></div>
                <div className="flex gap-2"><dt className="w-32 shrink-0 text-muted">License</dt><dd className="text-ink">{d.source.license}</dd></div>
                <div className="flex gap-2">
                  <dt className="w-32 shrink-0 text-muted">Source</dt>
                  <dd>
                    <a href={d.source.source_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-medium text-teal-700 hover:underline">
                      {d.source.source_url}
                      <ExternalLink aria-hidden="true" className="h-3.5 w-3.5" />
                    </a>
                  </dd>
                </div>
                <div className="flex gap-2">
                  <dt className="w-32 shrink-0 text-muted">DOI</dt>
                  <dd>
                    <a href={d.source.doi} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-medium text-teal-700 hover:underline">
                      {d.source.doi}
                      <ExternalLink aria-hidden="true" className="h-3.5 w-3.5" />
                    </a>
                  </dd>
                </div>
                <div className="flex gap-2 sm:col-span-2"><dt className="w-32 shrink-0 text-muted">SHA-256</dt><dd className="break-all font-mono text-[12px] text-ink">{d.source.sha256}</dd></div>
                <div className="flex gap-2 sm:col-span-2"><dt className="w-32 shrink-0 text-muted">Generated</dt><dd className="text-ink">{d.source.summary_generated_at_utc} ({d.source.generator})</dd></div>
              </dl>
            </CardBody>
          </Card>
        </section>

        {/* ---------------- Class + type distributions ---------------- */}
        <section aria-labelledby="ds-dist" className="space-y-4">
          <h2 id="ds-dist" className="text-headline text-ink">Distributions</h2>
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
            <ChartCard
              title="Machine failure class distribution"
              scope="Full dataset integrity statistics"
              summary={`Donut chart over all 10,000 rows: ${formatNumber(fullCounts['0'])} no-failure and ${formatNumber(fullCounts['1'])} failure rows (failure rate ${formatPercent(d.class_counts.full_dataset_failure_rate)}).`}
            >
              <LazyDonutChart
                data={[
                  { name: 'No failure', value: fullCounts['0'], color: CLASS_COLORS.noFailure },
                  { name: 'Failure', value: fullCounts['1'], color: CLASS_COLORS.failure },
                ]}
              />
            </ChartCard>

            <ChartCard
              title="Machine type distribution (full dataset)"
              scope="Full dataset integrity statistics"
              summary={`Bar chart of the machine quality variants over the full dataset: L ${formatNumber(fullTypes.L)}, M ${formatNumber(fullTypes.M)}, H ${formatNumber(fullTypes.H)}.`}
            >
              <LazyHorizontalBarChart
                data={[
                  { name: 'L — Low', value: fullTypes.L },
                  { name: 'M — Medium', value: fullTypes.M },
                  { name: 'H — High', value: fullTypes.H },
                ]}
                valueFormat={(v) => formatNumber(v)}
              />
            </ChartCard>

            <ChartCard
              title="Failure frequency by machine type"
              scope="Training partition exploratory analysis"
              summary={`Failure rate per machine type on the training partition: L ${formatPercent(tp.failure_rate_by_type.L.rate)} (${tp.failure_rate_by_type.L.failures} failures / ${formatNumber(tp.failure_rate_by_type.L.rows)} rows), M ${formatPercent(tp.failure_rate_by_type.M.rate)}, H ${formatPercent(tp.failure_rate_by_type.H.rate)}.`}
              footnote="Computed on the training partition only; the held-out partition was never explored."
            >
              <LazyHorizontalBarChart
                data={[
                  { name: 'L — Low', value: tp.failure_rate_by_type.L.rate },
                  { name: 'M — Medium', value: tp.failure_rate_by_type.M.rate },
                  { name: 'H — High', value: tp.failure_rate_by_type.H.rate },
                ]}
                valueFormat={(v) => formatPercent(v)}
              />
            </ChartCard>

            <ChartCard
              title="Class counts per partition"
              scope="Held-out partition bookkeeping"
              summary={`Partition bookkeeping: training partition ${formatNumber(d.class_counts.training_partition['0'])} no-failure and ${formatNumber(d.class_counts.training_partition['1'])} failure rows (rate ${formatPercent(d.class_counts.training_partition_failure_rate)}); test partition ${formatNumber(d.class_counts.test_partition_counts['0'])} and ${formatNumber(d.class_counts.test_partition_counts['1'])} (rate ${formatPercent(d.class_counts.test_partition_failure_rate)}). Test features were never used for exploration, fitting, tuning or selection.`}
            >
              <div className="space-y-3">
                <Alert tone="info">
                  {d.class_counts.test_partition_note}
                </Alert>
                <dl className="grid grid-cols-1 gap-3 text-caption sm:grid-cols-2">
                  <div className="rounded-card border border-line bg-workspace p-4">
                    <dt className="text-micro font-semibold uppercase tracking-wide text-muted">Training partition</dt>
                    <dd className="mt-1">
                      {formatNumber(d.class_counts.training_partition['0'])} no-failure · {formatNumber(d.class_counts.training_partition['1'])} failure
                      <span className="block text-micro text-muted">failure rate {formatPercent(d.class_counts.training_partition_failure_rate)}</span>
                    </dd>
                  </div>
                  <div className="rounded-card border border-line bg-workspace p-4">
                    <dt className="text-micro font-semibold uppercase tracking-wide text-muted">Test partition (locked)</dt>
                    <dd className="mt-1">
                      {formatNumber(d.class_counts.test_partition_counts['0'])} no-failure · {formatNumber(d.class_counts.test_partition_counts['1'])} failure
                      <span className="block text-micro text-muted">failure rate {formatPercent(d.class_counts.test_partition_failure_rate)}</span>
                    </dd>
                  </div>
                </dl>
              </div>
            </ChartCard>
          </div>
        </section>

        {/* ---------------- Descriptive statistics ---------------- */}
        <section aria-labelledby="ds-desc" className="space-y-4">
          <h2 id="ds-desc" className="text-headline text-ink">Descriptive statistics</h2>
          <Card>
            <CardHeader>
              <CardTitle>Five features, five-number summaries</CardTitle>
              <CardDescription>
                The API serves summary statistics — not raw rows — so the UI renders honest
                five-number range bars; no histogram bins are invented.
              </CardDescription>
            </CardHeader>
            <CardBody className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
              {FEATURE_KEYS.map((key) => {
                const s = tp.descriptive_stats[key]
                if (!s) return null
                return <FiveNumberSummary key={key} label={key} unit="" stats={s} />
              })}
            </CardBody>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Full descriptive statistics table</CardTitle>
              <CardDescription>Mean, standard deviation and five-number summary per feature (training partition)</CardDescription>
            </CardHeader>
            <CardBody className="px-0 py-0">
              <TableWrap>
                <TableCaption>
                  Descriptive statistics for the five numeric features computed on the 8,000-row
                  training partition: mean, standard deviation, minimum, first quartile, median,
                  third quartile and maximum.
                </TableCaption>
                <THead>
                  <tr>
                    <Th>Feature</Th>
                    <Th align="right">Mean</Th>
                    <Th align="right">Std</Th>
                    <Th align="right">Min</Th>
                    <Th align="right">Q1</Th>
                    <Th align="right">Median</Th>
                    <Th align="right">Q3</Th>
                    <Th align="right">Max</Th>
                  </tr>
                </THead>
                <TBody>
                  {FEATURE_KEYS.map((key) => {
                    const s = tp.descriptive_stats[key]
                    if (!s) return null
                    return (
                      <tr key={key}>
                        <Td>{key}</Td>
                        <Td align="right" mono>{s.mean.toFixed(4)}</Td>
                        <Td align="right" mono>{s.std.toFixed(4)}</Td>
                        <Td align="right" mono>{s.min}</Td>
                        <Td align="right" mono>{s.q1}</Td>
                        <Td align="right" mono>{s.median}</Td>
                        <Td align="right" mono>{s.q3}</Td>
                        <Td align="right" mono>{s.max}</Td>
                      </tr>
                    )
                  })}
                </TBody>
              </TableWrap>
            </CardBody>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Feature behaviour by failure class</CardTitle>
              <CardDescription>
                Mean ± standard deviation of each feature for no-failure vs failure rows
                (training partition). Association, not causation.
              </CardDescription>
            </CardHeader>
            <CardBody className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
              {FEATURE_KEYS.map((key) => {
                const s = tp.feature_stats_by_class[key]
                if (!s) return null
                return (
                  <ClassMeanBars
                    key={key}
                    label={key}
                    unit=""
                    classZero={s['0']}
                    classOne={s['1']}
                  />
                )
              })}
            </CardBody>
          </Card>
        </section>

        {/* ---------------- Correlation ---------------- */}
        <section aria-labelledby="ds-corr" className="space-y-4">
          <h2 id="ds-corr" className="text-headline text-ink">Correlation analysis</h2>
          <Card>
            <CardHeader>
              <CardTitle>Pearson correlation heatmap</CardTitle>
              <CardDescription>Training partition exploratory analysis — six variables (five features + failure label)</CardDescription>
            </CardHeader>
            <CardBody>
              <LazyCorrelationHeatmap order={[...FEATURE_KEYS, 'Machine failure']} matrix={tp.correlation_pearson} />
            </CardBody>
          </Card>

          <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle>Torque vs rotational speed</CardTitle>
                <CardDescription>Relationship summary — the API serves the coefficient, not individual rows</CardDescription>
              </CardHeader>
              <CardBody className="space-y-3">
                <p className="text-body">
                  Pearson r = <span className="font-mono font-semibold">{tp.torque_vs_speed_pearson_r.toFixed(4)}</span>{' '}
                  (training partition)
                </p>
                <p className="text-caption text-muted">
                  A strong negative association: as rotational speed rises, torque falls. The
                  verified scatter-chart artifact below is served read-only by the backend from
                  the committed Stage 1 evidence — the interactive page itself never fabricates
                  individual data points from summary statistics.
                </p>
              </CardBody>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Temperature difference analysis</CardTitle>
                <CardDescription>Process − air temperature (K), training partition</CardDescription>
              </CardHeader>
              <CardBody className="space-y-4">
                <p className="text-body">
                  Overall: mean {tp.temperature_difference.mean_k.toFixed(4)} K · std {tp.temperature_difference.std_k.toFixed(4)} K ·
                  range {tp.temperature_difference.min_k}–{tp.temperature_difference.max_k} K
                </p>
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <ClassMeanBars
                    label="Temperature difference [K]"
                    unit="K"
                    classZero={{ mean: tp.temperature_difference.by_class['0'].mean, std: tp.temperature_difference.by_class['0'].std }}
                    classOne={{ mean: tp.temperature_difference.by_class['1'].mean, std: tp.temperature_difference.by_class['1'].std }}
                  />
                </div>
                <p className="text-micro text-muted">
                  Failure rows show a slightly lower mean temperature difference ({tp.temperature_difference.by_class['1'].mean.toFixed(2)} K vs {tp.temperature_difference.by_class['0'].mean.toFixed(2)} K) — an observed association in this synthetic dataset, not a causal claim.
                </p>
              </CardBody>
            </Card>
          </div>
        </section>

        {/* ---------------- Findings + availability note ---------------- */}
        <section aria-labelledby="ds-findings" className="space-y-4">
          <h2 id="ds-findings" className="text-headline text-ink">Key exploratory findings</h2>
          <Card>
            <CardBody className="space-y-3 text-caption text-muted">
              <ul className="list-disc space-y-2 pl-5">
                <li>The failure class is rare (3.39% overall; 271 of 8,000 training rows), which is why accuracy alone is misleading and F1/recall drove model selection.</li>
                <li>Failure rows show higher mean torque ({tp.feature_stats_by_class['Torque [Nm]']['1'].mean.toFixed(1)} Nm vs {tp.feature_stats_by_class['Torque [Nm]']['0'].mean.toFixed(1)} Nm), higher mean air temperature and substantially higher mean tool wear ({tp.feature_stats_by_class['Tool wear [min]']['1'].mean.toFixed(0)} min vs {tp.feature_stats_by_class['Tool wear [min]']['0'].mean.toFixed(0)} min).</li>
                <li>Torque and rotational speed are strongly negatively correlated (r = {tp.correlation_pearson['Torque [Nm]']['Rotational speed [rpm]'].toFixed(4)}).</li>
                <li>Correlations of single features with the label are modest (strongest: torque, r = {tp.correlation_pearson['Torque [Nm]']['Machine failure'].toFixed(4)}) — univariate views alone do not separate the classes.</li>
                <li>The dataset documents 27 label anomalies (e.g. RNF failures not counted in the label); they were preserved verbatim and never “cleaned away”.</li>
              </ul>
              <p className="pt-2 text-micro italic">
                All associations above are descriptive observations within the synthetic AI4I 2020
                benchmark. No causal relationship between any process parameter and failure is
                claimed.
              </p>
            </CardBody>
          </Card>

          <Alert tone="info" title="Verified chart artifacts served over HTTP">
            {d.charts_note} Since the Stage 5 approved enhancement, the backend serves the 20
            committed chart artifacts read-only via GET /api/artifacts/charts/{'{name}'} with a
            strict filename allowlist and SHA-256 integrity verification. The section below embeds
            them exactly as generated by the approved Stage 1 pipeline — nothing is re-computed
            and no histogram bin or data point is invented from summary statistics.
          </Alert>
        </section>

        {/* ---------------- Verified Stage 1 chart artifacts (Stage 5) ---------------- */}
        <section aria-labelledby="ds-artifacts" className="space-y-4">
          <h2 id="ds-artifacts" className="text-headline text-ink">Verified chart artifacts</h2>
          <p className="max-w-3xl text-caption text-muted">
            These images are the actual analysis charts generated during Stage 1 (plus the
            evaluation evidence in Model Lab), streamed read-only from the committed artifacts
            directory with checksum verification. Scope labels identify the statistical scope of
            each chart; use “View full size” to inspect details.
          </p>
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
            <ChartArtifact
              name="04_air_temperature_distribution.png"
              title="Air temperature distribution"
              scope="Training partition EDA — histogram of actual training rows"
              summary="Histogram of the air temperature feature over the 8,000-row training partition, generated by the approved Stage 1 pipeline."
              alt="Histogram of air temperature in kelvin on the training partition"
            />
            <ChartArtifact
              name="05_process_temperature_distribution.png"
              title="Process temperature distribution"
              scope="Training partition EDA — histogram of actual training rows"
              summary="Histogram of the process temperature feature over the 8,000-row training partition, generated by the approved Stage 1 pipeline."
              alt="Histogram of process temperature in kelvin on the training partition"
            />
            <ChartArtifact
              name="06_rotational_speed_distribution.png"
              title="Rotational speed distribution"
              scope="Training partition EDA — histogram of actual training rows"
              summary="Histogram of the rotational speed feature over the 8,000-row training partition, generated by the approved Stage 1 pipeline."
              alt="Histogram of rotational speed in rpm on the training partition"
            />
            <ChartArtifact
              name="07_torque_distribution.png"
              title="Torque distribution"
              scope="Training partition EDA — histogram of actual training rows"
              summary="Histogram of the torque feature over the 8,000-row training partition, generated by the approved Stage 1 pipeline."
              alt="Histogram of torque in newton metres on the training partition"
            />
            <ChartArtifact
              name="08_tool_wear_distribution.png"
              title="Tool wear distribution"
              scope="Training partition EDA — histogram of actual training rows"
              summary="Histogram of the tool wear feature over the 8,000-row training partition, generated by the approved Stage 1 pipeline."
              alt="Histogram of tool wear in minutes on the training partition"
            />
            <ChartArtifact
              name="10_features_by_failure_class.png"
              title="Feature distributions by failure class"
              scope="Training partition EDA — actual rows grouped by the recorded failure label"
              summary="Box plots of each numeric feature split by the recorded failure class on the training partition, generated by the approved Stage 1 pipeline."
              alt="Box plots of feature distributions grouped by failure class"
            />
            <ChartArtifact
              name="11_torque_vs_rotational_speed.png"
              title="Torque vs rotational speed (scatter)"
              scope="Training partition EDA — actual training rows"
              summary="Scatter plot of torque versus rotational speed over the training partition, generated by the approved Stage 1 pipeline; shows the strong negative association."
              alt="Scatter plot of torque against rotational speed on the training partition"
            />
            <ChartArtifact
              name="12_temperature_difference.png"
              title="Temperature difference analysis"
              scope="Training partition EDA — actual training rows"
              summary="Analysis of the process-minus-air temperature difference on the training partition, generated by the approved Stage 1 pipeline."
              alt="Chart of the process minus air temperature difference on the training partition"
            />
          </div>
        </section>
      </div>
    </AppShell>
  )
}

function SkeletonStatTilesGrid() {
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4" role="status" aria-label="Loading dataset statistics">
      {[0, 1, 2, 3].map((i) => (
        <div key={i} className="rounded-card border border-line bg-card p-5 shadow-card">
          <div className="h-3 w-24 animate-pulse-soft rounded bg-slate-200/70" />
          <div className="mt-3 h-7 w-20 animate-pulse-soft rounded bg-slate-200/70" />
          <div className="mt-2 h-3 w-16 animate-pulse-soft rounded bg-slate-200/70" />
        </div>
      ))}
    </div>
  )
}

