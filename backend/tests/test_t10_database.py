"""T10 - Database persistence, restart survival, filtering and CSV export.

docs/06 T10: "DB restart, filtering and export - persist success, CSV/filter
matches records." Authorization section 13 adds: foreign-key enforcement on
every connection, transaction rollback, model-version registration,
pagination, empty state, deterministic ordering and formula-injection
protection in the export.
"""

from __future__ import annotations

import csv
import io
import json
import re
import sqlite3

import pytest
from fastapi.testclient import TestClient

from backend.app.db.connection import connect, transaction
from backend.app.db.init_db import init_db
from backend.app.main import create_app

from backend.tests.conftest import (
    APPROVED_MODEL_VERSION,
    IN_RANGE_RECORD,
    RISKY_IN_RANGE_RECORD,
    make_settings,
)

UTC_ISO_RE = r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}\+00:00$"

EXPECTED_CSV_HEADER = [
    "id", "created_at", "machine_type", "air_temperature", "process_temperature",
    "rotational_speed", "torque", "tool_wear", "machine_failure", "failure_score",
    "risk_band", "model_version", "recommendation", "warnings",
]


# ---------------------------------------------------------------------------
# Persistence success and schema discipline
# ---------------------------------------------------------------------------
def test_prediction_persisted_and_queryable(client, settings):
    body = client.post("/api/predict", json=IN_RANGE_RECORD).json()
    conn = connect(settings.db_path)
    try:
        row = conn.execute(
            "SELECT * FROM predictions WHERE id = ?", (body["prediction_id"],)
        ).fetchone()
    finally:
        conn.close()
    assert row is not None
    assert row["model_version"] == APPROVED_MODEL_VERSION
    assert row["created_at"] == body["created_at"]


def test_timestamps_use_documented_utc_format(client):
    body = client.post("/api/predict", json=IN_RANGE_RECORD).json()
    assert re.match(UTC_ISO_RE, body["created_at"]), body["created_at"]
    conn = connect(client.app.state.settings.db_path)
    try:
        row = conn.execute(
            "SELECT created_at FROM predictions WHERE id = ?", (body["prediction_id"],)
        ).fetchone()
    finally:
        conn.close()
    assert re.match(UTC_ISO_RE, row["created_at"])


def test_warnings_stored_as_json_array(client, settings):
    body = client.post("/api/predict", json=OUT_OF_RANGE_PAYLOAD()).json()
    conn = connect(settings.db_path)
    try:
        row = conn.execute(
            "SELECT warnings_json FROM predictions WHERE id = ?", (body["prediction_id"],)
        ).fetchone()
    finally:
        conn.close()
    assert isinstance(json.loads(row["warnings_json"]), list)


def OUT_OF_RANGE_PAYLOAD():
    record = dict(IN_RANGE_RECORD)
    record["torque"] = 95.0
    return record


# ---------------------------------------------------------------------------
# Foreign keys enforced on EVERY connection
# ---------------------------------------------------------------------------
def test_foreign_key_enforced_on_every_connection(settings):
    init_db(settings.db_path)
    conn = connect(settings.db_path)  # plain repository-level connection
    try:
        fk_on = conn.execute("PRAGMA foreign_keys").fetchone()[0]
        assert fk_on == 1
        with pytest.raises(sqlite3.IntegrityError):
            conn.execute(
                "INSERT INTO predictions (created_at, machine_type, air_temperature, "
                "process_temperature, rotational_speed, torque, tool_wear, "
                "machine_failure, failure_score, risk_band, model_version, "
                "recommendation, warnings_json) "
                "VALUES (?, 'L', 298.1, 308.6, 1551, 42.8, 0, 0, 0.0, 'Low', "
                "'unregistered-version', 'rec', '[]')",
                ("2026-01-01T00:00:00.000000+00:00",),
            )
    finally:
        conn.close()


def test_foreign_key_also_enforced_inside_transaction_context(settings):
    init_db(settings.db_path)
    with pytest.raises(sqlite3.IntegrityError):
        with transaction(settings.db_path) as conn:
            conn.execute(
                "INSERT INTO predictions (created_at, machine_type, air_temperature, "
                "process_temperature, rotational_speed, torque, tool_wear, "
                "machine_failure, failure_score, risk_band, model_version, "
                "recommendation, warnings_json) "
                "VALUES (?, 'M', 298, 308, 1500, 40, 10, 0, 0.1, 'Low', "
                "'no-such-version', 'rec', '[]')",
                ("2026-01-01T00:00:00.000000+00:00",),
            )


def test_invalid_requests_create_zero_records_db_level(client, settings):
    for bad in (
        {"machine_type": "X"},
        {"torque": -1},
        {"tool_wear": None},
    ):
        record = dict(IN_RANGE_RECORD)
        record.update(bad)
        client.post("/api/predict", json=record)
    conn = connect(settings.db_path)
    try:
        total = conn.execute("SELECT COUNT(*) FROM predictions").fetchone()[0]
    finally:
        conn.close()
    assert total == 0


# ---------------------------------------------------------------------------
# Transaction rollback
# ---------------------------------------------------------------------------
def test_transaction_rollback_on_failure(settings):
    init_db(settings.db_path)
    # Register the model version so the FK does not trigger before Boom.
    from backend.app.db.repositories.model_versions import register_model_version

    with transaction(settings.db_path) as conn:
        register_model_version(
            conn,
            version=APPROVED_MODEL_VERSION,
            algorithm="decision_tree",
            dataset_sha256="dc6630cd9b1f0f853922fad78a1b6436570d3f1ec863f1dd5c4340ac56bc8a8e",
            trained_at="2026-11-27T08:46:02+00:00",
            metadata_path="models/v1.0.0-20261127-decision_tree-2adf8c63/metadata.json",
        )
    conn = connect(settings.db_path)
    try:
        before = conn.execute("SELECT COUNT(*) FROM predictions").fetchone()[0]
    finally:
        conn.close()

    class Boom(RuntimeError):
        pass

    def failing_write():
        with transaction(settings.db_path) as conn:
            conn.execute(
                "INSERT INTO predictions (created_at, machine_type, air_temperature, "
                "process_temperature, rotational_speed, torque, tool_wear, "
                "machine_failure, failure_score, risk_band, model_version, "
                "recommendation, warnings_json) "
                "VALUES (?, 'L', 298.1, 308.6, 1551, 42.8, 0, 0, 0.0004, 'Low', "
                "?, 'rec', '[]')",
                ("2026-01-01T00:00:00.000000+00:00", APPROVED_MODEL_VERSION),
            )
            raise Boom("simulate crash after write")

    with pytest.raises(Boom):
        failing_write()

    conn = connect(settings.db_path)
    try:
        after = conn.execute("SELECT COUNT(*) FROM predictions").fetchone()[0]
    finally:
        conn.close()
    assert before == after == 0


# ---------------------------------------------------------------------------
# Model version registration: immutable, idempotent across restarts
# ---------------------------------------------------------------------------
def test_model_version_registered_once_and_immutable(tmp_path):
    settings = make_settings(tmp_path)
    app1 = create_app(settings)
    with TestClient(app1):
        pass  # startup registers the version
    app2 = create_app(settings)
    with TestClient(app2):
        pass  # second startup: insert-only, no duplicate

    conn = connect(settings.db_path)
    try:
        rows = conn.execute(
            "SELECT version, algorithm, dataset_sha256, trained_at, metadata_path "
            "FROM model_versions"
        ).fetchall()
    finally:
        conn.close()
    assert len(rows) == 1
    row = rows[0]
    assert row["version"] == APPROVED_MODEL_VERSION
    assert row["algorithm"] == "decision_tree"
    assert row["dataset_sha256"] == (
        "dc6630cd9b1f0f853922fad78a1b6436570d3f1ec863f1dd5c4340ac56bc8a8e"
    )
    assert row["trained_at"] == "2026-11-27T08:46:02+00:00"


def test_model_versions_never_updated_in_place(tmp_path):
    """Simulate a second model version: historical rows must stay untouched."""
    settings = make_settings(tmp_path)
    app = create_app(settings)
    with TestClient(app):
        pass
    conn = connect(settings.db_path)
    try:
        original = dict(conn.execute(
            "SELECT * FROM model_versions WHERE version = ?", (APPROVED_MODEL_VERSION,)
        ).fetchone())
        # A NEW version inserts alongside the old one (insert-only contract).
        with transaction(settings.db_path) as tx:
            tx.execute(
                "INSERT OR IGNORE INTO model_versions "
                "(version, algorithm, dataset_sha256, trained_at, metadata_path) "
                "VALUES ('v1.1.0-future-model', 'decision_tree', ?, "
                "'2027-01-01T00:00:00+00:00', 'models/future/metadata.json')",
                (original["dataset_sha256"],),
            )
        still_there = conn.execute(
            "SELECT * FROM model_versions WHERE version = ?", (APPROVED_MODEL_VERSION,)
        ).fetchone()
        assert dict(still_there) == original
        assert conn.execute("SELECT COUNT(*) FROM model_versions").fetchone()[0] == 2
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Persistence after backend restart
# ---------------------------------------------------------------------------
def test_predictions_survive_backend_restart(tmp_path):
    settings = make_settings(tmp_path)
    app1 = create_app(settings)
    with TestClient(app1) as client:
        created = client.post("/api/predict", json=IN_RANGE_RECORD).json()
        client.post("/api/predict", json=RISKY_IN_RANGE_RECORD)

    # "Restart": a fresh application instance over the SAME database file.
    app2 = create_app(settings)
    with TestClient(app2) as client:
        history = client.get("/api/predictions?limit=10").json()
        assert history["total"] == 2
        ids = [item["id"] for item in history["items"]]
        assert created["prediction_id"] in ids
        # The active model version is still registered (idempotently).
        health = client.get("/api/health").json()
        assert health["status"] == "ok"
        assert health["model_version"] == APPROVED_MODEL_VERSION


# ---------------------------------------------------------------------------
# Pagination, ordering, filtering, empty state
# ---------------------------------------------------------------------------
def _seed_predictions(client, count: int) -> list[int]:
    ids = []
    for i in range(count):
        record = dict(IN_RANGE_RECORD)
        record["tool_wear"] = (i * 37) % 254  # deterministic variety
        body = client.post("/api/predict", json=record).json()
        ids.append(body["prediction_id"])
    return ids


def test_pagination_limit_offset_and_total(client):
    ids = _seed_predictions(client, 25)
    page1 = client.get("/api/predictions?limit=10&offset=0").json()
    assert page1["total"] == 25
    assert page1["limit"] == 10
    assert page1["offset"] == 0
    assert len(page1["items"]) == 10

    page3 = client.get("/api/predictions?limit=10&offset=20").json()
    assert len(page3["items"]) == 5
    assert page3["total"] == 25

    # The three pages cover every record exactly once (no dupes, none lost).
    page2 = client.get("/api/predictions?limit=10&offset=10").json()
    seen = ([item["id"] for item in page1["items"]]
            + [item["id"] for item in page2["items"]]
            + [item["id"] for item in page3["items"]])
    assert len(seen) == len(set(seen)) == 25
    assert set(seen) == set(ids)


def test_deterministic_newest_first_ordering_with_tiebreaker(client):
    ids = _seed_predictions(client, 6)
    history = client.get("/api/predictions?limit=100").json()
    returned_ids = [item["id"] for item in history["items"]]
    # Same timestamps can collide within a microsecond; the id DESC
    # tie-breaker keeps ordering deterministic and newest-inserted first.
    pairs = [
        (item["created_at"], item["id"]) for item in history["items"]
    ]
    assert pairs == sorted(pairs, key=lambda p: (p[0], p[1]), reverse=True)
    assert set(returned_ids) == set(ids)


def test_filtering_by_machine_failure(client):
    # One record expected to follow the risky pattern, one mid-range.
    client.post("/api/predict", json=IN_RANGE_RECORD)
    client.post("/api/predict", json=RISKY_IN_RANGE_RECORD)
    all_items = client.get("/api/predictions?limit=100").json()["items"]
    classes = {item["machine_failure"] for item in all_items}
    assert classes <= {0, 1}
    for wanted in (0, 1):
        if wanted not in classes:
            continue
        page = client.get(f"/api/predictions?machine_failure={wanted}&limit=100").json()
        assert page["items"], f"filter machine_failure={wanted} returned nothing"
        assert all(item["machine_failure"] == wanted for item in page["items"])
        assert page["total"] == sum(
            1 for item in all_items if item["machine_failure"] == wanted
        )


def test_pagination_and_filter_parameter_validation(client):
    for query, status in (
        ("limit=0", 422),
        ("limit=101", 422),
        ("limit=-1", 422),
        ("offset=-1", 422),
        ("machine_failure=2", 422),
        ("machine_failure=-1", 422),
        ("machine_failure=abc", 422),
        ("limit=abc", 422),
    ):
        response = client.get(f"/api/predictions?{query}")
        assert response.status_code == status, query


def test_empty_state_is_consistent(client):
    response = client.get("/api/predictions")
    assert response.status_code == 200
    body = response.json()
    assert body == {
        "items": [],
        "total": 0,
        "limit": 20,
        "offset": 0,
        "ordering": "created_at DESC, id DESC (newest first, id tie-breaker)",
    }
    # Empty filtered state behaves the same.
    assert client.get("/api/predictions?machine_failure=1").json()["items"] == []


def test_default_limit_is_20_and_cap_is_100(client):
    _seed_predictions(client, 25)
    default = client.get("/api/predictions").json()
    assert default["limit"] == 20 and len(default["items"]) == 20
    maxed = client.get("/api/predictions?limit=100").json()
    assert maxed["limit"] == 100 and len(maxed["items"]) == 25


# ---------------------------------------------------------------------------
# CSV export
# ---------------------------------------------------------------------------
def _parse_csv(text: str) -> tuple[list[str], list[dict[str, str]]]:
    reader = csv.DictReader(io.StringIO(text))
    return reader.fieldnames, list(reader)


def test_csv_export_matches_stored_records(client):
    payload1 = dict(IN_RANGE_RECORD)
    payload2 = OUT_OF_RANGE_PAYLOAD()
    body1 = client.post("/api/predict", json=payload1).json()
    body2 = client.post("/api/predict", json=payload2).json()
    response = client.get("/api/predictions/export")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    disposition = response.headers["content-disposition"]
    assert disposition.startswith("attachment; filename=\"predictions_export_")
    assert disposition.endswith(".csv\"")

    header, rows = _parse_csv(response.content.decode("utf-8"))
    assert header == EXPECTED_CSV_HEADER
    assert len(rows) == 2
    by_id = {int(row["id"]): row for row in rows}
    for body, payload in ((body1, payload1), (body2, payload2)):
        row = by_id[body["prediction_id"]]
        assert row["machine_type"] == payload["machine_type"]
        assert float(row["torque"]) == pytest.approx(payload["torque"])
        assert float(row["air_temperature"]) == pytest.approx(payload["air_temperature"])
        assert row["machine_failure"] == str(body["machine_failure"])
        assert row["risk_band"] == body["risk_band"]
        assert row["model_version"] == body["model_version"]
        assert row["created_at"] == body["created_at"]
        assert json.loads(row["warnings"]) == body["warnings"]


def test_csv_export_respects_filter(client):
    client.post("/api/predict", json=IN_RANGE_RECORD)
    client.post("/api/predict", json=RISKY_IN_RANGE_RECORD)
    all_items = client.get("/api/predictions?limit=100").json()["items"]
    for wanted in {item["machine_failure"] for item in all_items}:
        response = client.get(f"/api/predictions/export?machine_failure={wanted}")
        _, rows = _parse_csv(response.content.decode("utf-8"))
        assert all(int(row["machine_failure"]) == wanted for row in rows)
        assert len(rows) == sum(
            1 for item in all_items if item["machine_failure"] == wanted
        )


def test_csv_export_empty_history(client):
    response = client.get("/api/predictions/export")
    assert response.status_code == 200
    header, rows = _parse_csv(response.content.decode("utf-8"))
    assert header == EXPECTED_CSV_HEADER
    assert rows == []


def test_csv_export_sanitizes_formula_injection(settings):
    """Defense in depth: text cells with formula-leading chars are prefixed."""
    init_db(settings.db_path)
    # Register the model version, then insert a crafted row directly (the
    # server-generated recommendation can never contain these characters
    # today; the sanitizer guards the day user-influenced text appears).
    from backend.app.db.repositories.model_versions import register_model_version

    with transaction(settings.db_path) as conn:
        register_model_version(
            conn,
            version=APPROVED_MODEL_VERSION,
            algorithm="decision_tree",
            dataset_sha256="dc6630cd9b1f0f853922fad78a1b6436570d3f1ec863f1dd5c4340ac56bc8a8e",
            trained_at="2026-11-27T08:46:02+00:00",
            metadata_path="models/v1.0.0-20261127-decision_tree-2adf8c63/metadata.json",
        )
        conn.execute(
            "INSERT INTO predictions (created_at, machine_type, air_temperature, "
            "process_temperature, rotational_speed, torque, tool_wear, "
            "machine_failure, failure_score, risk_band, model_version, "
            "recommendation, warnings_json) VALUES (?, 'L', 298.1, 308.6, 1551, "
            "42.8, 0, 0, 0.0004, 'Low', ?, ?, ?)",
            (
                "2026-11-27T10:00:00.000000+00:00",
                APPROVED_MODEL_VERSION,
                "=HYPERLINK(\"http://evil.example\",\"click\")",
                json.dumps(["+cmd|'/c calc'!A0"]),
            ),
        )

    app = create_app(settings)
    with TestClient(app) as client:
        response = client.get("/api/predictions/export")
    _, rows = _parse_csv(response.content.decode("utf-8"))
    assert len(rows) == 1
    assert rows[0]["recommendation"].startswith("'=")
    assert "HYPERLINK" in rows[0]["recommendation"]  # content preserved, neutralized
    # The warnings cell is the faithful stored JSON text; a JSON array always
    # starts with '[' (not a formula trigger), and its content is preserved.
    assert rows[0]["warnings"] == json.dumps(["+cmd|'/c calc'!A0"])


def test_csv_formula_sanitizer_unit_cases():
    from backend.app.services.history_service import sanitize_csv_cell

    for dangerous in ("=cmd()", "+1", "-1", "@x", "\tTAB", "\rCR"):
        assert sanitize_csv_cell(dangerous).startswith("'" + dangerous[0])
    assert sanitize_csv_cell("plain text") == "plain text"
    assert sanitize_csv_cell("") == ""
    assert sanitize_csv_cell(None) == ""
    assert sanitize_csv_cell(42.8) == "42.8"
