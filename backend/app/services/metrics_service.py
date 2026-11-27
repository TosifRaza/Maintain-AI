"""Model metrics service: serves the actual stored Stage 2 evaluation artifacts.

Rules (Stage 3 authorization section 5):

- Serves baseline results, five-fold CV scores, tuned comparison, best
  hyperparameters, selected-model details, the single final held-out test
  evaluation, the confusion matrix and the global permutation importance.
- Metrics are NEVER recalculated during API requests; this module only
  validates and reshapes stored artifacts.
- The three evidence types are kept explicitly separate everywhere:
  training 5-fold CV  /  training pooled OOF  /  final held-out test.
- All metric artifacts must agree with the ACTIVE model version; a mismatch
  fails closed with 503 (metrics describing another model must not be
  presented as the active model's performance).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from backend.app.errors import AnalyticsArtifactError

STAGE2_SUBDIR = "stage2"

REQUIRED_FILES = (
    "baseline_metrics.json",
    "tuned_metrics.json",
    "test_metrics.json",
    "feature_importance.json",
    "model_selection_record.json",
)

REQUIRED_KEYS = {
    "baseline_metrics.json": ("artifact", "generated_at_utc", "protocol", "training_rows", "per_model"),
    "tuned_metrics.json": ("artifact", "generated_at_utc", "search", "per_model"),
    "test_metrics.json": (
        "artifact", "evaluated_at_utc", "model_version", "selected_algorithm",
        "evaluation_scope", "n_test_rows", "n_positive", "n_negative", "metrics",
        "confusion_matrix", "confusion_counts",
    ),
    "feature_importance.json": ("artifact", "model_version", "method", "scoring", "partition", "features"),
    "model_selection_record.json": (
        "artifact", "locked", "decision_timestamp_utc", "selected_algorithm",
        "selected_hyperparameters", "selection_rationale", "dataset_sha256",
        "test_partition_accessed_during_training",
    ),
}

BASELINE_MODEL_ORDER = ("dummy_majority", "logistic_regression", "decision_tree", "random_forest")
TUNED_MODEL_ORDER = ("logistic_regression", "decision_tree", "random_forest")

SCOPE_LABELS = {
    "baseline_cv": "training 5-fold cross-validation (per-fold scores; folds shared across models)",
    "oof": "training pooled out-of-fold predictions (each training row predicted exactly once)",
    "tuned_cv": "training 5-fold cross-validation at each model's best grid point (selection evidence)",
    "heldout": "final held-out test partition - evaluated exactly once after the model was locked",
}


def _load_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise AnalyticsArtifactError(
            f"Metrics artifact {path.name} is missing. Stage 2 artifacts are "
            "served as stored; nothing is recalculated or fabricated."
        )
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise AnalyticsArtifactError(
            f"Metrics artifact {path.name} is malformed and cannot be served."
        ) from exc
    if not isinstance(data, dict):
        raise AnalyticsArtifactError(f"Metrics artifact {path.name} has unexpected structure.")
    return data


def load_metrics_bundle(artifacts_dir: Path, active_model_version: str | None) -> dict[str, Any]:
    """Validate stored artifacts and build the GET /api/model/metrics response."""
    stage2 = Path(artifacts_dir) / STAGE2_SUBDIR
    raw = {name: _load_json(stage2 / name) for name in REQUIRED_FILES}

    # Structural validation.
    for name, keys in REQUIRED_KEYS.items():
        missing = [k for k in keys if k not in raw[name]]
        if missing:
            raise AnalyticsArtifactError(
                f"Metrics artifact {name} is missing required field(s): {', '.join(missing)}"
            )

    # Cross-artifact consistency: every versioned artifact must describe the
    # SAME model, and (when the API has a loaded model) the ACTIVE one.
    versioned = {
        "test_metrics.json": raw["test_metrics.json"].get("model_version"),
        "feature_importance.json": raw["feature_importance.json"].get("model_version"),
    }
    distinct = {str(v) for v in versioned.values() if v is not None}
    if len(distinct) > 1:
        raise AnalyticsArtifactError(
            "Metrics artifacts disagree on the model version they describe: "
            + ", ".join(sorted(distinct))
        )
    recorded_version = next(iter(distinct), None)
    if recorded_version is not None and active_model_version is not None \
            and recorded_version != active_model_version:
        raise AnalyticsArtifactError(
            "Stored metrics describe model version "
            f"{recorded_version}, but the active model is {active_model_version}. "
            "Refusing to present metrics of a different model as active performance.",
            code="metrics_model_version_mismatch",
        )

    baseline_raw = raw["baseline_metrics.json"]["per_model"]
    tuned_raw = raw["tuned_metrics.json"]["per_model"]
    selection = raw["model_selection_record.json"]
    test_raw = raw["test_metrics.json"]
    importance_raw = raw["feature_importance.json"]

    baseline_cv: dict[str, Any] = {}
    oof: dict[str, Any] = {}
    for key in BASELINE_MODEL_ORDER:
        if key not in baseline_raw:
            raise AnalyticsArtifactError(
                f"baseline_metrics.json is missing per-model entry '{key}'."
            )
        entry = baseline_raw[key]
        baseline_cv[key] = {
            "display_name": entry["display_name"],
            "baseline_params": entry.get("baseline_params"),
            "fold_scores": entry.get("fold_scores"),
            "fold_mean": entry.get("fold_mean"),
            "fold_std": entry.get("fold_std"),
        }
        oof[key] = {
            "display_name": entry["display_name"],
            "oof_metrics": entry.get("oof_metrics"),
            "oof_confusion_matrix": entry.get("oof_confusion_matrix"),
        }

    tuned_cv: dict[str, Any] = {}
    for key in TUNED_MODEL_ORDER:
        if key not in tuned_raw:
            raise AnalyticsArtifactError(
                f"tuned_metrics.json is missing per-model entry '{key}'."
            )
        entry = tuned_raw[key]
        tuned_cv[key] = {
            "display_name": entry["display_name"],
            "param_grid": entry.get("param_grid"),
            "n_candidates": entry.get("n_candidates"),
            "n_fits": entry.get("n_fits"),
            "best_params": entry.get("best_params"),
            "best_mean_cv_f1": entry.get("best_mean_cv_f1"),
            "std_cv_f1_at_best": entry.get("std_cv_f1_at_best"),
            "mean_cv_recall_at_best": entry.get("mean_cv_recall_at_best"),
            "mean_cv_precision_at_best": entry.get("mean_cv_precision_at_best"),
            "mean_cv_accuracy_at_best": entry.get("mean_cv_accuracy_at_best"),
            "mean_cv_average_precision_at_best": entry.get("mean_cv_average_precision_at_best"),
            "mean_cv_roc_auc_at_best": entry.get("mean_cv_roc_auc_at_best"),
            "elapsed_seconds": entry.get("elapsed_seconds"),
        }

    return {
        "model_version": recorded_version or active_model_version,
        "generated_from": (
            "Stored Stage 2 evaluation artifacts (artifacts/stage2/*.json); "
            "metrics are served as recorded and are NOT recalculated at request time."
        ),
        "scope_labels": SCOPE_LABELS,
        "protocol": {
            "baseline_cv": raw["baseline_metrics.json"]["protocol"],
            "training_rows": raw["baseline_metrics.json"].get("training_rows"),
            "train_failure_count": raw["baseline_metrics.json"].get("train_failure_count"),
            "search": raw["tuned_metrics.json"].get("search"),
        },
        "baseline_cv": baseline_cv,
        "oof": oof,
        "tuned_cv": tuned_cv,
        "selected_model": {
            "algorithm": selection["selected_algorithm"],
            "display_name": selection.get("selected_display_name"),
            "hyperparameters": selection["selected_hyperparameters"],
            "locked": bool(selection["locked"]),
            "decision_timestamp_utc": selection["decision_timestamp_utc"],
            "selection_rule": selection["selection_rationale"].get("rule"),
            "winner": selection["selection_rationale"].get("winner"),
            "runner_up": selection["selection_rationale"].get("runner_up"),
            "runner_up_f1_gap": selection["selection_rationale"].get("runner_up_f1_gap"),
            "decision_basis": selection["selection_rationale"].get("decision_basis"),
            "test_partition_accessed_during_selection": bool(
                selection["test_partition_accessed_during_training"]
            ),
        },
        "heldout": {
            "scope": SCOPE_LABELS["heldout"],
            "model_version": test_raw["model_version"],
            "selected_algorithm": test_raw["selected_algorithm"],
            "evaluated_at_utc": test_raw["evaluated_at_utc"],
            "evaluation_scope": test_raw["evaluation_scope"],
            "n_test_rows": test_raw["n_test_rows"],
            "n_positive": test_raw["n_positive"],
            "n_negative": test_raw["n_negative"],
            "metrics": test_raw["metrics"],
            "confusion_matrix": test_raw["confusion_matrix"],
            "confusion_matrix_layout": test_raw.get("confusion_matrix_layout"),
            "confusion_counts": test_raw["confusion_counts"],
            "classification_report": test_raw.get("classification_report"),
            "recall_sensitivity_note": test_raw.get("recall_sensitivity_note"),
        },
        "feature_importance": {
            "method": importance_raw["method"],
            "scoring": importance_raw["scoring"],
            "n_repeats": importance_raw.get("n_repeats"),
            "random_state": importance_raw.get("random_state"),
            "partition": importance_raw["partition"],
            "features": importance_raw["features"],
            "interpretation_note": importance_raw.get("interpretation_note"),
        },
        "scientific_limitations_note": (
            "Metrics characterize the synthetic AI4I 2020 benchmark; the held-out "
            "test numbers are one single evaluation of one random stratified split "
            "and must not be read as real-plant performance guarantees."
        ),
    }
