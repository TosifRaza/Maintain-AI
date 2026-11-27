"""Stage 2 training core: baselines, tuning, selection, refit, serialization.

Partition discipline (the central audit rule of this module)
------------------------------------------------------------
This module NEVER touches the test partition's features. It loads the locked
split manifest (committed in Stage 1), keeps only the training row indices,
and passes those rows to every fit. The class-count fields recorded in the
manifest (271 train / 68 test failures) are integrity bookkeeping only.

The flow is ordered so that the model-selection record is written to disk
BEFORE any code path could access test features (ml/evaluate.py does that
afterwards, against the locked record):

    load locked split -> baselines (shared CV folds) -> GridSearchCV tuning
    -> approved selection rule -> model_selection_record.json (LOCK)
    -> refit winner on the entire training partition -> versioned artifacts.

Everything here is deterministic: seed 42 for the split (already locked),
StratifiedKFold(5, shuffle=True, random_state=42) folds shared across models,
fixed random_state on all estimators.

CLI:
    python -m ml.train run            # full Stage 2 training flow
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import shutil
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.model_selection import GridSearchCV, StratifiedKFold, cross_val_predict, cross_validate
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)

from ml.charts import (
    chart_baseline_comparison,
    chart_baseline_vs_tuned,
    chart_cv_f1_comparison,
    chart_oof_confusion_matrices,
)
from ml.data import REPO_ROOT, compute_sha256, load_raw_csv
from ml.features import DATASET_SHA256, RAW_FEATURE_COLUMNS, TARGET_COLUMN
from ml.pipelines import (
    ALGORITHM_DISPLAY_NAMES,
    METRIC_KEYS,
    PARAM_GRIDS,
    REFIT_METRIC,
    SCORING,
    SIMPLICITY_ORDER,
    build_pipeline,
    cv_worker_count,
    grid_candidate_count,
)

ARTIFACTS_DIR = REPO_ROOT / "artifacts" / "stage2"
CHARTS_DIR = REPO_ROOT / "artifacts" / "charts"
SPLIT_MANIFEST_PATH = REPO_ROOT / "artifacts" / "split_manifest.json"
MODELS_DIR = REPO_ROOT / "models"

BASELINE_ALGOS = ["dummy_majority", "logistic_regression", "decision_tree", "random_forest"]
TUNED_ALGOS = ["logistic_regression", "decision_tree", "random_forest"]
CV_PROTOCOL = {"splitter": "StratifiedKFold", "n_splits": 5, "shuffle": True, "random_state": 42}
SEMVER = "v1.0.0"


# ---------------------------------------------------------------------------
# Locked split loading (training rows only)
# ---------------------------------------------------------------------------
def load_locked_split() -> tuple[np.ndarray, np.ndarray, dict]:
    """Load the committed Stage 1 split manifest and verify its integrity.

    Guards: dataset SHA matches the official constant; recomputing the digest
    from the stored indices reproduces the recorded digest. Returns the
    TRAINING row indices only (the caller decides what to do with test index
    bookkeeping; features of test rows are never loaded here).
    """
    manifest = json.loads(SPLIT_MANIFEST_PATH.read_text())
    if manifest["dataset_sha256"] != DATASET_SHA256:
        raise RuntimeError("Split manifest was built from a different dataset file.")
    digest = hashlib.sha256(
        json.dumps(
            {"train": manifest["train_indices"], "test": manifest["test_indices"]},
            separators=(",", ":"),
        ).encode()
    ).hexdigest()
    if digest != manifest["indices_digest_sha256"]:
        raise RuntimeError("Split manifest digest mismatch: indices were altered.")
    return (
        np.asarray(manifest["train_indices"], dtype=int),
        np.asarray(manifest["test_indices"], dtype=int),
        manifest,
    )


def make_shared_folds(X_train: pd.DataFrame, y_train: pd.Series) -> list:
    """Precompute the five folds ONCE and reuse them for every model.

    Precomputing (instead of passing a fresh StratifiedKFold to each call)
    makes 'identical folds across all models' structurally guaranteed rather
    than assumed.
    """
    cv = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
    return list(cv.split(X_train, y_train))


# ---------------------------------------------------------------------------
# Baseline cross-validation with out-of-fold predictions
# ---------------------------------------------------------------------------
def run_baselines(X_train: pd.DataFrame, y_train: pd.Series, folds: list) -> dict:
    """Cross-validate the Dummy floor and the three mandatory models.

    Per model: per-fold scores for all six metrics (mean/std), pooled
    out-of-fold predictions and probabilities -> pooled OOF metrics,
    confusion matrix [[TN, FP], [FN, TP]] and a classification report.
    The pooled score-based AP is labelled 'AP' (average_precision_score),
    not trapezoidal PR-AUC, per docs/03 item 4.
    """
    results: dict[str, dict] = {}
    for algo in BASELINE_ALGOS:
        pipe = build_pipeline(algo)
        t0 = time.perf_counter()
        cv_res = cross_validate(
            pipe, X_train, y_train, scoring=SCORING, cv=folds,
            n_jobs=cv_worker_count(), return_train_score=False, error_score="raise",
        )
        fold_scores = {m: [float(v) for v in cv_res[f"test_{m}"]] for m in METRIC_KEYS}
        oof_pred = cross_val_predict(
            pipe, X_train, y_train, cv=folds, n_jobs=cv_worker_count(),
            method="predict",
        )
        oof_proba = cross_val_predict(
            pipe, X_train, y_train, cv=folds, n_jobs=cv_worker_count(),
            method="predict_proba",
        )
        elapsed = time.perf_counter() - t0

        # Positive-class column: fold-fitted pipelines all have classes_=[0,1]
        # (stratified folds guarantee both classes in every training fold).
        oof_score = oof_proba[:, 1]
        pooled = {
            "accuracy": float(accuracy_score(y_train, oof_pred)),
            "precision": float(precision_score(y_train, oof_pred, pos_label=1, zero_division=0)),
            "recall": float(recall_score(y_train, oof_pred, pos_label=1, zero_division=0)),
            "f1": float(f1_score(y_train, oof_pred, pos_label=1, zero_division=0)),
            "average_precision": float(average_precision_score(y_train, oof_score)),
            "roc_auc": float(roc_auc_score(y_train, oof_score)),
        }
        cm = confusion_matrix(y_train, oof_pred, labels=[0, 1]).tolist()
        report = classification_report(
            y_train, oof_pred, labels=[0, 1], output_dict=True, zero_division=0
        )
        results[algo] = {
            "_oof_pred": oof_pred,
            "_oof_score": oof_score,
            "algorithm": algo,
            "display_name": ALGORITHM_DISPLAY_NAMES[algo],
            "baseline_params": str(pipe.named_steps["classifier"].get_params(deep=False)),
            "fold_scores": fold_scores,
            "fold_mean": {m: float(np.mean(v)) for m, v in fold_scores.items()},
            "fold_std": {m: float(np.std(v)) for m, v in fold_scores.items()},
            "oof_metrics": pooled,
            "oof_confusion_matrix": cm,
            "oof_classification_report": report,
            "oof_probability_note": (
                "column 1 of fold-fitted predict_proba; classes_ verified [0, 1] per fold"
            ),
            "elapsed_seconds": round(elapsed, 3),
        }
    return results


def _strip_private(obj):
    """Remove underscore-prefixed runtime arrays before JSON serialization."""
    if isinstance(obj, dict):
        return {k: _strip_private(v) for k, v in obj.items() if not k.startswith("_")}
    if isinstance(obj, list):
        return [_strip_private(v) for v in obj]
    return obj


# ---------------------------------------------------------------------------
# GridSearchCV tuning (approved grids, verbatim)
# ---------------------------------------------------------------------------
def run_tuning(X_train: pd.DataFrame, y_train: pd.Series, folds: list) -> dict:
    """Grid-search the three mandatory models on training CV folds only.

    refit='f1' (failure-class F1 is the primary optimization metric per the
    authorization); recall / average_precision etc. are recorded alongside via
    the multi-metric scoring dict. Bounded parallelism: 2 outer workers,
    single-threaded forests (ml.pipelines).
    """
    tuned: dict[str, dict] = {}
    for algo in TUNED_ALGOS:
        search = GridSearchCV(
            estimator=build_pipeline(algo),
            param_grid=PARAM_GRIDS[algo],
            scoring=SCORING,
            refit=REFIT_METRIC,
            cv=folds,
            n_jobs=cv_worker_count(),
            return_train_score=False,
            error_score="raise",
        )
        t0 = time.perf_counter()
        search.fit(X_train, y_train)
        elapsed = time.perf_counter() - t0

        best_i = int(search.best_index_)
        cr = search.cv_results_
        best_params = {k: v for k, v in search.best_params_.items()}
        tuned[algo] = {
            "algorithm": algo,
            "display_name": ALGORITHM_DISPLAY_NAMES[algo],
            "param_grid": PARAM_GRIDS[algo],
            "n_candidates": int(len(cr["params"])),
            "expected_candidates": grid_candidate_count(algo),
            "n_fits": int(len(cr["params"])) * 5,
            "scoring_metrics": list(SCORING.keys()),
            "refit_metric": REFIT_METRIC,
            "best_params": best_params,
            "best_mean_cv_f1": float(search.best_score_),
            "std_cv_f1_at_best": float(cr["std_test_f1"][best_i]),
            "mean_cv_recall_at_best": float(cr["mean_test_recall"][best_i]),
            "std_cv_recall_at_best": float(cr["std_test_recall"][best_i]),
            "mean_cv_precision_at_best": float(cr["mean_test_precision"][best_i]),
            "mean_cv_accuracy_at_best": float(cr["mean_test_accuracy"][best_i]),
            "mean_cv_average_precision_at_best": float(cr["mean_test_average_precision"][best_i]),
            "mean_cv_roc_auc_at_best": float(cr["mean_test_roc_auc"][best_i]),
            "elapsed_seconds": round(elapsed, 3),
        }
    return tuned


# ---------------------------------------------------------------------------
# Approved selection rule (docs/03 item 6)
# ---------------------------------------------------------------------------
def select_winner(tuned: dict) -> tuple[str, dict]:
    """Highest mean tuned CV F1 -> higher mean recall on tie -> simpler model.

    Simplicity order: Logistic Regression < Decision Tree < Random Forest
    (docs/03 item 6). F1/recall ties are compared at 6 decimal places so the
    decision is stable against float noise; this is stricter than 'exact
    equality' in practice and documented in the selection record.
    """
    entries = []
    for algo in TUNED_ALGOS:
        t = tuned[algo]
        entries.append(
            {
                "algorithm": algo,
                "mean_cv_f1_6dp": round(t["best_mean_cv_f1"], 6),
                "mean_cv_recall_6dp": round(t["mean_cv_recall_at_best"], 6),
                "simplicity": SIMPLICITY_ORDER[algo],
            }
        )
    ranked = sorted(
        entries,
        key=lambda e: (-e["mean_cv_f1_6dp"], -e["mean_cv_recall_6dp"], e["simplicity"]),
    )
    winner = ranked[0]["algorithm"]
    runner_up = ranked[1]
    rationale = {
        "rule": (
            "1) highest mean tuned training-CV failure F1; 2) tie -> higher mean failure "
            "recall at the same F1; 3) still tied -> simpler model in LR < DT < RF order."
        ),
        "tie_tolerance": "F1 and recall compared rounded to 6 decimal places",
        "ranking": ranked,
        "winner": winner,
        "runner_up": runner_up["algorithm"],
        "runner_up_f1_gap": round(
            tuned[winner]["best_mean_cv_f1"] - tuned[runner_up["algorithm"]]["best_mean_cv_f1"], 6
        ),
        "decision_basis": "training cross-validation only (tuned CV scores are model-selection estimates, not independent final evidence)",
    }
    return winner, rationale


def write_selection_record(
    path: Path,
    winner: str,
    tuned: dict,
    rationale: dict,
    split_manifest: dict,
    dataset_sha: str,
    seeds: dict,
) -> Path:
    """LOCK the decision to disk BEFORE any test access can happen."""
    record = {
        "artifact": "model_selection_record",
        "locked": True,
        "decision_timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "selected_algorithm": winner,
        "selected_display_name": ALGORITHM_DISPLAY_NAMES[winner],
        "selected_hyperparameters": tuned[winner]["best_params"],
        "selection_rationale": rationale,
        "training_cv_metrics": {
            algo: {
                "best_mean_cv_f1": tuned[algo]["best_mean_cv_f1"],
                "std_cv_f1_at_best": tuned[algo]["std_cv_f1_at_best"],
                "mean_cv_recall_at_best": tuned[algo]["mean_cv_recall_at_best"],
                "mean_cv_average_precision_at_best": tuned[algo]["mean_cv_average_precision_at_best"],
            }
            for algo in TUNED_ALGOS
        },
        "dataset_sha256": dataset_sha,
        "split_manifest_digest_sha256": split_manifest["indices_digest_sha256"],
        "split_seed": split_manifest["random_state"],
        "random_seeds": seeds,
        "test_partition_accessed_during_training": False,
        "note": (
            "This record is written before ml/evaluate.py runs. The held-out test "
            "partition is first touched by ml/evaluate.py, strictly after this lock, "
            "for the single final evaluation of the locked model (docs/03 item 6)."
        ),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# Final refit on the entire training partition
# ---------------------------------------------------------------------------
def refit_winner(winner: str, best_params: dict, X_train: pd.DataFrame, y_train: pd.Series):
    """Fit one fresh pipeline (winner algorithm + selected hyperparameters)
    on the ENTIRE training partition. Deterministic (fixed random_state)."""
    pipe = build_pipeline(winner, classifier_params=_plain_params(best_params))
    pipe.fit(X_train, y_train)
    classes = list(pipe.named_steps["classifier"].classes_)
    if classes != [0, 1]:
        raise RuntimeError(f"Unexpected classes_ ordering after refit: {classes}")
    return pipe


# ---------------------------------------------------------------------------
# Metadata and serialization (approved A5 versioning; insert-only)
# ---------------------------------------------------------------------------
def _plain_params(classifier_params: dict) -> dict:
    return {k.replace("classifier__", ""): v for k, v in classifier_params.items()}


def build_metadata(
    version: str,
    winner: str,
    best_params: dict,
    X_train: pd.DataFrame,
    y_train: pd.Series,
    baselines: dict,
    tuned: dict,
    rationale: dict,
    split_manifest: dict,
    dataset_sha: str,
    seeds: dict,
    train_duration_seconds: float,
    artifact_rel_path: str,
    artifact_sha: str,
    artifact_bytes: int,
) -> dict:
    numeric_ranges = {
        col: {
            "min": float(X_train[col].min()),
            "max": float(X_train[col].max()),
            "median": float(X_train[col].median()),
        }
        for col in RAW_FEATURE_COLUMNS[1:]
    }
    return {
        "artifact_type": "model_metadata",
        "schema_version": 1,
        "model_version": version,
        "versioning_convention": "vX.Y.Z-YYYYMMDD-<algorithm>-<run-id>; insert-only, never overwritten",
        "selected_algorithm": winner,
        "selected_display_name": ALGORITHM_DISPLAY_NAMES[winner],
        "selected_hyperparameters": _plain_params(best_params),
        "feature_schema": {
            "raw_columns": RAW_FEATURE_COLUMNS,
            "api_keys": [
                "machine_type", "air_temperature", "process_temperature",
                "rotational_speed", "torque", "tool_wear",
            ],
            "categorical": ["Type"],
            "numeric": RAW_FEATURE_COLUMNS[1:],
            "machine_types": ["L", "M", "H"],
            "preprocessing": {
                "categorical": "most_frequent imputation -> OneHotEncoder(handle_unknown='ignore')",
                "numeric_lr": "median imputation -> StandardScaler",
                "numeric_trees": "median imputation (no scaling)",
                "fitted_inside_cv_folds": True,
            },
        },
        "target_definition": {
            "column": TARGET_COLUMN,
            "positive_class": 1,
            "positive_label": "Failure",
            "negative_label": "No Failure",
        },
        "class_ordering": {
            "classes_": [0, 1],
            "positive_class_index": 1,
            "labels": {"0": "No Failure", "1": "Failure"},
        },
        "decision_threshold": {
            "value": 0.5,
            "note": "sklearn predict() default; NOT tuned against the test partition",
        },
        "risk_band_definition": {
            "Low": "< 0.30", "Moderate": "0.30 - < 0.70", "High": ">= 0.70",
            "note": "heuristic bands on uncalibrated scores; label always comes from predict(), never from the band",
        },
        "training_feature_ranges": numeric_ranges,
        "dataset": {
            "sha256": dataset_sha,
            "rows": int(len(X_train)) + int(split_manifest["test_rows"]),
            "source": "UCI AI4I 2020 Predictive Maintenance Dataset (official UCI archive, CC BY 4.0)",
        },
        "split": {
            "train_rows": int(len(X_train)),
            "test_rows": int(split_manifest["test_rows"]),
            "test_size": split_manifest["test_size"],
            "random_state": split_manifest["random_state"],
            "indices_digest_sha256": split_manifest["indices_digest_sha256"],
        },
        "random_seeds": seeds,
        "cross_validation": {
            "protocol": {"splitter": "StratifiedKFold", "n_splits": 5,
                         "shuffle": True, "random_state": 42,
                         "folds_shared_across_models": True},
            "baseline_mean_f1": {a: baselines[a]["fold_mean"]["f1"] for a in BASELINE_ALGOS},
            "tuned_mean_cv_f1": {a: tuned[a]["best_mean_cv_f1"] for a in TUNED_ALGOS},
            "tuned_std_cv_f1": {a: tuned[a]["std_cv_f1_at_best"] for a in TUNED_ALGOS},
            "primary_metric": "f1 (failure class)",
        },
        "final_test_metrics": None,
        "final_test_metrics_note": (
            "filled by ml/evaluate.py after the single locked test evaluation; "
            "see artifacts/stage2/test_metrics.json"
        ),
        "dependency_versions": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "scikit-learn": sklearn.__version__,
            "joblib": joblib.__version__,
            "platform": platform.platform(),
        },
        "training_timestamp_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "training_duration_seconds": round(train_duration_seconds, 2),
        "artifact": {
            "path": artifact_rel_path,
            "format": "joblib (sklearn Pipeline: ColumnTransformer -> classifier)",
            "sha256": artifact_sha,
            "bytes": artifact_bytes,
        },
        "test_partition_used_in_fitting": False,
        "test_partition_used_in_tuning": False,
        "test_partition_used_in_selection": False,
        "selection_rationale": rationale,
        "known_limitations": [
            "Synthetic benchmark data (AI4I 2020): results characterize the dataset, not real plants.",
            "Scores are model-estimated, uncalibrated probabilities unless a calibration study is added.",
            "Risk bands (Low/Moderate/High) are heuristic display buckets, not reliability guarantees.",
            "The test partition holds 68 failures; one missed failure moves recall by about 1.47 percentage points.",
            "No time-based or cross-plant split: a random stratified split cannot prove future or cross-machine generalization.",
            "Permutation importance describes model behaviour associations, not causes and not individual predictions.",
        ],
    }


def serialize_model(
    pipeline,
    metadata: dict,
    winner: str,
    run_id: str,
) -> dict:
    """Write the immutable versioned artifact + best_model.joblib + pointer."""
    version = metadata["model_version"]
    version_dir = MODELS_DIR / version
    if version_dir.exists():
        raise RuntimeError(f"Refusing to overwrite existing model version: {version_dir}")
    version_dir.mkdir(parents=True)

    model_path = version_dir / "model.joblib"
    joblib.dump(pipeline, model_path)
    sha = compute_sha256(model_path)
    metadata["artifact"] = {
        "path": f"models/{version}/model.joblib",
        "format": "joblib (sklearn Pipeline: ColumnTransformer -> classifier)",
        "sha256": sha,
        "bytes": model_path.stat().st_size,
    }
    meta_path = version_dir / "metadata.json"
    meta_path.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")

    # Stable path for downstream integration (Stage 3 loads this one).
    best_path = MODELS_DIR / "best_model.joblib"
    shutil.copyfile(model_path, best_path)
    best_sha = compute_sha256(best_path)
    pointer = {
        "artifact": "best_model_pointer",
        "model_version": version,
        "versioned_artifact": f"models/{version}/model.joblib",
        "versioned_artifact_sha256": sha,
        "best_model_path": "models/best_model.joblib",
        "best_model_sha256": best_sha,
        "metadata_path": f"models/{version}/metadata.json",
        "selected_algorithm": winner,
        "created_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "note": "best_model.joblib is a byte-identical copy of the versioned artifact; regenerate only via a new approved training run.",
    }
    (MODELS_DIR / "best_model_pointer.json").write_text(
        json.dumps(pointer, indent=2) + "\n", encoding="utf-8"
    )
    return {"version_dir": version_dir, "model_sha256": sha, "best_sha256": best_sha,
            "pointer": pointer}


def make_model_version(winner: str, run_id: str) -> str:
    date_part = datetime.now(timezone.utc).strftime("%Y%m%d")
    return f"{SEMVER}-{date_part}-{winner}-{run_id}"


# ---------------------------------------------------------------------------
# Artifact writers (structured JSON / CSV)
# ---------------------------------------------------------------------------
def write_json(path: Path, payload: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path


def write_oof_csv(path: Path, y_train: pd.Series, raw_positions: np.ndarray,
                  oof_store: dict[str, tuple[np.ndarray, np.ndarray]]) -> Path:
    frame = pd.DataFrame({
        "raw_row_position": raw_positions,
        "y_true": y_train.to_numpy(),
    })
    for algo, (pred, score) in oof_store.items():
        frame[f"y_pred_{algo}"] = pred
        frame[f"y_score_{algo}"] = np.round(score, 6)
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False)
    return path


def write_comparison_csv(path: Path, baselines: dict, tuned: dict) -> Path:
    rows = []
    for algo in BASELINE_ALGOS:
        b = baselines[algo]
        row = {
            "algorithm": algo,
            "display_name": b["display_name"],
            "cv_f1_mean": round(b["fold_mean"]["f1"], 6),
            "cv_f1_std": round(b["fold_std"]["f1"], 6),
            "cv_recall_mean": round(b["fold_mean"]["recall"], 6),
            "cv_precision_mean": round(b["fold_mean"]["precision"], 6),
            "cv_accuracy_mean": round(b["fold_mean"]["accuracy"], 6),
            "cv_average_precision_mean": round(b["fold_mean"]["average_precision"], 6),
            "cv_roc_auc_mean": round(b["fold_mean"]["roc_auc"], 6),
            "oof_f1": round(b["oof_metrics"]["f1"], 6),
            "oof_average_precision": round(b["oof_metrics"]["average_precision"], 6),
        }
        if algo in tuned:
            t = tuned[algo]
            row.update({
                "tuned_best_params": json.dumps(_plain_params(t["best_params"])),
                "tuned_mean_cv_f1": round(t["best_mean_cv_f1"], 6),
                "tuned_std_cv_f1": round(t["std_cv_f1_at_best"], 6),
                "tuned_mean_cv_recall": round(t["mean_cv_recall_at_best"], 6),
                "tuned_mean_cv_average_precision": round(t["mean_cv_average_precision_at_best"], 6),
                "tuning_seconds": t["elapsed_seconds"],
            })
        rows.append(row)
    frame = pd.DataFrame(rows)
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_csv(path, index=False)
    return path


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------
def run_stage2() -> dict:
    run_id = uuid.uuid4().hex[:8]
    seeds = {
        "split_random_state": 42,
        "cv_random_state": 42,
        "estimator_random_state": 42,
        "permutation_importance_random_state": 42,
    }
    t_start = time.perf_counter()

    # --- locked split (training rows only; manifest integrity verified) ---
    train_idx, _test_idx, split_manifest = load_locked_split()
    df = load_raw_csv()
    dataset_sha = compute_sha256(Path(ml_data_default_path()))
    if dataset_sha != DATASET_SHA256:
        raise RuntimeError("Dataset SHA-256 does not match the official archive.")

    y_all = df[TARGET_COLUMN].astype(int)
    train_counts = y_all.iloc[train_idx].value_counts().to_dict()
    if int(train_counts.get(1, 0)) != int(split_manifest["train_class_counts"]["1"]):
        raise RuntimeError("Training failure count does not match the locked manifest.")

    X_train = df.iloc[train_idx][RAW_FEATURE_COLUMNS].copy()
    y_train = y_all.iloc[train_idx]

    folds = make_shared_folds(X_train, y_train)

    # --- baselines (Dummy floor + three mandatory models, shared folds) ---
    print("== Stage 2 | baseline cross-validation (5 shared folds) ==", flush=True)
    baselines = run_baselines(X_train, y_train, folds)
    for algo in BASELINE_ALGOS:
        b = baselines[algo]
        print(
            f"  {ALGORITHM_DISPLAY_NAMES[algo]:<24} "
            f"CV F1 {b['fold_mean']['f1']:.4f} +/- {b['fold_std']['f1']:.4f}   "
            f"OOF recall {b['oof_metrics']['recall']:.4f}   OOF AP {b['oof_metrics']['average_precision']:.4f}",
            flush=True,
        )

    # --- tuning (approved grids, training folds only) ---
    print("== Stage 2 | GridSearchCV on approved grids (refit=f1) ==", flush=True)
    tuned = run_tuning(X_train, y_train, folds)
    for algo in TUNED_ALGOS:
        t = tuned[algo]
        print(
            f"  {ALGORITHM_DISPLAY_NAMES[algo]:<24} "
            f"tuned CV F1 {t['best_mean_cv_f1']:.4f} +/- {t['std_cv_f1_at_best']:.4f}   "
            f"candidates {t['n_candidates']} fits {t['n_fits']}   {t['elapsed_seconds']:.1f}s",
            flush=True,
        )

    # --- selection LOCK (before any possible test access) ---
    winner, rationale = select_winner(tuned)
    record_path = write_selection_record(
        ARTIFACTS_DIR / "model_selection_record.json",
        winner, tuned, rationale, split_manifest, dataset_sha, seeds,
    )
    print(f"== Selection locked: {ALGORITHM_DISPLAY_NAMES[winner]} -> {record_path.name} ==", flush=True)

    # --- refit winner on the entire training partition ---
    pipeline = refit_winner(winner, tuned[winner]["best_params"], X_train, y_train)
    train_duration = time.perf_counter() - t_start

    # --- serialization (insert-only version directory) ---
    version = make_model_version(winner, run_id)
    metadata = build_metadata(
        version=version,
        winner=winner,
        best_params=tuned[winner]["best_params"],
        X_train=X_train,
        y_train=y_train,
        baselines=baselines,
        tuned=tuned,
        rationale=rationale,
        split_manifest=split_manifest,
        dataset_sha=dataset_sha,
        seeds=seeds,
        train_duration_seconds=train_duration,
        artifact_rel_path="pending",
        artifact_sha="pending",
        artifact_bytes=0,
    )
    ser = serialize_model(pipeline, metadata, winner, run_id)
    print(f"== Saved {version} (sha256 {ser['model_sha256'][:16]}...) ==", flush=True)

    # --- structured artifacts ---
    oof_store = {
        algo: (np.asarray(baselines[algo]["_oof_pred"]), np.asarray(baselines[algo]["_oof_score"]))
        for algo in BASELINE_ALGOS
    }
    oof_csv = write_oof_csv(
        ARTIFACTS_DIR / "oof_baseline_predictions.csv",
        y_train, train_idx, oof_store,
    )
    comparison = write_comparison_csv(ARTIFACTS_DIR / "model_comparison_table.csv", baselines, tuned)
    baseline_json = write_json(
        ARTIFACTS_DIR / "baseline_metrics.json",
        {
            "artifact": "baseline_metrics",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "protocol": {
                "cv": CV_PROTOCOL,
                "folds_shared_across_models": True,
                "scoring_metrics": METRIC_KEYS,
                "oof_ap_label": "AP = average_precision_score on pooled out-of-fold scores (not PR-AUC)",
            },
            "training_rows": int(len(X_train)),
            "train_failure_count": int(train_counts.get(1, 0)),
            "per_model": _strip_private(baselines),
        },
    )
    tuned_json = write_json(
        ARTIFACTS_DIR / "tuned_metrics.json",
        {
            "artifact": "tuned_metrics",
            "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "search": {"class": "GridSearchCV", "refit": REFIT_METRIC,
                       "n_outer_workers": cv_worker_count(),
                       "rf_estimator_threads": 1,
                       "bounded_parallelism_note": "docs/03 item 5: 2 outer jobs, single-worker forests"},
            "per_model": tuned,
        },
    )
    selection_json = record_path

    # --- training-side charts (13-16; training rows only) ---
    chart_reg = {}
    chart_reg.update(chart_baseline_comparison(
        {a: baselines[a]["oof_metrics"] for a in BASELINE_ALGOS}, CHARTS_DIR))
    chart_reg.update(chart_cv_f1_comparison(
        {a: baselines[a]["fold_scores"]["f1"] for a in BASELINE_ALGOS}, CHARTS_DIR))
    chart_reg.update(chart_baseline_vs_tuned(
        {a: baselines[a]["fold_mean"]["f1"] for a in TUNED_ALGOS},
        {a: tuned[a]["best_mean_cv_f1"] for a in TUNED_ALGOS}, CHARTS_DIR))
    chart_reg.update(chart_oof_confusion_matrices(
        {a: baselines[a]["oof_confusion_matrix"] for a in TUNED_ALGOS}, CHARTS_DIR))

    summary = {
        "run_id": run_id,
        "winner": winner,
        "model_version": version,
        "model_sha256": ser["model_sha256"],
        "best_model_sha256": ser["best_sha256"],
        "selection_record": str(selection_json.relative_to(REPO_ROOT)),
        "baseline_metrics": str(baseline_json.relative_to(REPO_ROOT)),
        "tuned_metrics": str(tuned_json.relative_to(REPO_ROOT)),
        "oof_predictions_csv": str(oof_csv.relative_to(REPO_ROOT)),
        "comparison_csv": str(comparison.relative_to(REPO_ROOT)),
        "charts": {k: v["file"] for k, v in chart_reg.items()},
        "tuned_mean_cv_f1": {a: tuned[a]["best_mean_cv_f1"] for a in TUNED_ALGOS},
        "train_duration_seconds": round(train_duration, 2),
    }
    return summary


def ml_data_default_path() -> str:
    from ml.data import DEFAULT_DATA_PATH

    return str(DEFAULT_DATA_PATH)


def _cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Stage 2 training core.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("run", help="baselines -> tuning -> selection lock -> refit -> serialize")
    args = parser.parse_args(argv)
    if args.command == "run":
        summary = run_stage2()
        print(json.dumps(summary, indent=2))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(_cli())
