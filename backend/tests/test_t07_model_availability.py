"""T07 - Missing or incompatible model artifacts: 503 with honest states.

docs/06 T07: "missing or incompatible model - 503, clear unavailable state."
Also covers analytics artifact validation (missing/malformed artifacts -> 503
without fabricated fallbacks) and the degraded database state.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app

from backend.tests.conftest import IN_RANGE_RECORD, make_settings


def _client_for(tmp_path, **overrides):
    settings = make_settings(tmp_path, **overrides)
    application = create_app(settings)
    with TestClient(application) as test_client:
        yield application, test_client


# ---------------------------------------------------------------------------
# Missing model
# ---------------------------------------------------------------------------
def test_missing_model_health_reports_unavailable(tmp_path, missing_model_dir):
    for application, client in _client_for(tmp_path, MODEL_DIR=missing_model_dir):
        response = client.get("/api/health")
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "unavailable"
        assert body["model_loaded"] is False
        assert body["model_version"] is None
        assert body["model_error"] is not None
        assert "pointer" in body["model_error"].lower()


def test_missing_model_predict_returns_503(tmp_path, missing_model_dir):
    for _application, client in _client_for(tmp_path, MODEL_DIR=missing_model_dir):
        response = client.post("/api/predict", json=IN_RANGE_RECORD)
        assert response.status_code == 503
        body = response.json()
        assert body["error"]["code"] == "model_unavailable"


def test_missing_model_metrics_returns_503(tmp_path, missing_model_dir):
    for _application, client in _client_for(tmp_path, MODEL_DIR=missing_model_dir):
        response = client.get("/api/model/metrics")
        assert response.status_code == 503


def test_missing_model_does_not_break_other_endpoints(tmp_path, missing_model_dir):
    """Analytics endpoints stay functional; health stays 200; no crash."""
    for _application, client in _client_for(tmp_path, MODEL_DIR=missing_model_dir):
        assert client.get("/api/health").status_code == 200
        assert client.get("/api/data/summary").status_code == 200
        assert client.get("/api/predictions").status_code == 200
        assert client.get("/api/predictions/export").status_code == 200


# ---------------------------------------------------------------------------
# Corrupted model (checksum mismatch)
# ---------------------------------------------------------------------------
def test_corrupted_model_fails_checksum_and_returns_503(tmp_path, corrupt_model_dir):
    for _application, client in _client_for(tmp_path, MODEL_DIR=corrupt_model_dir):
        health = client.get("/api/health").json()
        assert health["status"] == "unavailable"
        assert "integrity" in health["model_error"].lower()

        response = client.post("/api/predict", json=IN_RANGE_RECORD)
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "model_unavailable"


# ---------------------------------------------------------------------------
# Incompatible metadata (schema contract mismatch)
# ---------------------------------------------------------------------------
def test_incompatible_metadata_is_refused(tmp_path, incompatible_model_dir):
    for application, client in _client_for(tmp_path, MODEL_DIR=incompatible_model_dir):
        assert client.get("/api/health").json()["status"] == "unavailable"
        assert "incompatible" in application.state.model_error
        response = client.post("/api/predict", json=IN_RANGE_RECORD)
        assert response.status_code == 503


# ---------------------------------------------------------------------------
# Database unavailable -> degraded health, persistence failures are 503
# ---------------------------------------------------------------------------
def test_database_failure_gives_degraded_health_and_503_predictions(tmp_path):
    # DB_PATH under a regular FILE makes SQLite open fail (persistence down).
    blocker = tmp_path / "not-a-directory"
    blocker.write_text("this is a file, not a directory")
    for application, client in _client_for(tmp_path, DB_PATH=blocker / "sub" / "test.db"):
        health = client.get("/api/health").json()
        assert health["status"] == "degraded"
        assert health["model_loaded"] is True
        assert health["database"] == "unavailable"

        response = client.post("/api/predict", json=IN_RANGE_RECORD)
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "persistence_error"

        # History reads also degrade to 503 with the same envelope.
        assert client.get("/api/predictions").status_code == 503
        assert client.get("/api/predictions/export").status_code == 503


# ---------------------------------------------------------------------------
# Analytics artifact validation
# ---------------------------------------------------------------------------
def test_missing_artifacts_dir_gives_503_not_fake_data(tmp_path):
    empty = tmp_path / "no_artifacts"
    empty.mkdir()
    for _application, client in _client_for(tmp_path, ARTIFACTS_DIR=empty):
        for path in ("/api/data/summary", "/api/model/metrics"):
            response = client.get(path)
            assert response.status_code == 503
            error = response.json()["error"]
            assert error["code"] == "analytics_artifact_unavailable"
            # Honest failure: no fabricated statistics anywhere in the body.
            assert "9661" not in response.text and "0.0339" not in response.text


def test_malformed_summary_artifact_gives_503(tmp_path):
    import json

    artifacts = tmp_path / "artifacts"
    (artifacts / "stage2").mkdir(parents=True)
    (artifacts / "data_summary.json").write_text("{not valid json")
    (artifacts / "stage2" / "baseline_metrics.json").write_text(json.dumps({}))
    (artifacts / "stage2" / "tuned_metrics.json").write_text(json.dumps({}))
    (artifacts / "stage2" / "test_metrics.json").write_text(json.dumps({}))
    (artifacts / "stage2" / "feature_importance.json").write_text(json.dumps({}))
    (artifacts / "stage2" / "model_selection_record.json").write_text(json.dumps({}))
    for _application, client in _client_for(tmp_path, ARTIFACTS_DIR=artifacts):
        assert client.get("/api/data/summary").status_code == 503
        response = client.get("/api/model/metrics")
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "analytics_artifact_unavailable"


def test_metrics_describing_other_model_are_refused(tmp_path):
    """Metrics of another version must not be presented as active performance."""
    import json
    import shutil

    from backend.tests.conftest import DEFAULT_ARTIFACTS_DIR

    artifacts = tmp_path / "artifacts"
    shutil.copytree(DEFAULT_ARTIFACTS_DIR, artifacts)
    fake = "v0.0.0-not-the-active-model"
    for name in ("test_metrics.json", "feature_importance.json"):
        doc = json.loads((artifacts / "stage2" / name).read_text())
        doc["model_version"] = fake
        (artifacts / "stage2" / name).write_text(json.dumps(doc, indent=2))
    for _application, client in _client_for(tmp_path, ARTIFACTS_DIR=artifacts):
        response = client.get("/api/model/metrics")
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "metrics_model_version_mismatch"
