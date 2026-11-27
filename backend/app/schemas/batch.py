"""Pydantic schemas for POST /api/predict/batch (Stage 5 approved feature).

Contract (docs/04 row-wise batch contract + Stage 5 authorization section 6):

- Request: multipart/form-data with exactly one file part named ``file``
  containing UTF-8 CSV text with the six documented API-compatible headers.
- Limits: CSV file <= 1 MiB, <= 1000 data rows, exact six headers
  (missing, unexpected and duplicate headers are rejected).
- Response: 200 with row-wise outcomes. Valid and invalid rows coexist in
  one response ("mixed valid and invalid rows"); structural failures use
  the approved error envelope (422 headers/rows/encoding, 413 oversized,
  503 model unavailable).
- Batch assessments are NON-PERSISTING by design: nothing is written to
  the prediction history and no batch call can silently populate it.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class BatchRowResult(BaseModel):
    """One successfully predicted CSV row."""

    row_number: int = Field(
        ge=1,
        description="1-based data row number (1 = first row after the header).",
    )
    machine_type: str = Field(description="Machine quality type used for the prediction (L, M or H).")
    air_temperature: float = Field(description="Air temperature in kelvin [K] as parsed from the CSV.")
    process_temperature: float = Field(description="Process temperature in kelvin [K] as parsed from the CSV.")
    rotational_speed: float = Field(description="Rotational speed in rpm as parsed from the CSV.")
    torque: float = Field(description="Torque in newton metres [Nm] as parsed from the CSV.")
    tool_wear: float = Field(description="Tool wear in minutes [min] as parsed from the CSV.")
    machine_failure: int = Field(
        ge=0, le=1,
        description="Predicted class from the trained pipeline's predict(): 1 = failure, 0 = no failure.",
    )
    prediction_label: str = Field(description='"Failure" or "No Failure" (same evidence as machine_failure).')
    failure_score: float = Field(
        ge=0, le=1,
        description="Estimated failure score (uncalibrated model-estimated probability on the synthetic benchmark).",
    )
    risk_band: str = Field(
        description="Heuristic display band: Low < 0.30, Moderate < 0.70, High >= 0.70.",
    )
    model_version: str = Field(description="Active model version string used for every row.")
    warnings: list[str] = Field(
        description="Out-of-training-range reliability warnings for this row (empty when in range).",
    )


class BatchRowErrorItem(BaseModel):
    """One field-level validation error inside a row."""

    field: str = Field(description='Offending field name, or "row" for row-level problems (e.g. wrong cell count).')
    code: str = Field(description="Machine-readable error code, e.g. invalid_number, invalid_category, out_of_domain.")
    message: str = Field(description="Actionable, human-readable explanation.")


class BatchRowError(BaseModel):
    """One rejected CSV row with actionable per-field errors."""

    row_number: int = Field(ge=1, description="1-based data row number that was rejected.")
    errors: list[BatchRowErrorItem] = Field(description="All validation problems found in this row.")


class BatchPredictionResponse(BaseModel):
    """200 response for POST /api/predict/batch (row-wise outcomes)."""

    model_version: str = Field(description="Active model version used for all successful rows.")
    total_data_rows: int = Field(ge=0, description="Number of CSV data rows received (header excluded).")
    valid_rows: int = Field(ge=0, description="Rows that were predicted successfully.")
    invalid_rows: int = Field(ge=0, description="Rows rejected with validation errors.")
    results: list[BatchRowResult] = Field(description="Row-wise successful predictions, ordered by row_number.")
    errors: list[BatchRowError] = Field(description="Row-wise validation failures, ordered by row_number.")
    persisted: bool = Field(
        description=(
            "Always false: batch assessments are non-persisting by design and "
            "never populate the prediction history."
        ),
    )
    scope_note: str = Field(description="Honest-labelling note describing the batch scope and non-persistence.")
    score_terminology: str = Field(description="Fixed honest-terminology note explaining what the score is and is not.")


class BatchTemplateMeta(BaseModel):
    """Metadata about the downloadable sample CSV template."""

    filename: str = Field(description="Attachment filename of the sample template.")
    headers: list[str] = Field(description="Exact CSV header row (the six documented API-compatible names).")
    illustrative_row_count: int = Field(description="Number of labelled illustrative example rows in the template.")
    max_file_bytes: int = Field(description="Maximum accepted CSV file size in bytes (1 MiB).")
    max_data_rows: int = Field(description="Maximum accepted number of data rows (1000).")
    note: str = Field(description="Usage note; the example rows are illustrative inputs, not real measurements.")
