import { AppShell } from '@/components/layout/AppShell'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'
import { useApiQuery } from '@/hooks/useApiQuery'
import { getModelMetrics } from '@/services/api'
import { Card, CardBody, CardHeader, CardTitle, CardDescription } from '@/components/ui/Card'
import { SkeletonText } from '@/components/ui/Skeleton'
import { ErrorState } from '@/components/ui/States'
import { Tabs } from '@/components/ui/Tabs'
import { THead, TBody, Th, Td, TableWrap, TableCaption } from '@/components/ui/Table'
import { Badge, Alert } from '@/components/ui/Badge'
import { InfoHint } from '@/components/ui/InfoHint'
import { ChartCard } from '@/components/charts/ChartCard'
import { LazyConfusionMatrix, LazyGroupedBarChart, LazyHorizontalBarChart } from '@/components/charts/lazyCharts'
import { ChartArtifact } from '@/components/charts/ChartArtifact'
import { formatMetric, formatMeanStd, formatNumber, metricLabel } from '@/utils/format'
import type { MetricKey, ModelMetrics, TunableModelKey } from '@/types/api'

const TUNED_MODELS: TunableModelKey[] = ['logistic_regression', 'decision_tree', 'random_forest']
const ALL_MODELS: Array<keyof ModelMetrics['baseline_cv']> = [
  'dummy_majority',
  'logistic_regression',
  'decision_tree',
  'random_forest',
]
const METRIC_KEYS: MetricKey[] = ['accuracy', 'precision', 'recall', 'f1', 'average_precision', 'roc_auc']

const displayName = (m: ModelMetrics, key: string) =>
  m.baseline_cv[key as keyof ModelMetrics['baseline_cv']]?.display_name ?? key

/**
 * Page 4 — Model Lab.
 * Professional evaluation workspace over GET /api/model/metrics (stored
 * Stage 2 artifacts). Metrics scopes are kept strictly separate: mean
 * cross-validation vs pooled out-of-fold vs tuned training CV vs the
 * selected model's single held-out test evaluation. Final test metrics are
 * never presented as if all three models were evaluated on the held-out
 * partition.
 */
export function ModelLabPage() {
  useDocumentTitle('Model Lab')
  const metrics = useApiQuery((signal) => getModelMetrics({ signal }), [])

  if (metrics.loading) {
    return (
      <AppShell pageTitle="Model Lab" breadcrumbs={['MAINTAIN AI', 'Model Lab']}>
        <Card>
          <SkeletonText lines={8} />
        </Card>
      </AppShell>
    )
  }

  if (metrics.error || !metrics.data) {
    return (
      <AppShell pageTitle="Model Lab" breadcrumbs={['MAINTAIN AI', 'Model Lab']}>
        <Card>
          <ErrorState
            error={metrics.error ?? { kind: 'unexpected', message: 'Model metrics unavailable.' }}
            retry={metrics.refetch}
            title="Model evaluation evidence unavailable"
          />
        </Card>
      </AppShell>
    )
  }

  const m = metrics.data
  const selected = m.selected_model
  const heldout = m.heldout

  return (
    <AppShell pageTitle="Model Lab" breadcrumbs={['MAINTAIN AI', 'Model Lab']}>
      <div className="space-y-8">
        <p className="max-w-3xl text-body text-muted">
          Evaluation evidence for the three candidate models and the majority-class baseline, all
          recorded during Stage 2 and served exactly as stored — nothing is recalculated at
          request time. Mean cross-validation, pooled out-of-fold, tuned cross-validation and the
          single held-out test evaluation are always shown as distinct scopes.
        </p>

        {/* Selection banner */}
        <Card className="border-teal-200">
          <CardBody className="flex flex-wrap items-start justify-between gap-4">
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-headline text-ink">
                  Selected model: {selected.display_name}
                </h2>
                <Badge tone="teal">Locked before test access</Badge>
              </div>
              <p className="mt-1 max-w-2xl text-caption text-muted">
                {selected.selection_rule} Decision basis: {selected.decision_basis}. Runner-up:{' '}
                {displayName(m, selected.runner_up)} (F1 gap {selected.runner_up_f1_gap.toFixed(4)}).
                Final test evaluation happened exactly once, after this lock.
              </p>
            </div>
            <dl className="grid grid-cols-2 gap-x-6 gap-y-1 text-caption">
              {Object.entries(selected.hyperparameters).map(([k, v]) => (
                <div key={k} className="flex gap-2">
                  <dt className="text-muted">{k.replace('classifier__', '')}</dt>
                  <dd className="font-mono text-ink">{v === null ? 'None' : String(v)}</dd>
                </div>
              ))}
            </dl>
          </CardBody>
        </Card>

        <Alert tone="info" title="Scientific limitations">
          {m.scientific_limitations_note} Additionally, the test partition holds only 68 failures;
          {heldout.recall_sensitivity_note?.replace('The test partition holds 68 failures; ', ' ') ?? ''}
        </Alert>

        <Tabs
          ariaLabel="Model lab sections"
          tabs={[
            { id: 'comparison', label: 'Model Comparison', content: <ComparisonTab m={m} /> },
            { id: 'cv', label: 'Cross-Validation', content: <CrossValidationTab m={m} /> },
            { id: 'tuning', label: 'Hyperparameter Tuning', content: <TuningTab m={m} /> },
            { id: 'final', label: 'Final Evaluation', content: <FinalEvaluationTab m={m} /> },
            { id: 'importance', label: 'Feature Importance', content: <ImportanceTab m={m} /> },
          ]}
        />
      </div>
    </AppShell>
  )
}

// ---------------------------------------------------------------------------
// Tab 1 — Model Comparison
// ---------------------------------------------------------------------------

function ComparisonTab({ m }: { m: ModelMetrics }) {
  const rows: Array<{ key: string; isBaseline?: boolean; isSelected?: boolean }> = [
    { key: 'dummy_majority', isBaseline: true },
    { key: 'logistic_regression' },
    { key: 'decision_tree', isSelected: m.selected_model.winner === 'decision_tree' },
    { key: 'random_forest' },
  ]

  return (
    <div className="space-y-6">
      <p className="max-w-3xl text-caption text-muted">
        The table compares training-partition evidence: baseline (untuned) five-fold CV F1 and
        tuned (GridSearchCV) CV metrics at each model's best grid point. The held-out test
        partition was used only once — for the selected model only — and therefore appears solely
        on the Final Evaluation tab, never in this comparison.
      </p>

      <Card>
        <CardBody className="px-0 py-0">
          <TableWrap>
            <TableCaption>
              Model comparison over the training partition. Dummy (majority class) is a reference
              baseline showing the accuracy trap; tuned metrics come from GridSearchCV at each
              model's best point; all rows are cross-validation evidence on training data.
            </TableCaption>
            <THead>
              <tr>
                <Th>Model</Th>
                <Th align="right">Baseline CV F1 (mean ± std)</Th>
                <Th align="right">Tuned CV F1 (mean ± std)</Th>
                <Th align="right">Tuned accuracy</Th>
                <Th align="right">Tuned precision</Th>
                <Th align="right">Tuned recall</Th>
                <Th align="right">Tuned AP</Th>
                <Th align="right">Tuned ROC-AUC</Th>
                <Th>Status</Th>
              </tr>
            </THead>
            <TBody>
              {rows.map((row) => {
                const base = m.baseline_cv[row.key as keyof ModelMetrics['baseline_cv']]
                const tuned =
                  row.key !== 'dummy_majority'
                    ? m.tuned_cv[row.key as TunableModelKey]
                    : undefined
                return (
                  <tr key={row.key} className={row.isSelected ? 'bg-teal-50/60' : undefined}>
                    <Td>
                      <span className="font-medium text-ink">{base.display_name}</span>
                      {row.isBaseline && (
                        <span className="ml-2 text-micro text-muted">(reference baseline)</span>
                      )}
                    </Td>
                    <Td align="right" mono>{formatMeanStd(base.fold_mean.f1, base.fold_std.f1)}</Td>
                    <Td align="right" mono>
                      {tuned ? formatMeanStd(tuned.best_mean_cv_f1, tuned.std_cv_f1_at_best) : '—'}
                    </Td>
                    {tuned ? (
                      <>
                        <Td align="right" mono>{formatMetric(tuned.mean_cv_accuracy_at_best)}</Td>
                        <Td align="right" mono>{formatMetric(tuned.mean_cv_precision_at_best)}</Td>
                        <Td align="right" mono>{formatMetric(tuned.mean_cv_recall_at_best)}</Td>
                        <Td align="right" mono>{formatMetric(tuned.mean_cv_average_precision_at_best)}</Td>
                        <Td align="right" mono>{formatMetric(tuned.mean_cv_roc_auc_at_best)}</Td>
                      </>
                    ) : (
                      <>
                        <Td align="right">—</Td>
                        <Td align="right">—</Td>
                        <Td align="right">—</Td>
                        <Td align="right">—</Td>
                        <Td align="right">—</Td>
                      </>
                    )}
                    <Td>
                      {row.isSelected ? (
                        <Badge tone="teal">Selected</Badge>
                      ) : row.isBaseline ? (
                        <Badge tone="neutral">Baseline</Badge>
                      ) : (
                        <span className="text-micro text-muted">Candidate</span>
                      )}
                    </Td>
                  </tr>
                )
              })}
            </TBody>
          </TableWrap>
        </CardBody>
      </Card>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <ChartCard
          title="Baseline vs tuned F1 (training CV)"
          scope={m.scope_labels.baseline_cv}
          summary={`Grouped bars comparing baseline and tuned five-fold CV failure F1 per model: Logistic Regression ${m.baseline_cv.logistic_regression.fold_mean.f1.toFixed(4)} → ${m.tuned_cv.logistic_regression.best_mean_cv_f1.toFixed(4)}, Decision Tree ${m.baseline_cv.decision_tree.fold_mean.f1.toFixed(4)} → ${m.tuned_cv.decision_tree.best_mean_cv_f1.toFixed(4)}, Random Forest ${m.baseline_cv.random_forest.fold_mean.f1.toFixed(4)} → ${m.tuned_cv.random_forest.best_mean_cv_f1.toFixed(4)}.`}
        >
          <LazyGroupedBarChart
            data={TUNED_MODELS.map((key) => ({
              name: m.baseline_cv[key].display_name,
              baseline: m.baseline_cv[key].fold_mean.f1,
              tuned: m.tuned_cv[key].best_mean_cv_f1,
            }))}
            series={[
              { key: 'baseline', label: 'Baseline CV F1', color: '#94A3B8' },
              { key: 'tuned', label: 'Tuned CV F1', color: '#0D9488' },
            ]}
            valueFormat={(v) => v.toFixed(4)}
            yAxisLabel="F1 (failure class)"
          />
        </ChartCard>

        <ChartCard
          title="Tuned CV metrics by model"
          scope={m.scope_labels.tuned_cv}
          summary={`Grouped bars of six tuned cross-validation metrics per model at the best grid point. Decision Tree leads F1 with ${m.tuned_cv.decision_tree.best_mean_cv_f1.toFixed(4)}; Random Forest has the highest ROC-AUC (${m.tuned_cv.random_forest.mean_cv_roc_auc_at_best.toFixed(4)}) but lower precision at its best point.`}
          heightClass="h-80"
        >
          <LazyGroupedBarChart
            data={TUNED_MODELS.map((key) => ({
              name: m.baseline_cv[key].display_name.replace(' (majority class)', ''),
              accuracy: m.tuned_cv[key].mean_cv_accuracy_at_best,
              precision: m.tuned_cv[key].mean_cv_precision_at_best,
              recall: m.tuned_cv[key].mean_cv_recall_at_best,
              f1: m.tuned_cv[key].best_mean_cv_f1,
              AP: m.tuned_cv[key].mean_cv_average_precision_at_best,
              'ROC-AUC': m.tuned_cv[key].mean_cv_roc_auc_at_best,
            }))}
            series={[
              { key: 'accuracy', label: 'Accuracy', color: '#0F172A' },
              { key: 'precision', label: 'Precision', color: '#0D9488' },
              { key: 'recall', label: 'Recall', color: '#16A34A' },
              { key: 'f1', label: 'F1', color: '#D97706' },
            ]}
            valueFormat={(v) => v.toFixed(3)}
          />
        </ChartCard>
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Tab 2 — Cross-Validation
// ---------------------------------------------------------------------------

function CrossValidationTab({ m }: { m: ModelMetrics }) {
  return (
    <div className="space-y-6">
      <Alert tone="info" title="Protocol">
        StratifiedKFold, {m.protocol.baseline_cv.cv.n_splits} folds, shuffle ={' '}
        {String(m.protocol.baseline_cv.cv.shuffle)}, random_state {m.protocol.baseline_cv.cv.random_state};{' '}
        {m.protocol.baseline_cv.folds_shared_across_models ? 'the same five folds are shared by every model and the grid search' : ''}.
        Preprocessing is fitted inside each fold — no leakage. {m.protocol.baseline_cv.oof_ap_label}
      </Alert>

      <Card>
        <CardHeader>
          <CardTitle>Per-fold scores (baseline configuration)</CardTitle>
          <CardDescription>Five validation folds per model, failure-class metrics — training data only</CardDescription>
        </CardHeader>
        <CardBody className="space-y-8 px-0 py-0">
          {ALL_MODELS.map((key) => {
            const model = m.baseline_cv[key]
            return (
              <div key={key} className="px-6">
                <h3 className="mb-2 text-caption font-semibold text-ink">
                  {model.display_name}
                  {key === 'dummy_majority' && (
                    <span className="ml-2 font-normal text-muted">— reference baseline</span>
                  )}
                </h3>
                <TableWrap className="mb-4">
                  <THead>
                    <tr>
                      <Th>Fold</Th>
                      {METRIC_KEYS.map((mk) => (
                        <Th key={mk} align="right">{metricLabel(mk)}</Th>
                      ))}
                    </tr>
                  </THead>
                  <TBody>
                    {model.fold_scores.f1.map((_, foldIdx) => (
                      <tr key={foldIdx}>
                        <Td>Fold {foldIdx + 1}</Td>
                        {METRIC_KEYS.map((mk) => (
                          <Td key={mk} align="right" mono>{formatMetric(model.fold_scores[mk][foldIdx])}</Td>
                        ))}
                      </tr>
                    ))}
                    <tr className="bg-workspace">
                      <Td className="font-medium">Mean ± std</Td>
                      {METRIC_KEYS.map((mk) => (
                        <Td key={mk} align="right" mono className="font-medium">
                          {formatMeanStd(model.fold_mean[mk], model.fold_std[mk])}
                        </Td>
                      ))}
                    </tr>
                  </TBody>
                </TableWrap>
              </div>
            )
          })}
        </CardBody>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Pooled out-of-fold (OOF) evidence</CardTitle>
          <CardDescription>
            Each training row predicted exactly once across the five folds; pooled metrics and
            confusion matrices. <InfoHint label="Out-of-fold">Out-of-fold predictions are made for every training row by a model that never saw that row during fitting — an honest, leak-free picture of model behaviour on training data without touching the held-out partition.</InfoHint>
          </CardDescription>
        </CardHeader>
        <CardBody>
          <TableWrap>
            <TableCaption>
              Pooled out-of-fold metrics for all four models: accuracy, precision, recall, F1,
              average precision and ROC-AUC over all 8,000 training rows.
            </TableCaption>
            <THead>
              <tr>
                <Th>Model</Th>
                {METRIC_KEYS.map((mk) => (
                  <Th key={mk} align="right">{metricLabel(mk)}</Th>
                ))}
                <Th>OOF confusion matrix [[TN,FP],[FN,TP]]</Th>
              </tr>
            </THead>
            <TBody>
              {ALL_MODELS.map((key) => (
                <tr key={key}>
                  <Td>{m.baseline_cv[key].display_name}</Td>
                  {METRIC_KEYS.map((mk) => (
                    <Td key={mk} align="right" mono>{formatMetric(m.oof[key].oof_metrics[mk])}</Td>
                  ))}
                  <Td mono>
                    {m.oof[key].oof_confusion_matrix.map((row) => `[${row.join(', ')}]`).join(' ')}
                  </Td>
                </tr>
              ))}
            </TBody>
          </TableWrap>
        </CardBody>
      </Card>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Tab 3 — Hyperparameter Tuning
// ---------------------------------------------------------------------------

function TuningTab({ m }: { m: ModelMetrics }) {
  return (
    <div className="space-y-6">
      <p className="max-w-3xl text-caption text-muted">
        GridSearchCV (refit = {String(m.protocol.search.refit)}) over the approved grids; bounded
        parallelism ({m.protocol.search.bounded_parallelism_note}). Tuned CV metrics are
        model-selection estimates on training data — not independent final evidence.
      </p>
      {TUNED_MODELS.map((key) => {
        const t = m.tuned_cv[key]
        return (
          <Card key={key} className={key === m.selected_model.winner ? 'border-teal-300' : undefined}>
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <CardTitle>{t.display_name}</CardTitle>
                {key === m.selected_model.winner && <Badge tone="teal">Selected model</Badge>}
              </div>
              <CardDescription>
                {t.n_candidates} candidates × {m.protocol.baseline_cv.cv.n_splits} folds = {t.n_fits} fits ·
                best mean CV F1 {formatMeanStd(t.best_mean_cv_f1, t.std_cv_f1_at_best)} · elapsed {t.elapsed_seconds.toFixed(1)} s
              </CardDescription>
            </CardHeader>
            <CardBody className="grid grid-cols-1 gap-6 md:grid-cols-2">
              <div>
                <h3 className="text-caption font-semibold text-ink">Approved search grid</h3>
                <dl className="mt-2 space-y-1.5 text-caption">
                  {Object.entries(t.param_grid).map(([param, values]) => (
                    <div key={param} className="flex gap-2">
                      <dt className="w-56 shrink-0 font-mono text-micro text-muted">{param}</dt>
                      <dd className="font-mono text-ink">
                        [{values.map((v) => (v === null ? 'None' : String(v))).join(', ')}]
                      </dd>
                    </div>
                  ))}
                </dl>
              </div>
              <div>
                <h3 className="text-caption font-semibold text-ink">Best point found</h3>
                <dl className="mt-2 space-y-1.5 text-caption">
                  {Object.entries(t.best_params).map(([param, value]) => (
                    <div key={param} className="flex gap-2">
                      <dt className="w-56 shrink-0 font-mono text-micro text-muted">{param}</dt>
                      <dd className="font-mono font-semibold text-teal-700">
                        {value === null ? 'None' : String(value)}
                      </dd>
                    </div>
                  ))}
                </dl>
              </div>
            </CardBody>
          </Card>
        )
      })}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Tab 4 — Final Evaluation (selected model only, single held-out evaluation)
// ---------------------------------------------------------------------------

function FinalEvaluationTab({ m }: { m: ModelMetrics }) {
  const h = m.heldout
  return (
    <div className="space-y-6">
      <Alert tone="warning" title="Scope of this tab">
        {h.evaluation_scope}. The two losing candidates were <strong>never</strong> evaluated on
        the held-out partition, so no comparison table appears here — that discipline is what
        keeps the test estimate honest.
      </Alert>

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3 lg:grid-cols-6">
        {METRIC_KEYS.map((mk) => (
          <div key={mk} className="rounded-card border border-line bg-card p-4 text-center shadow-card">
            <p className="text-micro font-semibold uppercase tracking-wide text-muted">{metricLabel(mk)}</p>
            <p className="mt-1 font-mono text-headline text-ink">{formatMetric(h.metrics[mk])}</p>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Confusion matrix</CardTitle>
            <CardDescription>
              Model {h.model_version} · {formatNumber(h.n_test_rows)} test rows ({formatNumber(h.n_positive)} failures / {formatNumber(h.n_negative)} non-failures)
            </CardDescription>
          </CardHeader>
          <CardBody>
            <LazyConfusionMatrix matrix={h.confusion_matrix} layoutNote={h.confusion_matrix_layout} />
          </CardBody>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Reading the matrix (beginner-friendly)</CardTitle>
          </CardHeader>
          <CardBody className="space-y-3 text-caption text-muted">
            <p>
              <strong className="text-ink">True positives ({h.confusion_counts.tp}):</strong> failing
              machines the model correctly flagged — these get inspected in time.
            </p>
            <p>
              <strong className="text-ink">False negatives ({h.confusion_counts.fn}):</strong> failures
              the model missed — the machine breaks without warning. In maintenance this is the
              costly error, which is why recall (and F1) drove model selection. The single
              held-out evaluation missed 18 of 68 failures, so recall is {formatMetric(h.metrics.recall)}.
            </p>
            <p>
              <strong className="text-ink">False positives ({h.confusion_counts.fp}):</strong> healthy
              machines flagged unnecessarily — an unnecessary inspection, inconvenient but cheap.
            </p>
            <p>
              <strong className="text-ink">True negatives ({h.confusion_counts.tn}):</strong> healthy
              machines correctly cleared.
            </p>
            <p className="text-micro">{h.recall_sensitivity_note}</p>
          </CardBody>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Classification report</CardTitle>
          <CardDescription>Per-class precision/recall/F1 with support, from the single held-out evaluation</CardDescription>
        </CardHeader>
        <CardBody className="px-0 py-0">
          <TableWrap>
            <TableCaption>
              Classification report for the held-out test partition: class 0 (no failure) and
              class 1 (failure) with macro and weighted averages.
            </TableCaption>
            <THead>
              <tr>
                <Th>Class</Th>
                <Th align="right">Precision</Th>
                <Th align="right">Recall</Th>
                <Th align="right">F1-score</Th>
                <Th align="right">Support</Th>
              </tr>
            </THead>
            <TBody>
              {['0', '1', 'macro avg', 'weighted avg'].map((row) => {
                const r = h.classification_report[row]
                if (!r) return null
                const label =
                  row === '0' ? '0 — no failure' : row === '1' ? '1 — failure' : row
                return (
                  <tr key={row}>
                    <Td>{label}</Td>
                    <Td align="right" mono>{formatMetric(r.precision)}</Td>
                    <Td align="right" mono>{formatMetric(r.recall)}</Td>
                    <Td align="right" mono>{formatMetric(r['f1-score'])}</Td>
                    <Td align="right" mono>{formatNumber(r.support)}</Td>
                  </tr>
                )
              })}
            </TBody>
          </TableWrap>
        </CardBody>
      </Card>

      <Alert tone="info" title="ROC and precision-recall curves">
        The Stage 2 evaluation stored scalar ROC-AUC ({formatMetric(h.metrics.roc_auc)}) and
        average precision ({formatMetric(h.metrics.average_precision)}), but not the curve point
        arrays. To avoid fabricating curve points, the curves below are the VERIFIED Stage 2
        artifacts served read-only by the chart-artifact endpoint (cross-validated evidence) —
        never re-computed in the browser.
      </Alert>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <ChartArtifact
          name="19_roc_curve.png"
          title="ROC curves"
          scope="Stage 2 cross-validated evidence — training partition only"
          summary={`Receiver operating characteristic curves for the candidate models from cross-validated predictions on the training partition, generated by the approved Stage 2 pipeline. The selected model's held-out ROC-AUC is ${formatMetric(h.metrics.roc_auc)} as a single scalar; no held-out curve points were stored or displayed.`}
          alt="ROC curves for the candidate models (cross-validated evidence)"
        />
        <ChartArtifact
          name="18_pr_curve.png"
          title="Precision-Recall curves"
          scope="Stage 2 cross-validated evidence — training partition only"
          summary="Precision-recall curves for the candidate models from cross-validated predictions on the training partition, generated by the approved Stage 2 pipeline. The selected model's held-out average precision is a single stored scalar; no held-out curve points were stored or displayed."
          alt="Precision-recall curves for the candidate models (cross-validated evidence)"
        />
      </div>

      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <ChartArtifact
          name="16_oof_confusion_matrices.png"
          title="Baseline out-of-fold confusion matrices"
          scope="Stage 2 pooled out-of-fold evidence — training partition only"
          summary="Confusion matrices for all four models from pooled out-of-fold predictions on the training partition, generated by the approved Stage 2 pipeline."
          alt="Out-of-fold confusion matrices for all models on the training partition"
        />
        <ChartArtifact
          name="17_test_confusion_matrix.png"
          title="Selected model held-out confusion matrix"
          scope="Single held-out test evaluation — selected model only"
          summary="Confusion matrix of the selected Decision Tree on the single held-out test evaluation, generated by the approved Stage 2 pipeline. Matches the interactive matrix above."
          alt="Held-out test confusion matrix of the selected model"
        />
      </div>
    </div>
  )
}

// ---------------------------------------------------------------------------
// Tab 5 — Feature Importance
// ---------------------------------------------------------------------------

function ImportanceTab({ m }: { m: ModelMetrics }) {
  const fi = m.feature_importance
  const entries = Object.entries(fi.features).sort(
    (a, b) => b[1].mean_f1_drop - a[1].mean_f1_drop,
  )
  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <CardTitle>Global permutation importance (F1)</CardTitle>
          <CardDescription>
            {fi.method} · scoring {fi.scoring} · {fi.n_repeats} repeats · random_state {fi.random_state}
          </CardDescription>
        </CardHeader>
        <CardBody>
          <div className="h-80">
            <LazyHorizontalBarChart
              data={entries.map(([name, v]) => ({ name, value: v.mean_f1_drop, std: v.std_f1_drop }))}
              withErrorBar
              valueFormat={(v) => v.toFixed(3)}
            />
          </div>
          <p className="mt-4 text-caption text-muted">{fi.interpretation_note}</p>
          <Alert tone="warning" className="mt-4" title="Global, not local">
            This chart explains the model's behaviour across the whole test partition. It does{' '}
            <strong>not</strong> explain why one specific prediction was produced — per-prediction
            explanations are a different technique and are not implemented in this project.
          </Alert>
        </CardBody>
      </Card>

      <ChartArtifact
        name="20_feature_importance.png"
        title="Permutation importance — verified Stage 2 artifact"
        scope="Stage 2 evaluation evidence — global, test-partition based"
        summary="Global permutation feature importance of the selected model across all six features, generated by the approved Stage 2 pipeline and served read-only by the backend."
        alt="Bar chart of global permutation feature importance across the six features"
      />
    </div>
  )
}
