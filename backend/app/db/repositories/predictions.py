"""Repository for the ``predictions`` table (approved schema contract).

All statements are parameterized. The ``warnings`` list is stored as a JSON
array string (``warnings_json`` column) and parsed back on read; storage
format is the single source of truth for both API and CSV export.

Ordering: newest first with a deterministic tie-breaker
``ORDER BY created_at DESC, id DESC`` (matches ``idx_predictions_time``).
``created_at`` is always written in a fixed-length ISO 8601 UTC format
(microsecond precision, explicit +00:00 offset), so lexicographic string
ordering equals chronological ordering.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from typing import Any

# Column list shared by list/export queries (single plain string that is
# interpolated verbatim into SELECT statements; warnings_json is mapped to
# the API name "warnings" by the CSV layer and _row_to_dict).
EXPORT_COLUMNS = (
    "id, created_at, machine_type, air_temperature, process_temperature, "
    "rotational_speed, torque, tool_wear, machine_failure, failure_score, "
    "risk_band, model_version, recommendation, warnings_json"
)

# Fully precomputed statement constants (composed at import time from the
# column constant only). Runtime query calls never interpolate request data:
# every user-controlled value flows through ? placeholders below.
_ORDER = "ORDER BY created_at DESC, id DESC"
_BASE_SELECT = f"SELECT {EXPORT_COLUMNS} FROM predictions"
_SELECT_PAGE_ALL = f"{_BASE_SELECT} {_ORDER} LIMIT ? OFFSET ?"
_SELECT_PAGE_FAILURE = f"{_BASE_SELECT} WHERE machine_failure = ? {_ORDER} LIMIT ? OFFSET ?"
_SELECT_EXPORT_ALL = f"{_BASE_SELECT} {_ORDER}"
_SELECT_EXPORT_FAILURE = f"{_BASE_SELECT} WHERE machine_failure = ? {_ORDER}"
_SELECT_BY_ID = f"{_BASE_SELECT} WHERE id = ?"


def insert_prediction(
    conn: sqlite3.Connection,
    *,
    created_at: str,
    machine_type: str,
    air_temperature: float,
    process_temperature: float,
    rotational_speed: float,
    torque: float,
    tool_wear: float,
    machine_failure: int,
    failure_score: float | None,
    risk_band: str | None,
    model_version: str,
    recommendation: str,
    warnings: list[str],
) -> int:
    """Insert one prediction row inside the caller's transaction; returns its id."""
    cur = conn.execute(
        "INSERT INTO predictions ("
        "created_at, machine_type, air_temperature, process_temperature, "
        "rotational_speed, torque, tool_wear, machine_failure, failure_score, "
        "risk_band, model_version, recommendation, warnings_json) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            created_at,
            machine_type,
            float(air_temperature),
            float(process_temperature),
            float(rotational_speed),
            float(torque),
            float(tool_wear),
            int(machine_failure),
            None if failure_score is None else float(failure_score),
            risk_band,
            model_version,
            recommendation,
            json.dumps(warnings, ensure_ascii=False),
        ),
    )
    return int(cur.lastrowid)


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    record = dict(row)
    try:
        record["warnings"] = json.loads(record.pop("warnings_json"))
    except (TypeError, ValueError):
        record["warnings"] = []
    return record


def list_predictions(
    conn: sqlite3.Connection,
    *,
    limit: int,
    offset: int,
    machine_failure: int | None = None,
) -> tuple[list[dict[str, Any]], int]:
    """One paginated page plus the total count for the same filter."""
    if machine_failure is None:
        statement, params = _SELECT_PAGE_ALL, (limit, offset)
        count_statement, count_params = "SELECT COUNT(*) FROM predictions", ()
    else:
        statement, params = _SELECT_PAGE_FAILURE, (machine_failure, limit, offset)
        count_statement, count_params = (
            "SELECT COUNT(*) FROM predictions WHERE machine_failure = ?",
            (machine_failure,),
        )
    total = int(conn.execute(count_statement, count_params).fetchone()[0])
    rows = conn.execute(statement, params).fetchall()
    return [_row_to_dict(r) for r in rows], total


def iter_predictions(
    conn: sqlite3.Connection,
    *,
    machine_failure: int | None = None,
) -> Iterator[dict[str, Any]]:
    """Full ordered scan for CSV export (same filter and order as listing)."""
    if machine_failure is None:
        statement, params = _SELECT_EXPORT_ALL, ()
    else:
        statement, params = _SELECT_EXPORT_FAILURE, (machine_failure,)
    for row in conn.execute(statement, params):
        yield _row_to_dict(row)


def get_prediction(conn: sqlite3.Connection, prediction_id: int) -> dict[str, Any] | None:
    row = conn.execute(_SELECT_BY_ID, (prediction_id,)).fetchone()
    return _row_to_dict(row) if row is not None else None


def count_predictions(conn: sqlite3.Connection) -> int:
    return int(conn.execute("SELECT COUNT(*) FROM predictions").fetchone()[0])
