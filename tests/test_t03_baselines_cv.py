"""T03 — Baseline models, shared-fold CV and out-of-fold evidence.

Covers authorization section 15 items: all three classifier pipelines,
preprocessing consistency, strict six-feature allowlist, CV fold integrity,
exclusion of test data during fitting, correct metric calculation, and
absence of fabricated results (recomputation from the committed OOF file).

All model fits in this suite use TRAINING-derived data only
(tests/conftest.py); the held-out partition's features are never loaded.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import StratifiedKFold

from ml.data import build_feature_matrix
from ml.features import RAW_FEATURE_COLUMNS, TARGET_COLUMN
from ml.pipelines import (
    ALGORITHM_DISPLAY_NAMES,
    build_pipeline,
    build_preprocessor,
)
from ml.train import make_shared_folds, run_baselines

REPO_ROOT = Path(__file__).resolve().parents[1]
MANDATORY = ["logistic_regression", "decision_tree", "random_forest"]


def _branches(ct):
    """{name: (transformer, columns)} from an unfitted ColumnTransformer."""
    return {name: (trans, cols) for name, trans, cols in ct.transformers}



# ---------------------------------------------------------------------------
# Preprocessing structure
# ---------------------------------------------------------------------------
def test_preprocessor_structure_categorical():
    ct = build_preprocessor(scale_numeric=True)
    cat_trans, cat_cols = _branches(ct)["categorical"]
    steps = dict(cat_trans.steps)
    assert steps["imputer"].strategy == "most_frequent"
    assert steps["onehot"].handle_unknown == "ignore"
    assert list(cat_cols) == ["Type"]


def test_preprocessor_numeric_median_and_conditional_scaling():
    scaled_trans, _ = _branches(build_preprocessor(scale_numeric=True))["numeric"]
    unscaled_trans, _ = _branches(build_preprocessor(scale_numeric=False))["numeric"]
    assert dict(scaled_trans.steps)["imputer"].strategy == "median"
    assert dict(unscaled_trans.steps)["imputer"].strategy == "median"
    assert "scaler" in dict(scaled_trans.steps)
    assert "scaler" not in dict(unscaled_trans.steps)


def test_lr_pipeline_has_scaler_and_trees_do_not():
    for algo, expect_scaler in [
        ("logistic_regression", True),
        ("decision_tree", False),
        ("random_forest", False),
    ]:
        pipe = build_pipeline(algo)
        num_trans, _ = _branches(pipe.named_steps["preprocessor"])["numeric"]
        assert ("scaler" in dict(num_trans.steps)) is expect_scaler, algo


def test_unknown_category_does_not_crash(small_Xy):
    """OneHotEncoder(handle_unknown='ignore') must tolerate unseen types."""
    X, y = small_Xy
    pipe = build_pipeline("logistic_regression")
    pipe.fit(X, y)
    X_bad = X.head(3).copy()
    X_bad["Type"] = "Z"  # unknown machine type
    proba = pipe.predict_proba(X_bad)
    assert proba.shape == (3, 2)


def test_feature_matrix_is_exactly_the_allowlist(full_df):
    feats = build_feature_matrix(full_df)
    assert list(feats.columns) == RAW_FEATURE_COLUMNS
    assert len(feats.columns) == 6


# ---------------------------------------------------------------------------
# Shared-fold integrity
# ---------------------------------------------------------------------------
def test_shared_folds_are_deterministic_and_identical(train_frame):
    X = train_frame[RAW_FEATURE_COLUMNS]
    y = train_frame[TARGET_COLUMN].astype(int)
    folds1 = make_shared_folds(X, y)
    folds2 = list(StratifiedKFold(n_splits=5, shuffle=True, random_state=42).split(X, y))
    assert len(folds1) == 5
    for (tr1, va1), (tr2, va2) in zip(folds1, folds2):
        assert np.array_equal(tr1, tr2) and np.array_equal(va1, va2)


def test_folds_are_stratified(train_frame):
    y = train_frame[TARGET_COLUMN].astype(int)
    folds = make_shared_folds(train_frame[RAW_FEATURE_COLUMNS], y)
    overall_rate = y.mean()
    for _tr, va in folds:
        assert abs(y.iloc[va].mean() - overall_rate) < 0.01


def test_folds_cover_training_rows_exactly_once(train_frame):
    y = train_frame[TARGET_COLUMN].astype(int)
    folds = make_shared_folds(train_frame[RAW_FEATURE_COLUMNS], y)
    union = np.concatenate([va for _tr, va in folds])
    assert len(union) == len(train_frame)
    assert len(np.unique(union)) == len(train_frame)
    assert union.min() >= 0 and union.max() < len(train_frame)


def test_cv_never_sees_test_rows_via_oof_csv(split_manifest, stage2_artifacts):
    """Isolation proof at raw-position level: every out-of-fold prediction row
    in the committed artifact belongs to the TRAINING indices and none to the
    test indices (index bookkeeping only; test features stay untouched)."""
    oof = pd.read_csv(REPO_ROOT / "artifacts" / "stage2" / "oof_baseline_predictions.csv")
    train_positions = set(int(i) for i in split_manifest["train_indices"])
    test_positions = set(int(i) for i in split_manifest["test_indices"])
    rows = set(int(i) for i in oof["raw_row_position"])
    assert rows <= train_positions
    assert not (rows & test_positions)
    assert len(rows) == 8000


# ---------------------------------------------------------------------------
# Baseline CV runs (training-derived subsample)
# ---------------------------------------------------------------------------
def test_baselines_run_all_models_five_folds_each(small_Xy):
    X, y = small_Xy
    folds = make_shared_folds(X, y)
    results = run_baselines(X, y, folds)
    for algo in ["dummy_majority", *MANDATORY]:
        res = results[algo]
        assert res["display_name"] == ALGORITHM_DISPLAY_NAMES[algo]
        for metric in ["accuracy", "precision", "recall", "f1", "average_precision", "roc_auc"]:
            scores = res["fold_scores"][metric]
            assert len(scores) == 5
            assert all(0.0 <= s <= 1.0 for s in scores)
        assert set(res["oof_metrics"]) >= {
            "accuracy", "precision", "recall", "f1", "average_precision", "roc_auc"
        }


def test_oof_metrics_match_manual_recomputation(small_Xy):
    """Anti-fabrication: pooled OOF metrics must be re-derivable from the
    stored OOF predictions themselves."""
    X, y = small_Xy
    results = run_baselines(X, y, make_shared_folds(X, y))
    y_true = y.to_numpy()
    for algo in MANDATORY:
        res = results[algo]
        pred = np.asarray(res["_oof_pred"])
        score = np.asarray(res["_oof_score"])
        assert accuracy_score(y_true, pred) == pytest.approx(res["oof_metrics"]["accuracy"], abs=1e-9)
        assert f1_score(y_true, pred, pos_label=1, zero_division=0) == pytest.approx(
            res["oof_metrics"]["f1"], abs=1e-9)
        assert precision_score(y_true, pred, pos_label=1, zero_division=0) == pytest.approx(
            res["oof_metrics"]["precision"], abs=1e-9)
        assert recall_score(y_true, pred, pos_label=1, zero_division=0) == pytest.approx(
            res["oof_metrics"]["recall"], abs=1e-9)
        assert average_precision_score(y_true, score) == pytest.approx(
            res["oof_metrics"]["average_precision"], abs=1e-9)


def test_dummy_majority_shows_the_accuracy_trap(small_Xy):
    """Accuracy alone crowns the useless model: high accuracy, zero failures caught."""
    X, y = small_Xy
    results = run_baselines(X, y, make_shared_folds(X, y))
    dummy = results["dummy_majority"]["oof_metrics"]
    assert dummy["accuracy"] >= 0.90
    assert dummy["recall"] == 0.0
    assert dummy["f1"] == 0.0


def test_oof_confusion_matrix_layout_and_sum(small_Xy):
    X, y = small_Xy
    results = run_baselines(X, y, make_shared_folds(X, y))
    for algo in ["dummy_majority", *MANDATORY]:
        cm = np.asarray(results[algo]["oof_confusion_matrix"])
        assert cm.shape == (2, 2)
        assert int(cm.sum()) == len(y)
        recomputed = confusion_matrix(y, np.asarray(results[algo]["_oof_pred"]), labels=[0, 1])
        assert np.array_equal(cm, recomputed)


# ---------------------------------------------------------------------------
# Anti-fabrication checks against the committed full-run artifacts
# ---------------------------------------------------------------------------
def test_oof_csv_reproduces_baseline_metrics_artifact(stage2_artifacts):
    """Recompute pooled OOF metrics from the committed per-row prediction file
    and compare with baseline_metrics.json (training rows only)."""
    base = stage2_artifacts["baseline_metrics.json"]["per_model"]
    oof = pd.read_csv(REPO_ROOT / "artifacts" / "stage2" / "oof_baseline_predictions.csv")
    y_true = oof["y_true"].to_numpy()
    assert len(oof) == 8000
    for algo in ["dummy_majority", *MANDATORY]:
        pred = oof[f"y_pred_{algo}"].to_numpy()
        score = oof[f"y_score_{algo}"].to_numpy()
        assert f1_score(y_true, pred, pos_label=1, zero_division=0) == pytest.approx(
            base[algo]["oof_metrics"]["f1"], abs=1e-5)
        assert average_precision_score(y_true, score) == pytest.approx(
            base[algo]["oof_metrics"]["average_precision"], abs=1e-4)
        assert accuracy_score(y_true, pred) == pytest.approx(
            base[algo]["oof_metrics"]["accuracy"], abs=1e-9)


def test_baseline_artifact_confusion_matrices_sum_to_8000(stage2_artifacts):
    per_model = stage2_artifacts["baseline_metrics.json"]["per_model"]
    for algo in ["dummy_majority", *MANDATORY]:
        cm = np.asarray(per_model[algo]["oof_confusion_matrix"])
        assert cm.shape == (2, 2)
        assert int(cm.sum()) == 8000
