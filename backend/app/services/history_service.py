"""Prediction history and CSV export (Stage 3 authorization section 9).

- Pagination contract: ``limit`` 1-100 (default 20), ``offset >= 0``,
  optional ``machine_failure`` 0/1 filter, newest first with deterministic
  tie-breaker ``created_at DESC, id DESC``. Empty state is a consistent
  200 response with ``items: []`` and ``total: 0``.
- CSV export: same filter and ordering, RFC 4180 output via the csv module,
  correct ``Content-Type``/``Content-Disposition`` (timestamped UTC file
  name), and spreadsheet formula-injection protection.

Formula-injection protection: any exported TEXT cell whose first character
is one of ``= + - @`` or TAB/CR (OWASP CSV injection guidance) is prefixed
with a single apostrophe so spreadsheet applications treat it as text.
Numeric columns are written verbatim (they carry no user-controlled text);
the text columns that could ever carry user-influenced content are
sanitized anyway as defense in depth.
"""

from __future__ import annotations

import csv
import io
import json
from collections.abc import Iterable
from datetime import datetime, timezone
from typing import Any

from backend.app.db.repositories.predictions import EXPORT_COLUMNS

RISKY_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

# Column order for the CSV export; the stored warnings_json column is
# exposed under its API name "warnings".
CSV_COLUMNS: list[str] = [
    c if c != "warnings_json" else "warnings"
    for c in (name.strip() for name in EXPORT_COLUMNS.split(","))
]

TEXT_COLUMNS = {"machine_type", "risk_band", "model_version", "recommendation", "warnings"}


def sanitize_csv_cell(value: Any) -> str:
    """Return the cell as text, neutralizing spreadsheet formula prefixes."""
    text = "" if value is None else str(value)
    if text.startswith(RISKY_PREFIXES):
        return "'" + text
    return text


def history_item(record: dict[str, Any]) -> dict[str, Any]:
    """Stored row -> API history item (warnings parsed by the repository)."""
    return {
        "id": int(record["id"]),
        "created_at": str(record["created_at"]),
        "machine_type": str(record["machine_type"]),
        "air_temperature": float(record["air_temperature"]),
        "process_temperature": float(record["process_temperature"]),
        "rotational_speed": float(record["rotational_speed"]),
        "torque": float(record["torque"]),
        "tool_wear": float(record["tool_wear"]),
        "machine_failure": int(record["machine_failure"]),
        "failure_score": (
            None if record["failure_score"] is None else float(record["failure_score"])
        ),
        "risk_band": record["risk_band"],
        "model_version": str(record["model_version"]),
        "recommendation": str(record["recommendation"]),
        "warnings": list(record["warnings"]),
    }


def export_csv(records: Iterable[dict[str, Any]]) -> str:
    """Render stored records as RFC 4180 CSV with sanitized text fields."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, quoting=csv.QUOTE_MINIMAL)  # RFC 4180 CRLF rows
    writer.writerow(CSV_COLUMNS)
    for record in records:
        row: list[str] = []
        for column in CSV_COLUMNS:
            value = record.get(column)
            if column == "warnings" and isinstance(value, list):
                # Faithful rendering of the stored JSON array text (no loss).
                value = json.dumps(value, ensure_ascii=False)
            if column in TEXT_COLUMNS:
                row.append(sanitize_csv_cell(value))
            else:
                row.append("" if value is None else str(value))
        writer.writerow(row)
    return buffer.getvalue()


def export_filename(now: datetime | None = None) -> str:
    """Timestamped download file name (UTC)."""
    stamp = (now or datetime.now(timezone.utc)).strftime("%Y%m%d_%H%M%SZ")
    return f"predictions_export_{stamp}.csv"
