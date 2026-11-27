"""Stage 5 feature 1 — batch prediction tests (POST /api/predict/batch).

Covers the Stage 5 authorization section 6 requirements:

- happy path: valid rows predicted through the SAME pipeline as single
  predictions (equivalence check);
- mixed valid/invalid rows: row-wise outcomes with actionable errors;
- structural rejections: empty file, invalid encoding, malformed CSV,
  invalid/missing/duplicate/unexpected headers, >1000 data rows;
- model unavailable -> 503, nothing predicted, nothing persisted;
- non-persistence: the prediction history stays empty after a batch;
- downloadable template: documented headers, formula-injection safe.
"""

from __future__ import annotations

import csv
import io
import json

import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app
from ml.predict import load_model, predict_record

from backend.tests.conftest import IN_RANGE_RECORD, make_settings

HEADER = "machine_type,air_temperature,process_temperature,rotational_speed,torque,tool_wear"


@pytest.fixture()
def client(tmp_path):
    settings = make_settings(tmp_path)
    application = create_app(settings)
    with TestClient(application) as test_client:
        yield test_client


def _upload(client, content: bytes, filename="batch.csv", mime="text/csv"):
    return client.post("/api/predict/batch", files={"file": (filename, content, mime)})


# ---------------------------------------------------------------------------
# Happy path and prediction equivalence
# ---------------------------------------------------------------------------
def test_batch_predicts_valid_rows_and_matches_single_predict(client):
    rows = [
        "L,298.1,308.6,1551,42.8,0",
        "L,299.4,309.8,1380,62.5,230",
        "H,296.5,306.4,1720,33,45",
        "M,298,308,1500,95,80",  # torque outside training range -> warning
    ]
    payload = (HEADER + "\n" + "\n".join(rows) + "\n").encode("utf-8")
    response = _upload(client, payload)
    assert response.status_code == 200
    body = response.json()

    assert body["total_data_rows"] == 4
    assert body["valid_rows"] == 4
    assert body["invalid_rows"] == 0
    assert body["persisted"] is False
    assert body["errors"] == []
    assert [r["row_number"] for r in body["results"]] == [1, 2, 3, 4]

    # Equivalence: each batch row equals a single POST /api/predict call.
    pipeline, metadata, _ = load_model()
    expected_inputs = [
        {"machine_type": "L", "air_temperature": 298.1, "process_temperature": 308.6,
         "rotational_speed": 1551, "torque": 42.8, "tool_wear": 0},
        {"machine_type": "L", "air_temperature": 299.4, "process_temperature": 309.8,
         "rotational_speed": 1380, "torque": 62.5, "tool_wear": 230},
        {"machine_type": "H", "air_temperature": 296.5, "process_temperature": 306.4,
         "rotational_speed": 1720, "torque": 33, "tool_wear": 45},
        {"machine_type": "M", "air_temperature": 298, "process_temperature": 308,
         "rotational_speed": 1500, "torque": 95, "tool_wear": 80},
    ]
    for row_result, record in zip(body["results"], expected_inputs):
        expected = predict_record(pipeline, metadata, record)
        assert row_result["machine_failure"] == expected["predicted_class"]
        assert row_result["failure_score"] == expected["estimated_failure_score"]
        assert row_result["risk_band"] == expected["risk_band"]
        assert row_result["prediction_label"] == expected["prediction"]
        assert row_result["warnings"] == expected["input_warnings"]

    # Out-of-range warning surfaced on row 4 (torque 95 > training max 76.6).
    assert any("outside the training range" in w for w in body["results"][3]["warnings"])


def test_batch_row_fields_match_contract(client):
    payload = (HEADER + "\nL,298.1,308.6,1551,42.8,0\n").encode("utf-8")
    body = _upload(client, payload).json()
    result = body["results"][0]
    for key in ("row_number", "machine_type", "air_temperature", "process_temperature",
                "rotational_speed", "torque", "tool_wear", "machine_failure",
                "prediction_label", "failure_score", "risk_band", "model_version",
                "warnings"):
        assert key in result
    assert body["score_terminology"].startswith("estimated failure score")


def test_batch_mixed_valid_and_invalid_rows(client):
    rows = [
        "L,298.1,308.6,1551,42.8,0",       # 1 valid
        "M,298,308,1500,abc,80",           # 2 invalid number
        "L,298.1,308.6,1551,42.8,0",       # 3 valid
        "X,298.1,308.6,1551,42.8,0",       # 4 invalid category
        "L,-1,308.6,1551,42.8,0",          # 5 out of domain (air temp <= 0)
        "L,298.1,308.6,1551,42.8",         # 6 wrong cell count
    ]
    payload = (HEADER + "\n" + "\n".join(rows) + "\n").encode("utf-8")
    body = _upload(client, payload).json()
    assert body["valid_rows"] == 2
    assert body["invalid_rows"] == 4
    assert [r["row_number"] for r in body["results"]] == [1, 3]
    by_row = {e["row_number"]: e["errors"] for e in body["errors"]}
    assert by_row[2][0]["field"] == "torque"
    assert by_row[2][0]["code"] == "invalid_number"
    assert by_row[4][0]["field"] == "machine_type"
    assert by_row[4][0]["code"] == "invalid_category"
    assert by_row[5][0]["code"] == "out_of_domain"
    assert by_row[6][0]["code"] == "wrong_cell_count"
    assert "exactly" in by_row[6][0]["message"]


# ---------------------------------------------------------------------------
# Structural rejections
# ---------------------------------------------------------------------------
def test_batch_empty_file_rejected(client):
    response = _upload(client, b"")
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "empty_file"


def test_batch_header_only_file_rejected(client):
    response = _upload(client, (HEADER + "\n").encode("utf-8"))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "empty_file"


def test_batch_invalid_encoding_rejected(client):
    # Invalid UTF-8 bytes (0xFF is never valid in UTF-8 text).
    payload = (HEADER + "\nL,298.1,308.6,1551,42.8,0\n").encode("utf-8") + b"\xff\xfe"
    response = _upload(client, payload)
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "invalid_encoding"
    assert "UTF-8" in body["error"]["message"]


def test_batch_binary_payload_rejected_as_malformed(client):
    response = _upload(client, bytes(range(256)) * 16)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "malformed_csv"


def test_batch_missing_header_rejected(client):
    payload = ("machine_type,air_temperature,process_temperature,rotational_speed,torque\n"
               "L,298.1,308.6,1551,42.8\n").encode("utf-8")
    response = _upload(client, payload)
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "invalid_headers"
    assert "missing header(s): tool_wear" in body["error"]["message"]


def test_batch_unexpected_header_rejected(client):
    payload = (HEADER + ",tool_wear_minutes\nL,298.1,308.6,1551,42.8,0,5\n").encode("utf-8")
    response = _upload(client, payload)
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "invalid_headers"
    assert "unexpected header(s): tool_wear_minutes" in body["error"]["message"]


def test_batch_duplicate_header_rejected(client):
    payload = (HEADER + ",torque\nL,298.1,308.6,1551,42.8,0,1\n").encode("utf-8")
    response = _upload(client, payload)
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "invalid_headers"
    assert "duplicate column(s): torque" in body["error"]["message"]


def test_batch_headers_in_different_order_accepted(client):
    payload = ("torque,tool_wear,machine_type,rotational_speed,process_temperature,air_temperature\n"
               "42.8,0,L,1551,308.6,298.1\n").encode("utf-8")
    body = _upload(client, payload).json()
    assert body["valid_rows"] == 1
    assert body["results"][0]["machine_type"] == "L"


def test_batch_more_than_1000_rows_rejected(client):
    payload = (HEADER + "\n" + "L,298.1,308.6,1551,42.8,0\n" * 1001).encode("utf-8")
    response = _upload(client, payload)
    assert response.status_code == 422
    body = response.json()
    assert body["error"]["code"] == "row_limit_exceeded"
    assert "1000" in body["error"]["message"]


def test_batch_exactly_1000_rows_accepted(client):
    payload = (HEADER + "\n" + "L,298.1,308.6,1551,42.8,0\n" * 1000).encode("utf-8")
    body = _upload(client, payload).json()
    assert body["valid_rows"] == 1000
    assert body["total_data_rows"] == 1000


def test_batch_utf8_bom_accepted(client):
    payload = b"\xef\xbb\xbf" + (HEADER + "\nL,298.1,308.6,1551,42.8,0\n").encode("utf-8")
    body = _upload(client, payload).json()
    assert body["valid_rows"] == 1


def test_batch_quoted_cells_and_whitespace_accepted(client):
    # Whitespace around unquoted values is trimmed; a quoted value is
    # unwrapped by the RFC 4180 parser. (A space BEFORE the opening quote
    # is not RFC 4180 quoting and is honestly rejected as invalid.)
    payload = (HEADER + '\nL, 298.1 , 308.6 ,1551,"42.8", 0 \n').encode("utf-8")
    body = _upload(client, payload).json()
    assert body["valid_rows"] == 1
    assert body["results"][0]["torque"] == 42.8


def test_batch_space_before_quote_is_not_rfc4180_quoting(client):
    payload = (HEADER + '\nL,298.1,308.6,1551, "42.8",0\n').encode("utf-8")
    body = _upload(client, payload).json()
    assert body["invalid_rows"] == 1
    assert body["errors"][0]["errors"][0]["code"] == "invalid_number"


def test_batch_nan_and_infinity_literals_rejected(client):
    rows = [
        "L,nan,308.6,1551,42.8,0",
        "L,298.1,308.6,1551,inf,0",
    ]
    payload = (HEADER + "\n" + "\n".join(rows) + "\n").encode("utf-8")
    body = _upload(client, payload).json()
    assert body["invalid_rows"] == 2
    by_row = {e["row_number"]: e["errors"] for e in body["errors"]}
    assert by_row[1][0]["code"] == "non_finite"
    assert by_row[2][0]["code"] == "non_finite"


# ---------------------------------------------------------------------------
# Model unavailable + non-persistence
# ---------------------------------------------------------------------------
def test_batch_with_missing_model_returns_503(tmp_path, missing_model_dir):
    settings = make_settings(tmp_path, MODEL_DIR=missing_model_dir)
    application = create_app(settings)
    with TestClient(application) as client:
        payload = (HEADER + "\nL,298.1,308.6,1551,42.8,0\n").encode("utf-8")
        response = client.post("/api/predict/batch",
                               files={"file": ("batch.csv", payload, "text/csv")})
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "model_unavailable"
        # Nothing was persisted.
        assert client.get("/api/predictions").json()["total"] == 0


def test_batch_is_never_persisted(client):
    payload = (HEADER + "\n" + "L,298.1,308.6,1551,42.8,0\n" * 25).encode("utf-8")
    body = _upload(client, payload).json()
    assert body["valid_rows"] == 25
    assert body["persisted"] is False
    history = client.get("/api/predictions").json()
    assert history["total"] == 0
    assert history["items"] == []


# ---------------------------------------------------------------------------
# Template endpoint
# ---------------------------------------------------------------------------
def test_batch_template_download(client):
    response = client.get("/api/predict/batch/template")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert 'filename="maintain_ai_batch_template_illustrative.csv"' in response.headers["content-disposition"]

    rows = list(csv.reader(io.StringIO(response.text)))
    assert rows[0] == ["machine_type", "air_temperature", "process_temperature",
                       "rotational_speed", "torque", "tool_wear"]
    assert len(rows) == 5  # header + 4 labelled illustrative rows

    # Formula-injection safety: no cell starts with a spreadsheet formula character.
    for row in rows:
        for cell in row:
            assert not cell.startswith(("=", "+", "-", "@", "\t", "\r")), cell

    # The template is itself a valid upload.
    template_upload = _upload(client, response.text.encode("utf-8"), filename="template.csv")
    assert template_upload.status_code == 200
    assert template_upload.json()["valid_rows"] == 4


def test_batch_template_is_documented_as_illustrative(client):
    """The template rows must match the documented illustrative inputs."""
    from backend.app.services.batch_service import TEMPLATE_ROWS

    assert TEMPLATE_ROWS[1] == ["L", "298.1", "308.6", "1551", "42.8", "0"]
    assert TEMPLATE_ROWS[4] == ["M", "298", "308", "1500", "95", "80"]


def test_batch_openapi_schema_registered(client):
    """The batch endpoint appears in the served OpenAPI document."""
    schema = client.get("/openapi.json").json()
    paths = schema["paths"]
    assert "/api/predict/batch" in paths
    assert "/api/predict/batch/template" in paths
    assert "/api/monitoring/replay/meta" in paths
    assert "/api/monitoring/replay/{index}" in paths
    assert "/api/artifacts/charts/{name}" in paths
    post = paths["/api/predict/batch"]["post"]
    assert set(post["responses"]) >= {"200", "413", "422", "503"}
