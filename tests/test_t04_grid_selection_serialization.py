"""T04 — Grid search, winner lock, serialization, prediction and metadata.

Covers authorization section 15 items: approved grids searched, deterministic
model selection, selection locked before test access, model serialization and
reload, prediction consistency, positive-class probability extraction,
metadata completeness, artifact integrity, invalid input handling and absence
of fabricated results.

The held-out test partition's FEATURES are never loaded in this suite.
Consistency with test evidence is verified only against the committed
test_metrics.json numbers (arithmetic consistency, no re-evaluation).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import average_precision_score, f1_score, roc_auc_score
from sklearn.model_selection import GridSearchCV

from ml.data import compute_sha256
from ml.features import RAW_FEATURE_COLUMNS, TARGET_COLUMN
from ml.pipelines import (
    PARAM_GRIDS,
    SCORING,
    SIMPLICITY_ORDER,
    build_pipeline,
    grid_candidate_count,
)
from ml.predict import (
    PredictionError,
    load_model,
    predict_record,
    validate_input,
    risk_band,
)
from ml.train import make_shared_folds, refit_winner, select_winner

REPO_ROOT = Path(__file__).resolve().parents[1]
MANDATORY = ["logistic_regression", "decision_tree", "random_forest"]

# Approved grids, copied VERBATIM from docs/03_ML_Experiment_Plan.md item 5.
APPROVED_GRIDS = {
    "logistic_regression": {
        "classifier__C": [0.1, 1, 10],
        "classifier__class_weight": [None, "balanced"],
    },
    "decision_tree": {
        "classifier__max_depth": [3, 5, 10, None],
        "classifier__min_samples_leaf": [1, 5, 10],
        "classifier__class_weight": [None, "balanced"],
    },
    "random_forest": {
        "classifier__n_estimators": [100, 200],
        "classifier__max_depth": [5, 10, None],
        "classifier__min_samples_leaf": [1, 5],
        "classifier__class_weight": [None, "balanced"],
    },
}


def _plain(params: dict) -> dict:
    return {k.replace("classifier__", ""): v for k, v in params.items()}


# ---------------------------------------------------------------------------
# Approved grids
# ---------------------------------------------------------------------------
def test_param_grids_match_the_approved_plan_exactly():
    assert PARAM_GRIDS == APPROVED_GRIDS


def test_grid_candidate_counts():
    assert grid_candidate_count("logistic_regression") == 6
    assert grid_candidate_count("decision_tree") == 24
    assert grid_candidate_count("random_forest") == 24


def test_grid_search_executes_on_training_subsample(small_Xy):
    """A real GridSearchCV run on training-derived data must produce complete
    multi-metric results and best params inside the approved grid."""
    X, y = small_Xy
    search = GridSearchCV(
        build_pipeline("decision_tree"),
        PARAM_GRIDS["decision_tree"],
        scoring=SCORING,
        refit="f1",
        cv=make_shared_folds(X, y),
        n_jobs=2,
        return_train_score=False,
        error_score="raise",
    )
    search.fit(X, y)
    assert len(search.cv_results_["params"]) == 24
    assert search.best_score_ > 0
    assert search.best_params_ in [
        dict(zip(PARAM_GRIDS["decision_tree"].keys(), combo))
        for combo in __import__("itertools").product(*PARAM_GRIDS["decision_tree"].values())
    ]
    for metric in ["f1", "recall", "precision", "accuracy", "average_precision", "roc_auc"]:
        assert f"mean_test_{metric}" in search.cv_results_


# ---------------------------------------------------------------------------
# Tuning artifacts record a complete grid execution
# ---------------------------------------------------------------------------
def test_tuned_metrics_records_full_grid_execution(stage2_artifacts):
    tuned = stage2_artifacts["tuned_metrics.json"]["per_model"]
    for algo in MANDATORY:
        t = tuned[algo]
        assert t["n_candidates"] == grid_candidate_count(algo)
        assert t["expected_candidates"] == t["n_candidates"]
        assert t["n_fits"] == t["n_candidates"] * 5
        assert t["elapsed_seconds"] > 0
        # best params must be an exact member of the approved grid
        for key, value in t["best_params"].items():
            assert key in APPROVED_GRIDS[algo], f"{algo}: {key} not in approved grid"
            assert value in APPROVED_GRIDS[algo][key], f"{algo}: {key}={value!r} not in approved grid"
        assert 0.0 <= t["best_mean_cv_f1"] <= 1.0
        assert t["std_cv_f1_at_best"] >= 0.0


# ---------------------------------------------------------------------------
# Selection record: locked before test access, deterministic rule
# ---------------------------------------------------------------------------
def test_selection_record_is_locked_and_auditable(stage2_artifacts, split_manifest):
    record = stage2_artifacts["model_selection_record.json"]
    assert record["locked"] is True
    assert record["selected_algorithm"] in MANDATORY
    assert record["dataset_sha256"] == split_manifest["dataset_sha256"]
    assert record["split_manifest_digest_sha256"] == split_manifest["indices_digest_sha256"]
    assert record["test_partition_accessed_during_training"] is False
    # timestamp parses
    from datetime import datetime
    datetime.fromisoformat(record["decision_timestamp_utc"])
    # hyperparameters inside the approved grid
    algo = record["selected_algorithm"]
    for key, value in record["selected_hyperparameters"].items():
        assert key in APPROVED_GRIDS[algo], f"{algo}: {key} not in approved grid"
        assert value in APPROVED_GRIDS[algo][key], f"{algo}: {key}={value!r} not in approved grid"


def test_selection_rule_is_deterministic(stage2_artifacts):
    tuned = stage2_artifacts["tuned_metrics.json"]["per_model"]
    winner1, rationale1 = select_winner(tuned)
    winner2, rationale2 = select_winner(tuned)
    assert winner1 == winner2 == stage2_artifacts["model_selection_record.json"]["selected_algorithm"]
    assert rationale1["ranking"] == rationale2["ranking"]


def test_selection_tiebreakers():
    """Synthetic tie cases: equal F1 -> higher recall wins; still tied -> simpler
    model (LR < DT < RF per docs/03 item 6)."""
    tuned = {
        "logistic_regression": {"best_mean_cv_f1": 0.70, "mean_cv_recall_at_best": 0.60,
                                "best_params": {}, "mean_cv_average_precision_at_best": 0.5,
                                "std_cv_f1_at_best": 0.0},
        "decision_tree": {"best_mean_cv_f1": 0.70, "mean_cv_recall_at_best": 0.80,
                          "best_params": {}, "mean_cv_average_precision_at_best": 0.5,
                          "std_cv_f1_at_best": 0.0},
        "random_forest": {"best_mean_cv_f1": 0.70, "mean_cv_recall_at_best": 0.80,
                          "best_params": {}, "mean_cv_average_precision_at_best": 0.5,
                          "std_cv_f1_at_best": 0.0},
    }
    winner, rationale = select_winner(tuned)
    assert winner == "decision_tree"  # recall tie with RF, DT is simpler
    assert rationale["ranking"][0]["algorithm"] == "decision_tree"

    tuned_all_equal = {
        a: {"best_mean_cv_f1": 0.70, "mean_cv_recall_at_best": 0.60, "best_params": {},
            "mean_cv_average_precision_at_best": 0.5, "std_cv_f1_at_best": 0.0}
        for a in MANDATORY
    }
    assert select_winner(tuned_all_equal)[0] == "logistic_regression"


# ---------------------------------------------------------------------------
# Serialization / reload / prediction consistency
# ---------------------------------------------------------------------------
def test_serialization_roundtrip_preserves_predictions(tmp_path, small_Xy):
    X, y = small_Xy
    pipe = build_pipeline("decision_tree", {"max_depth": 5, "random_state": 42})
    pipe.fit(X, y)
    path = tmp_path / "roundtrip.joblib"
    joblib.dump(pipe, path)
    reloaded = joblib.load(path)
    X_probe = X.head(50)
    assert np.array_equal(pipe.predict(X_probe), reloaded.predict(X_probe))
    assert np.array_equal(pipe.predict_proba(X_probe), reloaded.predict_proba(X_probe))


def test_best_model_matches_independent_refit_on_training(train_frame, pointer_metadata):
    """The saved artifact must equal a fresh deterministic refit of the winner
    with the recorded hyperparameters on the full training partition - proving
    both determinism and serialization fidelity (training rows only)."""
    pointer, metadata = pointer_metadata
    winner = metadata["selected_algorithm"]
    params = _plain(metadata["selected_hyperparameters"])
    refitted = refit_winner(
        winner, {f"classifier__{k}": v for k, v in params.items()},
        train_frame[RAW_FEATURE_COLUMNS], train_frame[TARGET_COLUMN].astype(int),
    )
    saved = joblib.load(REPO_ROOT / pointer["best_model_path"])
    probe = train_frame[RAW_FEATURE_COLUMNS].head(300)
    assert np.array_equal(refitted.predict(probe), saved.predict(probe))
    assert np.array_equal(refitted.predict_proba(probe), saved.predict_proba(probe))


def test_positive_class_probability_extraction(pointer_metadata):
    pointer, metadata = pointer_metadata
    pipeline, _meta, _ptr = load_model()
    classes = list(pipeline.named_steps["classifier"].classes_)
    assert classes == metadata["class_ordering"]["classes_"] == [0, 1]
    frame = pd.DataFrame(
        [[  "L", 298.1, 308.6, 1551.0, 42.8, 0.0]],
        columns=RAW_FEATURE_COLUMNS,
    )
    proba = pipeline.predict_proba(frame)[0]
    pos_idx = int(np.where(np.asarray(classes) == 1)[0][0])
    score = proba[pos_idx]
    assert 0.0 <= score <= 1.0
    assert proba.sum() == pytest.approx(1.0, abs=1e-9)


# ---------------------------------------------------------------------------
# Metadata completeness + artifact integrity
# ---------------------------------------------------------------------------
REQUIRED_METADATA_KEYS = [
    "model_version", "selected_algorithm", "selected_hyperparameters",
    "feature_schema", "target_definition", "class_ordering",
    "decision_threshold", "training_feature_ranges", "dataset", "split",
    "random_seeds", "cross_validation", "final_test_metrics",
    "dependency_versions", "training_timestamp_utc", "training_duration_seconds",
    "artifact", "known_limitations",
]


def test_metadata_is_complete(pointer_metadata):
    _pointer, metadata = pointer_metadata
    for key in REQUIRED_METADATA_KEYS:
        assert key in metadata, f"metadata.json missing required key: {key}"
        assert metadata[key] is not None, f"metadata.json key is null: {key}"
    assert metadata["model_version"].startswith("v1.0.0-")
    assert len(metadata["known_limitations"]) >= 3
    assert metadata["decision_threshold"]["value"] == 0.5
    assert metadata["feature_schema"]["raw_columns"] == RAW_FEATURE_COLUMNS


def test_artifact_integrity(pointer_metadata):
    pointer, metadata = pointer_metadata
    best = REPO_ROOT / pointer["best_model_path"]
    versioned = REPO_ROOT / pointer["versioned_artifact"]
    sha_best = compute_sha256(best)
    sha_versioned = compute_sha256(versioned)
    assert sha_best == pointer["best_model_sha256"]
    assert sha_versioned == pointer["versioned_artifact_sha256"]
    assert sha_best == sha_versioned == metadata["artifact"]["sha256"]
    assert metadata["artifact"]["bytes"] == best.stat().st_size


def test_no_test_partition_used_flags(pointer_metadata, stage2_artifacts):
    _pointer, metadata = pointer_metadata
    assert metadata["test_partition_used_in_fitting"] is False
    assert metadata["test_partition_used_in_tuning"] is False
    assert metadata["test_partition_used_in_selection"] is False
    record = stage2_artifacts["model_selection_record.json"]
    assert record["test_partition_accessed_during_training"] is False


# ---------------------------------------------------------------------------
# Prediction validation
# ---------------------------------------------------------------------------
VALID_RECORD = {
    "machine_type": "L", "air_temperature": 298.1, "process_temperature": 308.6,
    "rotational_speed": 1551.0, "torque": 42.8, "tool_wear": 0.0,
}


@pytest.mark.parametrize(
    "mutator,expected_code",
    [
        (lambda r: r.pop("tool_wear"), "missing_fields"),
        (lambda r: r.update({"tool_wear_minutes": 10.0}), "unexpected_fields"),
        (lambda r: r.update({"machine_type": "X"}), "unknown_category"),
        (lambda r: r.update({"machine_type": 3}), "invalid_type"),
        (lambda r: r.update({"torque": "high"}), "invalid_type"),
        (lambda r: r.update({"torque": True}), "invalid_type"),
        (lambda r: r.update({"torque": float("nan")}), "non_finite"),
        (lambda r: r.update({"air_temperature": float("inf")}), "non_finite"),
    ],
)
def test_invalid_inputs_are_rejected(pointer_metadata, mutator, expected_code):
    _pointer, metadata = pointer_metadata
    record = dict(VALID_RECORD)
    mutator(record)
    with pytest.raises(PredictionError) as excinfo:
        validate_input(record, metadata)
    assert excinfo.value.code == expected_code


def test_out_of_range_value_warns_but_predicts(pointer_metadata):
    pointer, metadata = pointer_metadata
    pipeline, _meta, _ptr = load_model()
    record = dict(VALID_RECORD)
    record["torque"] = 95.0  # above the recorded training max (76.6)
    result = predict_record(pipeline, metadata, record)
    assert result["prediction"] in {"Failure", "No Failure"}
    assert any("outside the training range" in w for w in result["input_warnings"])
    assert 0.0 <= result["estimated_failure_score"] <= 1.0


def test_prediction_is_deterministic_across_reloads():
    pipeline_a, metadata_a, _ = load_model()
    pipeline_b, metadata_b, _ = load_model()
    result_a = predict_record(pipeline_a, metadata_a, dict(VALID_RECORD))
    result_b = predict_record(pipeline_b, metadata_b, dict(VALID_RECORD))
    assert result_a["prediction"] == result_b["prediction"]
    assert result_a["estimated_failure_score"] == result_b["estimated_failure_score"]
    assert result_a["model_version"] == result_b["model_version"]


def test_class_label_comes_from_predict_not_band(pointer_metadata):
    """docs/03 item 8: predicted class must come from predict(), never derived
    from the heuristic band."""
    pipeline, metadata, _ = load_model()
    high_score_record = dict(VALID_RECORD)
    high_score_record["torque"] = 70.0
    high_score_record["tool_wear"] = 240.0
    result = predict_record(pipeline, metadata, high_score_record)
    if result["risk_band"] == "High":
        # the band is heuristic; the label must still agree with predict() output,
        # which predict_record reproduces by construction - verify consistency:
        frame = pd.DataFrame([_plain_record(high_score_record)], columns=RAW_FEATURE_COLUMNS)
        pred = int(pipeline.predict(frame)[0])
        assert result["predicted_class"] == pred
        assert result["prediction"] == ("Failure" if pred == 1 else "No Failure")


def _plain_record(record: dict) -> list:
    from ml.predict import API_TO_RAW

    return [record[k] for k in API_TO_RAW]


# ---------------------------------------------------------------------------
# Test-metrics artifact arithmetic consistency (no test features loaded)
# ---------------------------------------------------------------------------
def test_test_metrics_internal_consistency(stage2_artifacts):
    tm = stage2_artifacts["test_metrics.json"]
    cm = np.asarray(tm["confusion_matrix"])
    tn, fp, fn, tp = tm["confusion_counts"]["tn"], tm["confusion_counts"]["fp"], \
        tm["confusion_counts"]["fn"], tm["confusion_counts"]["tp"]
    assert cm.tolist() == [[tn, fp], [fn, tp]]
    assert tn + fp + fn + tp == tm["n_test_rows"] == 2000
    assert fn + tp == tm["n_positive"] == 68
    assert tn + fp == tm["n_negative"] == 1932
    m = tm["metrics"]
    assert m["accuracy"] == pytest.approx((tn + tp) / (tn + fp + fn + tp), abs=1e-9)
    denom_p = tp + fp
    assert m["precision"] == pytest.approx(tp / denom_p if denom_p else 0.0, abs=1e-9)
    denom_r = tp + fn
    assert m["recall"] == pytest.approx(tp / denom_r if denom_r else 0.0, abs=1e-9)
    assert m["f1"] == pytest.approx(
        2 * m["precision"] * m["recall"] / (m["precision"] + m["recall"])
        if (m["precision"] + m["recall"]) else 0.0, abs=1e-9)
    assert 0.0 <= m["average_precision"] <= 1.0
    assert 0.0 <= m["roc_auc"] <= 1.0


def test_metadata_final_test_metrics_match_test_metrics_artifact(pointer_metadata, stage2_artifacts):
    _pointer, metadata = pointer_metadata
    tm = stage2_artifacts["test_metrics.json"]
    assert metadata["final_test_metrics"]["metrics"] == tm["metrics"]
    assert metadata["final_test_metrics"]["confusion_matrix"] == tm["confusion_matrix"]
