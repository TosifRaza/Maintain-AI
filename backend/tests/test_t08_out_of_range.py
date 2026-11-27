"""T08 - Out-of-training-range inputs: explicit warnings, no false certainty.

docs/06 T08: "outside training range - warning, no guarantee of reliability."
The API never clips or modifies out-of-range measurements; it returns the
prediction with explicit reliability warnings. Valid domain values (per the
approved contract) outside the TRAINING ranges are NOT errors - they are
distinguished from invalid physical values (which T06 rejects with 422).
"""

from __future__ import annotations

import pytest

from backend.tests.conftest import (
    BOUNDARY_RECORD,
    IN_RANGE_RECORD,
    OUT_OF_RANGE_RECORD,
)

WARNING_MARKER = "outside the training range"


def test_in_range_record_has_no_warnings(client):
    response = client.post("/api/predict", json=IN_RANGE_RECORD)
    assert response.status_code == 201
    assert response.json()["warnings"] == []


def test_out_of_range_torque_is_accepted_with_warning(client):
    """Torque 95.0 > training max 76.6: valid domain value, warning required."""
    response = client.post("/api/predict", json=OUT_OF_RANGE_RECORD)
    assert response.status_code == 201, "valid out-of-range inputs must not be rejected"
    body = response.json()
    assert len(body["warnings"]) >= 1
    assert any(WARNING_MARKER in w for w in body["warnings"])
    assert any("torque" in w for w in body["warnings"])
    assert any("reliability" in w.lower() or "not guaranteed" in w.lower()
               for w in body["warnings"])


def test_out_of_range_input_is_not_clipped_or_modified(client, settings):
    """The stored measurement equals the submitted one (no silent correction)."""
    from backend.app.db.connection import connection
    from backend.app.db.repositories.predictions import get_prediction

    body = client.post("/api/predict", json=OUT_OF_RANGE_RECORD).json()
    with connection(settings.db_path) as conn:
        stored = get_prediction(conn, body["prediction_id"])
    assert stored["torque"] == pytest.approx(OUT_OF_RANGE_RECORD["torque"])
    # And the warnings travel with the stored record.
    assert any(WARNING_MARKER in w for w in stored["warnings"])


def test_below_range_rotational_speed_warns(client):
    record = dict(IN_RANGE_RECORD)
    record["rotational_speed"] = 500  # training range [1168, 2886]
    response = client.post("/api/predict", json=record)
    assert response.status_code == 201
    warnings = response.json()["warnings"]
    assert any("rotational_speed" in w and WARNING_MARKER in w for w in warnings)


def test_above_range_tool_wear_warns(client):
    record = dict(IN_RANGE_RECORD)
    record["tool_wear"] = 400  # training range [0, 253]
    response = client.post("/api/predict", json=record)
    assert response.status_code == 201
    warnings = response.json()["warnings"]
    assert any("tool_wear" in w and WARNING_MARKER in w for w in warnings)


def test_boundary_values_exactly_at_training_limits_do_not_warn(client):
    """Values exactly at the recorded min/max are IN range (no warning)."""
    response = client.post("/api/predict", json=BOUNDARY_RECORD)
    assert response.status_code == 201
    assert response.json()["warnings"] == []


def test_multiple_out_of_range_fields_all_reported(client):
    record = dict(IN_RANGE_RECORD)
    record["torque"] = 95.0      # > 76.6
    record["tool_wear"] = 400.0  # > 253
    response = client.post("/api/predict", json=record)
    assert response.status_code == 201
    warnings = response.json()["warnings"]
    assert any("torque" in w for w in warnings)
    assert any("tool_wear" in w for w in warnings)
    assert len(warnings) == 2


def test_warning_language_makes_no_reliability_claim(client):
    response = client.post("/api/predict", json=OUT_OF_RANGE_RECORD)
    joined = " ".join(response.json()["warnings"]).lower()
    assert "reliability is not guaranteed" in joined
