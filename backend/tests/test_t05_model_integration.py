"""T05 - Backend startup, health, model loading and direct-vs-API equivalence.

docs/06 T05: "direct vs API vs reload prediction - same class/score within
tolerance; no retraining." Authorization section 13 adds: backend startup,
health endpoint, model loading and checksum verification, positive-class
score consistency, no retraining during startup or requests.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from ml.predict import predict_record

from backend.tests.conftest import (
    APPROVED_MODEL_VERSION,
    IN_RANGE_RECORD,
    RISKY_IN_RANGE_RECORD,
)

UTC_ISO_RE = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}\+00:00$"


def test_health_reports_ready_state(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["model_loaded"] is True
    assert body["model_version"] == APPROVED_MODEL_VERSION
    assert body["database"] == "ready"
    assert body["model_error"] is None


def test_active_model_is_the_approved_decision_tree(app):
    application, _client = app
    registry = application.state.model
    assert registry is not None
    assert registry.model_version == APPROVED_MODEL_VERSION
    assert registry.metadata["selected_algorithm"] == "decision_tree"
    hyper = registry.metadata["selected_hyperparameters"]
    assert hyper == {"class_weight": None, "max_depth": 10, "min_samples_leaf": 10}
    # Loaded through the trusted chain: checksum fields present and verified
    # (load_model raises before returning on any mismatch).
    pointer = registry.pointer
    assert pointer["model_version"] == APPROVED_MODEL_VERSION


def test_model_loaded_exactly_once_at_startup(client):
    """The registry object is the SAME instance across requests (no reload)."""
    client.get("/api/health")
    registry_1 = client.app.state.model
    client.post("/api/predict", json=IN_RANGE_RECORD)
    registry_2 = client.app.state.model
    assert registry_1 is registry_2


def test_direct_pipeline_vs_api_prediction_equivalence(client):
    """T05 core: the API answer must equal a direct call into ml.predict."""
    registry = client.app.state.model
    direct = predict_record(registry.pipeline, registry.metadata, dict(IN_RANGE_RECORD))

    response = client.post("/api/predict", json=IN_RANGE_RECORD)
    assert response.status_code == 201
    body = response.json()

    assert body["machine_failure"] == direct["predicted_class"]
    assert body["prediction_label"] == direct["prediction"]
    assert body["failure_score"] == pytest.approx(direct["estimated_failure_score"], abs=1e-9)
    assert body["risk_band"] == direct["risk_band"]
    assert body["model_version"] == direct["model_version"]
    assert body["warnings"] == direct["input_warnings"]


def test_direct_pipeline_vs_api_equivalence_risky_record(client):
    registry = client.app.state.model
    direct = predict_record(registry.pipeline, registry.metadata, dict(RISKY_IN_RANGE_RECORD))
    response = client.post("/api/predict", json=RISKY_IN_RANGE_RECORD)
    assert response.status_code == 201
    body = response.json()
    assert body["machine_failure"] == direct["predicted_class"]
    assert body["failure_score"] == pytest.approx(direct["estimated_failure_score"], abs=1e-9)


def test_positive_class_score_consistency(client):
    """The API score is the pipeline's positive-class probability column."""
    import numpy as np
    import pandas as pd

    from ml.features import RAW_FEATURE_COLUMNS

    registry = client.app.state.model
    payload = dict(IN_RANGE_RECORD)
    response = client.post("/api/predict", json=payload)
    body = response.json()

    # Rebuild the raw frame exactly as ml.predict does (single source of truth).
    features = {"Type": payload["machine_type"]}
    api_to_raw = dict(zip(
        ["machine_type", "air_temperature", "process_temperature",
         "rotational_speed", "torque", "tool_wear"],
        RAW_FEATURE_COLUMNS,
    ))
    for api_key, raw_name in api_to_raw.items():
        if api_key != "machine_type":
            features[raw_name] = float(payload[api_key])
    X = pd.DataFrame([features], columns=RAW_FEATURE_COLUMNS)
    X["Type"] = X["Type"].astype(object)
    for col in RAW_FEATURE_COLUMNS[1:]:
        X[col] = X[col].astype(float)

    classes = np.asarray(registry.pipeline.named_steps["classifier"].classes_)
    pos_idx = int(np.where(classes == 1)[0][0])
    expected_score = float(registry.pipeline.predict_proba(X)[0, pos_idx])
    # ml.predict.predict_record reports the score rounded to 6 decimals.
    assert body["failure_score"] == pytest.approx(round(expected_score, 6), abs=1e-9)
    assert classes.tolist() == [0, 1]


def test_no_retraining_occurs(client):
    """Model files are byte-identical after prediction requests (no retrain)."""
    import hashlib

    model_path = Path(client.app.state.settings.model_dir) / "best_model.joblib"
    before = hashlib.sha256(model_path.read_bytes()).hexdigest()
    for _ in range(3):
        client.post("/api/predict", json=IN_RANGE_RECORD)
    after = hashlib.sha256(model_path.read_bytes()).hexdigest()
    assert before == after
    # And the served version is still the frozen one.
    body = client.post("/api/predict", json=IN_RANGE_RECORD).json()
    assert body["model_version"] == APPROVED_MODEL_VERSION


def test_prediction_response_contract_fields(client):
    response = client.post("/api/predict", json=IN_RANGE_RECORD)
    assert response.status_code == 201
    body = response.json()
    # docs/04 contract response fields:
    for key in ("prediction_id", "machine_failure", "failure_score", "risk_band",
                "model_version", "created_at", "recommendation", "warnings"):
        assert key in body, f"missing contract field {key}"
    # Human-readable label + honest terminology (additive documented fields).
    assert body["prediction_label"] in {"Failure", "No Failure"}
    assert "uncalibrated" in body["score_terminology"]
    assert "synthetic" in body["score_terminology"]
    # Class values and score bounds.
    assert body["machine_failure"] in (0, 1)
    assert 0.0 <= body["failure_score"] <= 1.0
    assert body["risk_band"] in {"Low", "Moderate", "High"}
    # Timestamp format: documented fixed-length ISO 8601 UTC.
    import re

    assert re.match(UTC_ISO_RE, body["created_at"])
    # Conservative recommendation wording: no safety guarantee anywhere.
    assert "guarantee" in body["recommendation"] or "not a" in body["recommendation"]


def test_prediction_is_persisted_with_matching_fields(client, settings):
    from backend.app.db.connection import connection
    from backend.app.db.repositories.predictions import count_predictions, get_prediction

    response = client.post("/api/predict", json=IN_RANGE_RECORD)
    body = response.json()
    with connection(settings.db_path) as conn:
        assert count_predictions(conn) == 1
        stored = get_prediction(conn, body["prediction_id"])
    assert stored is not None
    assert stored["machine_type"] == IN_RANGE_RECORD["machine_type"]
    assert stored["air_temperature"] == pytest.approx(IN_RANGE_RECORD["air_temperature"])
    assert stored["torque"] == pytest.approx(IN_RANGE_RECORD["torque"])
    assert stored["machine_failure"] == body["machine_failure"]
    assert stored["failure_score"] == pytest.approx(body["failure_score"], abs=1e-9)
    assert stored["risk_band"] == body["risk_band"]
    assert stored["model_version"] == APPROVED_MODEL_VERSION
    assert stored["created_at"] == body["created_at"]
    assert isinstance(stored["warnings"], list)
