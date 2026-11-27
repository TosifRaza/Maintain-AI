"""Stage 2 final evaluation: ONE locked-model test evaluation + importance.

Partition discipline
--------------------
This module is the ONLY place in Stage 2 where test-partition features are
loaded, and it refuses to run unless the model-selection record written by
ml/train.py exists and matches the serialized artifact. The evaluation happens
exactly once, after the lock; nothing here may alter the model, threshold,
hyperparameters or preprocessing (docs/03 item 6).

Per docs/03 item 7, global permutation importance is computed on the test
partition AFTER locking, with F1 scoring, repeated permutations and
dispersion. It never feeds back into selection.

CLI:
    python -m ml.evaluate run
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.inspection import permutation_importance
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
    chart_feature_importance,
    chart_pr_curve,
    chart_roc_curve,
    chart_test_confusion_matrix,
)
from ml.data import REPO_ROOT, compute_sha256, load_raw_csv
from ml.features import DATASET_SHA256, RAW_FEATURE_COLUMNS, TARGET_COLUMN
from ml.train import (
    ARTIFACTS_DIR,
    CHARTS_DIR,
    MODELS_DIR,
    SPLIT_MANIFEST_PATH,
    load_locked_split,
)

SELECTION_RECORD_PATH = ARTIFACTS_DIR / "model_selection_record.json"
POINTER_PATH = MODELS_DIR / "best_model_pointer.json"
IMPORTANCE_REPEATS = 10
IMPORTANCE_SCORING = "f1"


# ---------------------------------------------------------------------------
# Guards and artifact loading
# ---------------------------------------------------------------------------
def _guard_artifacts() -> tuple[dict, dict, dict, Path]:
    """Refuse to evaluate unless the lock exists and the artifact matches it."""
    if not SELECTION_RECORD_PATH.exists():
        raise RuntimeError(
            "model_selection_record.json not found - refusing to touch the test "
            "partition before the selection is locked (docs/03 item 6)."
        )
    record = json.loads(SELECTION_RECORD_PATH.read_text())
    if not record.get("locked"):
        raise RuntimeError("Selection record is not locked.")

    if not POINTER_PATH.exists():
        raise RuntimeError("models/best_model_pointer.json not found - run ml.train first.")
    pointer = json.loads(POINTER_PATH.read_text())
    version = pointer["model_version"]
    if record["selected_algorithm"] != pointer["selected_algorithm"]:
        raise RuntimeError("Selection record and best-model pointer disagree.")

    versioned_model = REPO_ROOT / pointer["versioned_artifact"]
    best_model = REPO_ROOT / pointer["best_model_path"]
    if compute_sha256(best_model) != pointer["best_model_sha256"]:
        raise RuntimeError("best_model.joblib checksum mismatch - artifact integrity failure.")
    if compute_sha256(versioned_model) != pointer["versioned_artifact_sha256"]:
        raise RuntimeError("Versioned artifact checksum mismatch.")

    metadata = json.loads((REPO_ROOT / pointer["metadata_path"]).read_text())
    if metadata["model_version"] != version:
        raise RuntimeError("Metadata model_version does not match the pointer.")
    return record, pointer, metadata, best_model


def positive_class_index(pipeline) -> int:
    """Derive the positive-class probability column from classes_ (never assume)."""
    classes = list(pipeline.named_steps["classifier"].classes_)
    if classes != [0, 1]:
        raise RuntimeError(f"Unexpected classes_ ordering: {classes}")
    return int(np.where(np.asarray(classes) == 1)[0][0])


# ---------------------------------------------------------------------------
# The single evaluation
# ---------------------------------------------------------------------------
def run_final_evaluation() -> dict:
    t0 = time.perf_counter()
    record, pointer, metadata, best_model = _guard_artifacts()
    pipeline = joblib.load(best_model)

    # ---- FIRST (and only) access to test-partition features ----
    _train_idx, test_idx, _manifest = load_locked_split()
    df = load_raw_csv()
    dataset_sha = compute_sha256(Path(_default_data_path()))
    if dataset_sha != DATASET_SHA256:
        raise RuntimeError("Dataset SHA-256 does not match the official archive.")
    X_test = df.iloc[test_idx][RAW_FEATURE_COLUMNS].copy()
    y_test = df[TARGET_COLUMN].astype(int).iloc[test_idx]

    pos_idx = positive_class_index(pipeline)
    y_pred = pipeline.predict(X_test)
    proba = pipeline.predict_proba(X_test)
    y_score = proba[:, pos_idx]

    metrics = {
        "accuracy": float(accuracy_score(y_test, y_pred)),
        "precision": float(precision_score(y_test, y_pred, pos_label=1, zero_division=0)),
        "recall": float(recall_score(y_test, y_pred, pos_label=1, zero_division=0)),
        "f1": float(f1_score(y_test, y_pred, pos_label=1, zero_division=0)),
        "average_precision": float(average_precision_score(y_test, y_score)),
        "roc_auc": float(roc_auc_score(y_test, y_score)),
    }
    cm = confusion_matrix(y_test, y_pred, labels=[0, 1]).tolist()
    tn, fp, fn, tp = int(cm[0][0]), int(cm[0][1]), int(cm[1][0]), int(cm[1][1])
    report = classification_report(y_test, y_pred, labels=[0, 1], output_dict=True, zero_division=0)

    n_pos = int((y_test == 1).sum())
    n_neg = int((y_test == 0).sum())

    # ---- post-lock permutation importance (docs/03 item 7) ----
    print("== Permutation importance (post-lock, test partition, F1 scoring) ==", flush=True)
    perm = permutation_importance(
        pipeline, X_test, y_test,
        scoring=IMPORTANCE_SCORING,
        n_repeats=IMPORTANCE_REPEATS,
        random_state=42,
        n_jobs=2,
    )
    importance = {
        name: {
            "mean_f1_drop": round(float(perm.importances_mean[i]), 6),
            "std_f1_drop": round(float(perm.importances_std[i]), 6),
        }
        for i, name in enumerate(RAW_FEATURE_COLUMNS)
    }

    test_metrics = {
        "artifact": "test_metrics",
        "evaluated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "model_version": metadata["model_version"],
        "selected_algorithm": record["selected_algorithm"],
        "selection_record_digest": hashlib.sha256(SELECTION_RECORD_PATH.read_bytes()).hexdigest(),
        "evaluation_scope": (
            "final held-out test partition; evaluated exactly once after the model "
            "was locked on training CV evidence (docs/03 item 6)"
        ),
        "n_test_rows": int(len(y_test)),
        "n_positive": n_pos,
        "n_negative": n_neg,
        "positive_class_index": pos_idx,
        "score_source": f"predict_proba column {pos_idx} (classes_ verified [0, 1])",
        "metrics": metrics,
        "confusion_matrix_layout": "[[TN, FP], [FN, TP]]",
        "confusion_matrix": cm,
        "confusion_counts": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
        "classification_report": report,
        "recall_sensitivity_note": (
            f"The test partition holds {n_pos} failures; a single missed failure moves "
            f"recall by about {100.0 / n_pos:.2f} percentage points."
        ),
        "elapsed_seconds": round(time.perf_counter() - t0, 3),
    }

    importance_json = {
        "artifact": "feature_importance",
        "model_version": metadata["model_version"],
        "method": "sklearn.inspection.permutation_importance on the full pipeline",
        "scoring": IMPORTANCE_SCORING,
        "n_repeats": IMPORTANCE_REPEATS,
        "random_state": 42,
        "partition": "final held-out test, computed AFTER the model was locked (docs/03 item 7)",
        "features": importance,
        "interpretation_note": (
            "Values describe how much failure-class F1 drops when one input column is "
            "randomly shuffled. They are associations with model behaviour - not "
            "causes, and not explanations of individual predictions. Original six "
            "feature names preserved."
        ),
    }

    # ---- write artifacts ----
    test_path = ARTIFACTS_DIR / "test_metrics.json"
    test_path.parent.mkdir(parents=True, exist_ok=True)
    test_path.write_text(json.dumps(test_metrics, indent=2) + "\n", encoding="utf-8")
    imp_path = ARTIFACTS_DIR / "feature_importance.json"
    imp_path.write_text(json.dumps(importance_json, indent=2) + "\n", encoding="utf-8")

    # ---- backfill metadata.json with the final test metrics (append-only field) ----
    meta_path = REPO_ROOT / pointer["metadata_path"]
    meta = json.loads(meta_path.read_text())
    if meta.get("final_test_metrics") is not None:
        raise RuntimeError("metadata.json already contains final test metrics; refusing to overwrite history.")
    meta["final_test_metrics"] = {
        "evaluated_at_utc": test_metrics["evaluated_at_utc"],
        "metrics": metrics,
        "confusion_matrix": cm,
        "confusion_counts": {"tn": tn, "fp": fp, "fn": fn, "tp": tp},
        "n_positive": n_pos,
        "n_negative": n_neg,
        "test_metrics_artifact": "artifacts/stage2/test_metrics.json",
    }
    meta["final_test_metrics_note"] = (
        "Recorded by ml/evaluate.py after the single locked test evaluation; "
        "model artifact itself unchanged (checksum below still valid)."
    )
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")

    # ---- charts 17-20 (values come from the computed results above) ----
    model_label = metadata["selected_display_name"]
    charts = {}
    charts.update(chart_test_confusion_matrix(cm, model_label, CHARTS_DIR))
    charts.update(chart_pr_curve(
        np.asarray(y_test), np.asarray(y_score), metrics["average_precision"],
        model_label, CHARTS_DIR))
    charts.update(chart_roc_curve(
        np.asarray(y_test), np.asarray(y_score), metrics["roc_auc"],
        model_label, CHARTS_DIR))
    charts.update(chart_feature_importance(importance, model_label, CHARTS_DIR))

    # ---- console report ----
    print("== Final held-out test evaluation (evaluated once, after lock) ==", flush=True)
    print(f"  Model            : {metadata['model_version']}", flush=True)
    print(f"  Test rows        : {len(y_test)}  (positive {n_pos} / negative {n_neg})", flush=True)
    print(f"  Accuracy         : {metrics['accuracy']:.4f}", flush=True)
    print(f"  Precision (fail) : {metrics['precision']:.4f}", flush=True)
    print(f"  Recall (fail)    : {metrics['recall']:.4f}", flush=True)
    print(f"  F1 (fail)        : {metrics['f1']:.4f}", flush=True)
    print(f"  AP               : {metrics['average_precision']:.4f}", flush=True)
    print(f"  ROC-AUC          : {metrics['roc_auc']:.4f}", flush=True)
    print(f"  Confusion [[TN,FP],[FN,TP]]: {cm}", flush=True)
    print(f"  {test_metrics['recall_sensitivity_note']}", flush=True)
    print(f"  Test metrics     : {test_path}", flush=True)
    print(f"  Importance       : {imp_path}", flush=True)

    return {
        "test_metrics": test_metrics,
        "importance": importance,
        "charts": {k: v["file"] for k, v in charts.items()},
    }


def _default_data_path() -> str:
    from ml.data import DEFAULT_DATA_PATH

    return str(DEFAULT_DATA_PATH)


def _cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Stage 2 final evaluation (locked model, one test pass).")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("run", help="guard locks -> evaluate once -> permutation importance -> artifacts")
    args = parser.parse_args(argv)
    if args.command == "run":
        run_final_evaluation()
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(_cli())
