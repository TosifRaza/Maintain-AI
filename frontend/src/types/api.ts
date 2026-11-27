/**
 * MAINTAIN AI — TypeScript API contract types (Stage 4).
 *
 * These interfaces are derived from the committed OpenAPI 3.1 schema
 * (`artifacts/api/openapi.json`) and cross-checked against live recorded
 * responses (`tests/fixtures/*.live.json`). They describe the six contract
 * endpoints only — the frontend never invents other endpoints.
 */

// ---------------------------------------------------------------------------
// Health
// ---------------------------------------------------------------------------

export type HealthStatus = 'ok' | 'degraded' | 'unavailable'

export interface HealthResponse {
  status: HealthStatus
  model_loaded: boolean
  model_version: string | null
  model_error: string | null
  database: string
  app: string
  api_version: string
}

// ---------------------------------------------------------------------------
// Prediction
// ---------------------------------------------------------------------------

export type MachineType = 'L' | 'M' | 'H'
export type RiskBand = 'Low' | 'Moderate' | 'High'

/** POST /api/predict request body — exactly six fields (backend rejects extras). */
export interface PredictRequest {
  machine_type: MachineType
  air_temperature: number
  process_temperature: number
  rotational_speed: number
  torque: number
  tool_wear: number
}

/** POST /api/predict response (HTTP 201; persisted). */
export interface PredictResponse {
  prediction_id: number
  machine_failure: 0 | 1
  prediction_label: string
  failure_score: number
  risk_band: RiskBand
  model_version: string
  created_at: string
  recommendation: string
  warnings: string[]
  score_terminology: string
}

// ---------------------------------------------------------------------------
// Prediction history
// ---------------------------------------------------------------------------

export interface PredictionRecord {
  id: number
  created_at: string
  machine_type: MachineType
  air_temperature: number
  process_temperature: number
  rotational_speed: number
  torque: number
  tool_wear: number
  machine_failure: 0 | 1
  failure_score: number
  risk_band: string
  model_version: string
  recommendation: string
  warnings: string[]
}

export interface PredictionsPage {
  items: PredictionRecord[]
  total: number
  limit: number
  offset: number
  ordering: string
}

export interface PredictionListParams {
  limit?: number // 1–100, default 20 (backend contract)
  offset?: number // >= 0
  machine_failure?: 0 | 1
}

// ---------------------------------------------------------------------------
// Structured error envelope (all non-2xx responses)
// ---------------------------------------------------------------------------

export interface ApiErrorEnvelope {
  error: {
    code: string
    message: string
    fields?: string[]
  }
}

// ---------------------------------------------------------------------------
// Dataset summary (GET /api/data/summary — stored Stage 1 artifacts)
// ---------------------------------------------------------------------------

export interface DataSourceInfo {
  name: string
  source_url: string
  doi: string
  license: string
  sha256: string
  summary_generated_at_utc: string
  generator: string
}

export interface FiveNumberStats {
  mean: number
  std: number
  min: number
  q1: number
  median: number
  q3: number
  max: number
}

export interface DataSummary {
  source: DataSourceInfo
  rows: number
  columns: number
  column_names: string[]
  class_counts: {
    scope_note: string
    full_dataset: Record<string, number>
    full_dataset_failure_rate: number
    machine_type_counts_full_dataset: Record<string, number>
    training_partition_scope_note: string
    training_partition: Record<string, number>
    training_partition_failure_rate: number
    test_partition_counts: Record<string, number>
    test_partition_failure_rate: number
    test_partition_note: string
  }
  missing: { scope: string; missing_values_total: number }
  duplicates: {
    scope: string
    exact_duplicate_rows: number
    duplicate_feature_vector_rows: number
  }
  split: {
    train_rows: number
    test_rows: number
    test_size: number
    random_state: number
    overlap_rows: number
    covers_all_rows: boolean
    indices_digest_sha256: string
  }
  training_partition: TrainingPartition
  charts: string[]
  charts_note: string
  scope_notes: { full_dataset: string; training_partition: string }
}

export interface TrainingPartition {
  scope: string
  rows: number
  failures: number
  type_counts: Record<string, number>
  failure_rate_by_type: Record<string, { failures: number; rows: number; rate: number }>
  descriptive_stats: Record<string, FiveNumberStats>
  correlation_pearson: Record<string, Record<string, number>>
  feature_stats_by_class: Record<string, Record<'0' | '1', FiveNumberStats>>
  torque_vs_speed_pearson_r: number
  temperature_difference: {
    mean_k: number
    std_k: number
    min_k: number
    max_k: number
    by_class: Record<'0' | '1', FiveNumberStats>
  }
}

// ---------------------------------------------------------------------------
// Model metrics (GET /api/model/metrics — stored Stage 2 artifacts)
// ---------------------------------------------------------------------------

export type MetricKey =
  | 'accuracy'
  | 'precision'
  | 'recall'
  | 'f1'
  | 'average_precision'
  | 'roc_auc'

export type ModelKey = 'dummy_majority' | 'logistic_regression' | 'decision_tree' | 'random_forest'
export type TunableModelKey = Exclude<ModelKey, 'dummy_majority'>

export interface FoldScores {
  accuracy: number[]
  precision: number[]
  recall: number[]
  f1: number[]
  average_precision: number[]
  roc_auc: number[]
}

export interface MeanStd {
  accuracy: number
  precision: number
  recall: number
  f1: number
  average_precision: number
  roc_auc: number
}

export interface BaselineCvEvidence {
  display_name: string
  baseline_params: string
  fold_scores: FoldScores
  fold_mean: MeanStd
  fold_std: MeanStd
}

export interface OofEvidence {
  display_name: string
  oof_metrics: MeanStd
  oof_confusion_matrix: number[][]
}

export interface TunedCvEvidence {
  display_name: string
  param_grid: Record<string, Array<string | number | null>>
  n_candidates: number
  n_fits: number
  best_params: Record<string, string | number | null>
  best_mean_cv_f1: number
  std_cv_f1_at_best: number
  mean_cv_recall_at_best: number
  mean_cv_precision_at_best: number
  mean_cv_accuracy_at_best: number
  mean_cv_average_precision_at_best: number
  mean_cv_roc_auc_at_best: number
  elapsed_seconds: number
}

export interface SelectedModelRecord {
  algorithm: string
  display_name: string
  hyperparameters: Record<string, string | number | null>
  locked: boolean
  decision_timestamp_utc: string
  selection_rule: string
  winner: string
  runner_up: string
  runner_up_f1_gap: number
  decision_basis: string
  test_partition_accessed_during_selection: boolean
}

export interface HeldoutEvaluation {
  scope: string
  model_version: string
  selected_algorithm: string
  evaluated_at_utc: string
  evaluation_scope: string
  n_test_rows: number
  n_positive: number
  n_negative: number
  metrics: MeanStd
  confusion_matrix: number[][] // [[TN, FP], [FN, TP]]
  confusion_matrix_layout: string
  confusion_counts: { tn: number; fp: number; fn: number; tp: number }
  classification_report: Record<
    string,
    { precision: number; recall: number; 'f1-score': number; support: number }
  >
  recall_sensitivity_note: string
}

export interface FeatureImportance {
  method: string
  scoring: string
  n_repeats: number
  random_state: number
  partition: string
  features: Record<string, { mean_f1_drop: number; std_f1_drop: number }>
  interpretation_note: string
}

export interface ModelMetrics {
  model_version: string
  generated_from: string
  scope_labels: Record<string, string>
  protocol: {
    baseline_cv: {
      cv: { splitter: string; n_splits: number; shuffle: boolean; random_state: number }
      folds_shared_across_models: boolean
      scoring_metrics: MetricKey[]
      oof_ap_label: string
    }
    training_rows: number
    train_failure_count: number
    search: Record<string, string | number>
  }
  baseline_cv: Record<ModelKey, BaselineCvEvidence>
  oof: Record<ModelKey, OofEvidence>
  tuned_cv: Record<TunableModelKey, TunedCvEvidence>
  selected_model: SelectedModelRecord
  heldout: HeldoutEvaluation
  feature_importance: FeatureImportance
  scientific_limitations_note: string
}

// ---------------------------------------------------------------------------
// Stage 5 — batch prediction (POST /api/predict/batch)
// ---------------------------------------------------------------------------

export interface BatchRowResult {
  row_number: number
  machine_type: string
  air_temperature: number
  process_temperature: number
  rotational_speed: number
  torque: number
  tool_wear: number
  machine_failure: 0 | 1
  prediction_label: string
  failure_score: number
  risk_band: RiskBand
  model_version: string
  warnings: string[]
}

export interface BatchRowErrorItem {
  field: string
  code: string
  message: string
}

export interface BatchRowError {
  row_number: number
  errors: BatchRowErrorItem[]
}

export interface BatchPredictionResponse {
  model_version: string
  total_data_rows: number
  valid_rows: number
  invalid_rows: number
  results: BatchRowResult[]
  errors: BatchRowError[]
  persisted: boolean
  scope_note: string
  score_terminology: string
}

// ---------------------------------------------------------------------------
// Stage 5 — simulated monitoring replay (explicitly simulated)
// ---------------------------------------------------------------------------

export interface ReplayMeta {
  simulated: boolean
  total_records: number
  sequence: string
  fields: string[]
  field_units: Record<string, string>
  model_version: string
  dataset: { name: string; doi: string; sha256: string }
  persisted: boolean
  scope_note: string
  provenance_note: string
  recorded_label_note: string
}

export interface ReplayRecord {
  index: number
  total_records: number
  simulated: boolean
  persisted: boolean
  source: { dataset_row_udi: number; partition: string; scope_note: string }
  inputs: {
    machine_type: MachineType
    air_temperature: number
    process_temperature: number
    rotational_speed: number
    torque: number
    tool_wear: number
  }
  recorded: { machine_failure: 0 | 1; note: string }
  inference: {
    machine_failure: 0 | 1
    prediction_label: string
    failure_score: number
    risk_band: RiskBand
    warnings: string[]
    model_version: string
  }
  scope_note: string
}

// ---------------------------------------------------------------------------
// Stage 5 — approved chart artifacts (read-only endpoint)
// ---------------------------------------------------------------------------

/** The 20 approved chart artifacts (artifacts/charts_manifest.json). */
export type ChartArtifactName =
  | '01_class_distribution.png'
  | '02_machine_type_distribution.png'
  | '03_failure_frequency_by_type.png'
  | '04_air_temperature_distribution.png'
  | '05_process_temperature_distribution.png'
  | '06_rotational_speed_distribution.png'
  | '07_torque_distribution.png'
  | '08_tool_wear_distribution.png'
  | '09_correlation_heatmap.png'
  | '10_features_by_failure_class.png'
  | '11_torque_vs_rotational_speed.png'
  | '12_temperature_difference.png'
  | '13_baseline_model_comparison.png'
  | '14_cv_f1_comparison.png'
  | '15_baseline_vs_tuned.png'
  | '16_oof_confusion_matrices.png'
  | '17_test_confusion_matrix.png'
  | '18_pr_curve.png'
  | '19_roc_curve.png'
  | '20_feature_importance.png'
