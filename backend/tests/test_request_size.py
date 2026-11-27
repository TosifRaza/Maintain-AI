"""Stage 5 enhancement C — server-side request-size enforcement tests.

Verifies the documented bounded-reading strategy (backend/app/middleware/
request_size.py):

- Content-Length fast path rejects oversized bodies without reading;
- chunked bodies WITHOUT Content-Length are still bounded (the lying /
  absent header cannot bypass the limit);
- 413 responses carry the structured error envelope;
- GET requests and other paths are unaffected;
- a valid predict request well under the limit still succeeds (the replayed
  body reaches the app intact).
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app

from backend.tests.conftest import IN_RANGE_RECORD, make_settings

PREDICT_LIMIT = 32 * 1024
BATCH_LIMIT = 1024 * 1024 + 64 * 1024  # 1 MiB file + documented multipart overhead


@pytest.fixture()
def client(tmp_path):
    settings = make_settings(tmp_path)
    application = create_app(settings)
    with TestClient(application) as test_client:
        yield test_client


# ---------------------------------------------------------------------------
# /api/predict (JSON body)
# ---------------------------------------------------------------------------
def test_valid_predict_under_limit_succeeds(client):
    response = client.post("/api/predict", json=IN_RANGE_RECORD)
    assert response.status_code == 201
    assert "prediction_id" in response.json()


def test_predict_oversized_content_length_rejected_413(client):
    oversized = dict(IN_RANGE_RECORD)
    oversized["unexpected_padding"] = "x" * (PREDICT_LIMIT + 1024)
    response = client.post(
        "/api/predict",
        # Note: extra field alone would be 422; the padding makes the BODY
        # exceed the limit so the middleware must answer 413 BEFORE
        # validation even sees the body.
        content=_json_bytes(oversized),
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 413
    body = response.json()
    assert body["error"]["code"] == "request_too_large"
    assert "32" in body["error"]["message"] or "32768" in body["error"]["message"]


def _json_bytes(payload) -> bytes:
    import json

    return json.dumps(payload).encode("utf-8")


def test_predict_oversized_body_without_content_length_rejected(client):
    """Chunked upload (no Content-Length): bounded reading must still cap it.

    httpx TestClient sends Content-Length automatically; to simulate its
    absence we post raw bytes via a streaming generator (httpx omits
    Content-Length for byte streams and uses chunked transfer encoding).
    """
    oversized = dict(IN_RANGE_RECORD)
    oversized["unexpected_padding"] = "y" * (PREDICT_LIMIT + 2048)
    payload = _json_bytes(oversized)

    def stream():
        yield payload

    response = client.post(
        "/api/predict",
        content=stream(),
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "request_too_large"


def test_predict_just_under_limit_reaches_validation(client):
    """A body slightly under the limit reaches the app: the payload here is
    invalid (extra field) so the app must answer 422 (not 413) - proving the
    middleware handed the intact body over."""
    padded = dict(IN_RANGE_RECORD)
    padded["unexpected_padding"] = "x" * 1024  # far below 32 KiB
    response = client.post(
        "/api/predict",
        content=_json_bytes(padded),
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "validation_error"


# ---------------------------------------------------------------------------
# /api/predict/batch (multipart body)
# ---------------------------------------------------------------------------
def _csv_bytes(rows: int) -> bytes:
    header = b"machine_type,air_temperature,process_temperature,rotational_speed,torque,tool_wear\n"
    body = b"L,298.1,308.6,1551,42.8,0\n" * rows
    return header + body


def test_batch_oversized_file_part_rejected_413(client):
    # ~1.2 MiB file -> outer body guard (1 MiB + 64 KiB overhead) rejects.
    payload = _csv_bytes(43000)
    assert len(payload) > 1024 * 1024
    response = client.post(
        "/api/predict/batch",
        files={"file": ("big.csv", payload, "text/csv")},
    )
    assert response.status_code == 413
    assert response.json()["error"]["code"] == "request_too_large"


def test_batch_file_over_1mib_but_body_under_guard_rejected_by_endpoint(client):
    """A file just over 1 MiB: the multipart body is under the outer guard
    (1 MiB + 64 KiB) but the ENDPOINT's exact 1 MiB file limit must reject
    it with code file_too_large (413)."""
    # 41,000 rows x 26 bytes + header ≈ 1.0167 MiB file; with multipart
    # framing the body stays under the 1 MiB + 64 KiB outer guard.
    payload = _csv_bytes(41000)
    guard = 1024 * 1024 + 64 * 1024
    assert 1024 * 1024 < len(payload) < guard - 1024  # window + framing margin
    response = client.post(
        "/api/predict/batch",
        files={"file": ("just_over.csv", payload, "text/csv")},
    )
    assert response.status_code == 413
    body = response.json()
    assert body["error"]["code"] == "file_too_large"


def test_batch_valid_upload_under_limits_succeeds(client):
    payload = _csv_bytes(2)
    response = client.post(
        "/api/predict/batch",
        files={"file": ("ok.csv", payload, "text/csv")},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["valid_rows"] == 2
    assert body["persisted"] is False


def test_size_limits_do_not_affect_get_endpoints(client):
    assert client.get("/api/health").status_code == 200
    assert client.get("/api/predictions").status_code == 200
    assert client.get("/api/predictions/export").status_code == 200
