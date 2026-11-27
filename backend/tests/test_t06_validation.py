"""T06 - Strict request validation: 422s with zero persisted records.

docs/06 T06: "invalid category, missing fields, nonfinite/negative values -
422, no saved record." Authorization section 13 adds: unexpected-field
rejection and boolean rejection in numeric fields.
"""

from __future__ import annotations

import json

import pytest

from backend.app.db.connection import connection
from backend.app.db.repositories.predictions import count_predictions

from backend.tests.conftest import IN_RANGE_RECORD


def _base(**changes) -> dict:
    record = dict(IN_RANGE_RECORD)
    record.update(changes)
    return record


INVALID_CASES = [
    # (case label, payload)
    ("missing tool_wear", {k: v for k, v in _base().items() if k != "tool_wear"}),
    ("missing torque", {k: v for k, v in _base().items() if k != "torque"}),
    ("missing air_temperature", {k: v for k, v in _base().items() if k != "air_temperature"}),
    ("missing machine_type", {k: v for k, v in _base().items() if k != "machine_type"}),
    ("unexpected extra field", _base(tool_wear_minutes=10)),
    ("unexpected id field", _base(prediction_id=999)),
    ("invalid category 'X'", _base(machine_type="X")),
    ("lowercase category 'l'", _base(machine_type="l")),
    ("numeric category 1", _base(machine_type=1)),
    ("string in numeric field", _base(torque="42.8")),
    ("string temperature", _base(air_temperature="298.1")),
    ("boolean torque", _base(torque=True)),
    ("boolean rotational_speed", _base(rotational_speed=False)),
    ("boolean tool_wear", _base(tool_wear=True)),
    ("NaN torque", None),  # special: NaN is injected below
    ("Infinity temperature", None),
    ("negative air_temperature", _base(air_temperature=-298.1)),
    ("zero air_temperature (exclusiveMinimum)", _base(air_temperature=0)),
    ("negative rotational_speed", _base(rotational_speed=-1500)),
    ("zero rotational_speed (exclusiveMinimum)", _base(rotational_speed=0)),
    ("negative torque", _base(torque=-1.0)),
    ("negative tool_wear", _base(tool_wear=-5.0)),
    ("null torque", _base(torque=None)),
    ("null machine_type", _base(machine_type=None)),
    ("list instead of number", _base(torque=[42.8])),
    ("object instead of number", _base(tool_wear={"minutes": 10})),
]


def _payload_for(label: str) -> dict:
    if label == "NaN torque":
        record = _base()
        return _with_nan(record)
    if label == "Infinity temperature":
        record = _base()
        record["air_temperature"] = float("inf")
        return record
    return next(case for case_label, case in INVALID_CASES if case_label == label)


def _with_nan(record: dict) -> dict:
    # Raw JSON text with a NaN literal (Python's JSON parser accepts it;
    # the contract and Pydantic must reject it).
    record["torque"] = float("nan")
    return record


def _post(client, label: str):
    """POST a case; NaN/Infinity travel as raw JSON text literals
    (permissive JSON extensions that the API must still reject)."""
    payload = _payload_for(label)
    if label in ("NaN torque", "Infinity temperature"):
        text = json.dumps(payload, allow_nan=True)  # emits NaN / Infinity
        return client.post(
            "/api/predict",
            content=text,
            headers={"Content-Type": "application/json"},
        )
    return client.post("/api/predict", json=payload)


@pytest.mark.parametrize("label,_ignored", INVALID_CASES, ids=[c[0] for c in INVALID_CASES])
def test_invalid_requests_rejected_with_422(client, label, _ignored):
    response = _post(client, label)
    assert response.status_code == 422, f"{label}: expected 422, got {response.status_code}"
    body = response.json()
    assert "error" in body, f"{label}: missing error envelope"
    assert body["error"]["code"] == "validation_error"
    assert isinstance(body["error"]["message"], str) and body["error"]["message"]
    fields = body["error"].get("fields") or []
    assert isinstance(fields, list)


def test_empty_body_rejected(client):
    assert client.post("/api/predict", json={}).status_code == 422


def test_malformed_json_rejected(client):
    response = client.post(
        "/api/predict",
        content="{not-json",
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422


def test_invalid_requests_create_zero_prediction_records(client, settings):
    """docs/06 T06: no history entries for ANY invalid request."""
    for label, _ in INVALID_CASES:
        _post(client, label)
    client.post("/api/predict", json={})
    with connection(settings.db_path) as conn:
        assert count_predictions(conn) == 0


def test_validation_error_does_not_leak_stack_traces(client):
    response = client.post("/api/predict", json=_base(torque="not-a-number"))
    text = response.text
    assert "Traceback" not in text
    assert ".py" not in text  # no source file paths in the error body
