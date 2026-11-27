"""Batch prediction service (Stage 5 approved feature 1).

Parsing and validation rules (Stage 5 authorization section 6):

- The upload is UTF-8 text (with or without BOM). Invalid encodings are
  rejected with a clear error, never guessed around.
- NUL bytes / binary payloads are rejected as malformed CSV.
- The header row must be EXACTLY the six documented API-compatible names
  (order-free); missing, unexpected and duplicate headers are rejected
  before any row is read.
- At most 1000 data rows; more -> whole request rejected (row_limit_exceeded)
  so the limit cannot be skirted by truncation.
- Every data row must have exactly six cells matching the header columns.
- Numeric cells are parsed with float() after whitespace stripping; NaN and
  Infinity literals are rejected (parity with the strict JSON contract);
  domain rules match the JSON contract exactly (temperatures and rpm > 0,
  torque and tool wear >= 0, machine_type exactly one of L/M/H).
- Valid rows run through the SAME ``ml.predict.predict_record`` pipeline as
  POST /api/predict (no separate prediction algorithm), so a batch row and
  a single-prediction call for identical values produce identical results.
- Nothing is persisted: no database writes anywhere in this module.

Honest terminology and recommendations reuse the single-prediction wording;
the failure score remains an uncalibrated model-estimated probability on
the synthetic AI4I 2020 benchmark.
"""

from __future__ import annotations

import csv
import io
import math
from typing import Any

from ml.predict import PredictionError, predict_record
from ml.features import API_FEATURE_NAMES

from backend.app.errors import AppError
from backend.app.services.prediction_service import (
    RECOMMENDATION_FAILURE,
    RECOMMENDATION_NO_FAILURE,
    SCORE_TERMINOLOGY,
)
from backend.app.services.model_lifecycle import ModelRegistry

# Documented limits (docs/04; Stage 5 authorization section 6).
MAX_FILE_BYTES = 1024 * 1024          # 1 MiB CSV file size limit
MAX_DATA_ROWS = 1000                  # 1,000 data rows limit

BATCH_SCOPE_NOTE = (
    "Batch assessments are computed row-by-row by the same trained pipeline "
    "as single predictions and are NOT persisted: nothing from this upload "
    "is written to the prediction history. Predicted classes come from "
    "predict(); scores are uncalibrated model-estimated probabilities on the "
    "synthetic AI4I 2020 benchmark and risk bands are heuristic display "
    "buckets - never guarantees about real machinery."
)

# Exact documented CSV headers (API-compatible names, order-free).
EXPECTED_HEADERS = tuple(API_FEATURE_NAMES)  # ("machine_type", ..., "tool_wear")


class BatchStructuralError(AppError):
    """Structural batch rejection (headers/rows/encoding/size) -> 422 or 413."""

    def __init__(self, code: str, message: str, status_code: int = 422):
        super().__init__(message, code=code, status_code=status_code)


# ---------------------------------------------------------------------------
# CSV decoding and structural validation
# ---------------------------------------------------------------------------

def decode_csv_bytes(raw: bytes) -> str:
    """Decode the upload to text with explicit, honest failure modes."""
    if len(raw) == 0:
        raise BatchStructuralError(
            "empty_file", "The uploaded CSV file is empty. Expected the six-column header row "
            "plus at least one data row."
        )
    if b"\x00" in raw:
        raise BatchStructuralError(
            "malformed_csv",
            "The uploaded file contains binary (NUL) content and cannot be parsed as CSV text.",
        )
    try:
        # utf-8-sig transparently strips a leading UTF-8 BOM if present.
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise BatchStructuralError(
            "invalid_encoding",
            "The uploaded file is not valid UTF-8 text. Re-export the CSV with "
            "UTF-8 encoding and retry.",
        ) from exc


def parse_header_row(reader: csv.reader) -> list[str]:
    """Return the normalized header row; reject missing/unexpected/duplicates."""
    try:
        header = next(reader)
    except StopIteration as exc:
        raise BatchStructuralError(
            "empty_file",
            "The uploaded CSV file is empty. Expected the six-column header row "
            "plus at least one data row.",
        ) from exc

    stripped = [cell.strip() for cell in header]
    if any(cell == "" for cell in stripped):
        raise BatchStructuralError(
            "invalid_headers",
            "The CSV header contains an empty column name. Expected exactly the "
            "six documented headers: " + ", ".join(EXPECTED_HEADERS) + ".",
        )

    duplicates = sorted({name for name in stripped if stripped.count(name) > 1})
    if duplicates:
        raise BatchStructuralError(
            "invalid_headers",
            "The CSV header contains duplicate column(s): " + ", ".join(duplicates) + ". "
            "Each of the six documented headers must appear exactly once.",
        )

    missing = [name for name in EXPECTED_HEADERS if name not in stripped]
    unexpected = [name for name in stripped if name not in EXPECTED_HEADERS]
    problems: list[str] = []
    if missing:
        problems.append("missing header(s): " + ", ".join(missing))
    if unexpected:
        problems.append("unexpected header(s): " + ", ".join(unexpected))
    if problems:
        raise BatchStructuralError(
            "invalid_headers",
            "The CSV header must be exactly the six documented API-compatible "
            "headers (any order): " + "; ".join(problems) + ". Documented headers: "
            + ", ".join(EXPECTED_HEADERS) + ".",
        )
    return stripped


def read_rows(reader: csv.reader) -> list[list[str]]:
    """Read data rows enforcing the 1000-row ceiling during reading."""
    rows: list[list[str]] = []
    for row in reader:
        rows.append(row)
        if len(rows) > MAX_DATA_ROWS:
            raise BatchStructuralError(
                "row_limit_exceeded",
                f"The CSV contains more than {MAX_DATA_ROWS} data rows. The "
                f"approved limit is {MAX_DATA_ROWS} rows per upload; split the "
                "file into smaller batches and retry.",
            )
    if not rows:
        raise BatchStructuralError(
            "empty_file",
            "The CSV contains a header row but no data rows. At least one "
            "data row is required.",
        )
    return rows


# ---------------------------------------------------------------------------
# Row-level validation
# ---------------------------------------------------------------------------

_DOMAIN_RULES = {
    # api_key: (allow_equal_zero, human unit phrase)
    "air_temperature": (False, "must be a finite number greater than 0 (kelvin)"),
    "process_temperature": (False, "must be a finite number greater than 0 (kelvin)"),
    "rotational_speed": (False, "must be a finite number greater than 0 (rpm)"),
    "torque": (True, "must be a finite number of 0 or more (Nm)"),
    "tool_wear": (True, "must be a finite number of 0 or more (minutes)"),
}


def _parse_number(field: str, cell: str) -> float:
    text = cell.strip()
    try:
        value = float(text)
    except ValueError as exc:
        raise _row_error(
            field,
            "invalid_number",
            f'"{cell}" is not a valid number for {field}.',
        ) from exc
    if math.isnan(value) or math.isinf(value):
        raise _row_error(
            field,
            "non_finite",
            f"{field} must be a finite number; got \"{cell}\".",
        )
    return value


def _row_error(field: str, code: str, message: str) -> PredictionError:
    error = PredictionError(code, message)
    error.field = field  # type: ignore[attr-defined]
    return error


def validate_row(cells: dict[str, str]) -> dict[str, Any]:
    """Validate one row against the same domain rules as the JSON contract.

    Returns a canonical six-key record identical to PredictionRequest output.
    Raises PredictionError (with .field set) on the first invalid cell.
    """
    mt = cells.get("machine_type", "")
    mt_value = mt.strip()
    if mt_value not in ("L", "M", "H"):
        raise _row_error(
            "machine_type",
            "invalid_category",
            f'machine_type must be one of L, M or H; got "{mt}".',
        )

    record: dict[str, Any] = {"machine_type": mt_value}
    for field, (allow_zero, phrase) in _DOMAIN_RULES.items():
        value = _parse_number(field, cells.get(field, ""))
        if value < 0 or (value == 0 and not allow_zero):
            raise _row_error(field, "out_of_domain", f"{field} {phrase}.")
        record[field] = value
    return record


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------

def predict_batch(
    registry: ModelRegistry,
    file_bytes: bytes,
) -> dict[str, Any]:
    """Parse the CSV, validate structurally, predict valid rows row-wise.

    Never touches the database: batch results are non-persisting by design.
    """
    text = decode_csv_bytes(file_bytes)
    reader = csv.reader(io.StringIO(text))
    header = parse_header_row(reader)
    rows = read_rows(reader)

    results: list[dict[str, Any]] = []
    row_errors: list[dict[str, Any]] = []

    for index, row in enumerate(rows, start=1):
        if len(row) != len(header):
            row_errors.append({
                "row_number": index,
                "errors": [{
                    "field": "row",
                    "code": "wrong_cell_count",
                    "message": (
                        f"Expected {len(header)} cells, found {len(row)}. Every "
                        "data row must have exactly the six documented columns."
                    ),
                }],
            })
            continue

        cells = dict(zip(header, row))
        try:
            record = validate_row(cells)
        except PredictionError as exc:
            field = getattr(exc, "field", "row")
            row_errors.append({
                "row_number": index,
                "errors": [{"field": field, "code": exc.code, "message": str(exc)}],
            })
            continue

        try:
            outcome = predict_record(registry.pipeline, registry.metadata, record)
        except PredictionError as exc:
            # Defensive: validate_row already enforces the domain contract.
            row_errors.append({
                "row_number": index,
                "errors": [{"field": "row", "code": exc.code, "message": str(exc)}],
            })
            continue

        machine_failure = int(outcome["predicted_class"])
        results.append({
            "row_number": index,
            "machine_type": str(record["machine_type"]),
            "air_temperature": record["air_temperature"],
            "process_temperature": record["process_temperature"],
            "rotational_speed": record["rotational_speed"],
            "torque": record["torque"],
            "tool_wear": record["tool_wear"],
            "machine_failure": machine_failure,
            "prediction_label": str(outcome["prediction"]),
            "failure_score": outcome.get("estimated_failure_score"),
            "risk_band": outcome.get("risk_band"),
            "model_version": registry.model_version,
            "warnings": list(outcome.get("input_warnings", [])),
            "recommendation": (
                RECOMMENDATION_FAILURE if machine_failure == 1 else RECOMMENDATION_NO_FAILURE
            ),
        })

    return {
        "model_version": registry.model_version,
        "total_data_rows": len(rows),
        "valid_rows": len(results),
        "invalid_rows": len(row_errors),
        "results": results,
        "errors": row_errors,
        "persisted": False,
        "scope_note": BATCH_SCOPE_NOTE,
        "score_terminology": SCORE_TERMINOLOGY,
    }


# ---------------------------------------------------------------------------
# Sample template (labelled illustrative inputs; directly uploadable)
# ---------------------------------------------------------------------------

TEMPLATE_FILENAME = "maintain_ai_batch_template_illustrative.csv"

# Labelled illustrative inputs (same convention as ml.predict.DEMO_RECORDS):
# synthetic examples, clearly documented as such - not real measurements
# and not expected outcomes. The header is exactly the six documented names,
# so the template is itself a valid upload.
TEMPLATE_ROWS: list[list[str]] = [
    list(EXPECTED_HEADERS),
    ["L", "298.1", "308.6", "1551", "42.8", "0"],      # Illustrative A - mid-range
    ["L", "299.4", "309.8", "1380", "62.5", "230"],    # Illustrative B - high wear + torque
    ["H", "296.5", "306.4", "1720", "33", "45"],       # Illustrative C - mild conditions
    ["M", "298", "308", "1500", "95", "80"],           # Illustrative D - torque outside training range
]


def build_template_csv() -> str:
    """RFC 4180 CSV text of the sample template (formula-injection safe)."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    for row in TEMPLATE_ROWS:
        writer.writerow([_sanitize_cell(cell) for cell in row])
    return buffer.getvalue()


def _sanitize_cell(cell: str) -> str:
    """Spreadsheet formula-injection guard for generated CSV text cells."""
    if cell.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + cell
    return cell
