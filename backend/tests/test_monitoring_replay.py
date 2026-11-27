"""Stage 5 feature 2 — simulated monitoring replay tests.

Covers the Stage 5 authorization section 7 requirements:

- meta endpoint: honest simulated labels, training-only scope, provenance;
- record endpoint: actual dataset values, live pipeline inference,
  provenance (UDI) matches the official dataset row;
- TRAINING-ONLY selection: replay position i maps to split-manifest
  train_indices[i]; held-out test rows are never served;
- inference equivalence with POST /api/predict for the same values;
- out-of-range index -> 422;
- non-persistence: replay never writes to the prediction history;
- model unavailable -> 503.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app
from ml.predict import load_model, predict_record

from backend.tests.conftest import IN_RANGE_RECORD, make_settings


@pytest.fixture()
def client(tmp_path):
    settings = make_settings(tmp_path)
    application = create_app(settings)
    with TestClient(application) as test_client:
        yield test_client


def test_replay_meta_honest_labels(client):
    response = client.get("/api/monitoring/replay/meta")
    assert response.status_code == 200
    meta = response.json()
    assert meta["simulated"] is True
    assert meta["persisted"] is False
    assert meta["total_records"] == 8000  # training partition only
    assert "TRAINING partition" in meta["scope_note"]
    assert "NOT live sensor monitoring" in meta["scope_note"]
    assert "chronological history" in meta["scope_note"]
    assert meta["dataset"]["doi"] == "10.24432/C5HS5V"
    assert set(meta["fields"]) == {
        "machine_type", "air_temperature", "process_temperature",
        "rotational_speed", "torque", "tool_wear",
    }
    assert meta["model_version"].startswith("v1.0.0-20261127-decision_tree")


def test_replay_first_record_matches_dataset_row_1(client):
    """Position 0 maps to train_indices[0] = dataset row 0 = UDI 1."""
    manifest = json.loads(Path("artifacts/split_manifest.json").read_text())
    first_index = manifest["train_indices"][0]

    response = client.get("/api/monitoring/replay/0")
    assert response.status_code == 200
    record = response.json()
    assert record["simulated"] is True
    assert record["persisted"] is False
    assert record["index"] == 0
    assert record["source"]["partition"] == "training"
    assert record["source"]["dataset_row_udi"] == first_index + 1

    # Actual dataset values (row UDI 1 of the official CSV).
    import pandas as pd

    frame = pd.read_csv("data/raw/ai4i2020.csv", encoding="utf-8-sig")
    row = frame.iloc[first_index]
    assert record["inputs"]["machine_type"] == str(row["Type"])
    assert record["inputs"]["air_temperature"] == float(row["Air temperature [K]"])
    assert record["inputs"]["tool_wear"] == float(row["Tool wear [min]"])
    assert record["recorded"]["machine_failure"] == int(row["Machine failure"])

    # Live inference through the same trained pipeline.
    pipeline, metadata, _ = load_model()
    expected = predict_record(pipeline, metadata, record["inputs"])
    assert record["inference"]["machine_failure"] == expected["predicted_class"]
    assert record["inference"]["failure_score"] == expected["estimated_failure_score"]
    assert record["inference"]["risk_band"] == expected["risk_band"]
    assert record["inference"]["prediction_label"] == expected["prediction"]


def test_replay_sequence_follows_training_manifest_order(client):
    """Positions 0..4 map exactly to the first five training indices."""
    manifest = json.loads(Path("artifacts/split_manifest.json").read_text())
    train_indices = manifest["train_indices"][:5]
    for position, dataset_index in enumerate(train_indices):
        record = client.get(f"/api/monitoring/replay/{position}").json()
        assert record["source"]["dataset_row_udi"] == dataset_index + 1


def test_replay_never_serves_test_partition(client):
    """Every UDI served must belong to the training indices, never to test."""
    manifest = json.loads(Path("artifacts/split_manifest.json").read_text())
    train_udis = {i + 1 for i in manifest["train_indices"]}
    test_udis = {i + 1 for i in manifest["test_indices"]}
    assert not (train_udis & test_udis)

    served = set()
    for position in range(0, 8000, 799):  # sparse but broad sampling
        response = client.get(f"/api/monitoring/replay/{position}")
        assert response.status_code == 200
        served.add(response.json()["source"]["dataset_row_udi"])
    assert served and served.issubset(train_udis)
    assert served.isdisjoint(test_udis)


def test_replay_out_of_range_index_rejected(client):
    response = client.get("/api/monitoring/replay/8000")
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "replay_index_out_of_range"

    response = client.get("/api/monitoring/replay/123456")
    assert response.status_code == 422


def test_replay_never_persists(client):
    """Replaying many records must leave the prediction history untouched."""
    for position in range(5):
        assert client.get(f"/api/monitoring/replay/{position}").status_code == 200
    history = client.get("/api/predictions").json()
    assert history["total"] == 0
    assert history["items"] == []


def test_replay_inference_equivalence_with_single_predict(client):
    """A replayed record fed through POST /api/predict yields the same result."""
    record = client.get("/api/monitoring/replay/42").json()
    inputs = record["inputs"]
    single = client.post("/api/predict", json={
        "machine_type": inputs["machine_type"],
        "air_temperature": inputs["air_temperature"],
        "process_temperature": inputs["process_temperature"],
        "rotational_speed": inputs["rotational_speed"],
        "torque": inputs["torque"],
        "tool_wear": inputs["tool_wear"],
    })
    assert single.status_code == 201
    single_body = single.json()
    assert single_body["machine_failure"] == record["inference"]["machine_failure"]
    assert single_body["failure_score"] == record["inference"]["failure_score"]
    assert single_body["risk_band"] == record["inference"]["risk_band"]
    # But the single POST persists while the replay does not:
    assert client.get("/api/predictions").json()["total"] == 1


def test_replay_meta_with_missing_model_returns_503(tmp_path, missing_model_dir):
    settings = make_settings(tmp_path, MODEL_DIR=missing_model_dir)
    application = create_app(settings)
    with TestClient(application) as client:
        assert client.get("/api/monitoring/replay/meta").status_code == 503
        assert client.get("/api/monitoring/replay/0").status_code == 503


def test_replay_refuses_tampered_dataset(tmp_path):
    """If the dataset bytes do not match the split manifest checksum, the
    replay refuses to serve any record (honest failure, no fabricated data)."""
    import shutil

    settings = make_settings(tmp_path)
    # Point ARTIFACTS_DIR at a temp copy whose split manifest claims a
    # different dataset checksum; the dataset path is resolved relative to
    # ARTIFACTS_DIR.parent, so we need a full temp repo layout.
    repo_copy = tmp_path / "tampered_repo"
    (repo_copy / "data" / "raw").mkdir(parents=True)
    (repo_copy / "artifacts").mkdir(parents=True)
    shutil.copy("data/raw/ai4i2020.csv", repo_copy / "data" / "raw" / "ai4i2020.csv")
    manifest = json.loads(Path("artifacts/split_manifest.json").read_text())
    manifest["dataset_sha256"] = "0" * 64
    (repo_copy / "artifacts" / "split_manifest.json").write_text(json.dumps(manifest))

    tampered_settings = make_settings(tmp_path, ARTIFACTS_DIR=repo_copy / "artifacts")
    # ARTIFACTS_DIR.parent must contain data/raw/ai4i2020.csv:
    # tmp_path / "tampered_repo" / data / raw — but make_settings uses
    # tmp_path for DB only; ARTIFACTS_DIR is overridden explicitly, and its
    # parent is repo_copy, which holds the copied dataset. Correct.
    application = create_app(tampered_settings)
    with TestClient(application) as client:
        response = client.get("/api/monitoring/replay/meta")
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "analytics_artifact_unavailable"
        response = client.get("/api/monitoring/replay/0")
        assert response.status_code == 503
