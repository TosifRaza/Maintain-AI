"""Schemas for prediction history and error responses."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class PredictionHistoryItem(BaseModel):
    """One stored prediction record (GET /api/predictions item)."""

    id: int = Field(description="Prediction record id (primary key).")
    created_at: str = Field(description="UTC timestamp, ISO 8601 with +00:00 offset.")
    machine_type: Literal["L", "M", "H"]
    air_temperature: float
    process_temperature: float
    rotational_speed: float
    torque: float
    tool_wear: float
    machine_failure: Literal[0, 1]
    failure_score: float | None = Field(description="Stored estimated failure score (0-1).")
    risk_band: Literal["Low", "Moderate", "High"] | None
    model_version: str
    recommendation: str
    warnings: list[str]


class PredictionHistoryResponse(BaseModel):
    """GET /api/predictions - one page plus the total for the same filter."""

    items: list[PredictionHistoryItem]
    total: int = Field(description="Total stored records matching the filter (not just this page).")
    limit: int = Field(ge=1, le=100, description="Applied page size.")
    offset: int = Field(ge=0, description="Applied offset.")
    ordering: str = Field(
        description="Deterministic ordering: created_at DESC, id DESC (newest first, id tie-breaker).",
    )


class ErrorBody(BaseModel):
    """Approved error object (docs/04): code, message, optional fields."""

    code: str = Field(description="Machine-readable error code, e.g. validation_error, model_unavailable.")
    message: str = Field(description="Human-readable explanation safe to display (no stack traces).")
    fields: list[str] | None = Field(
        default=None,
        description="Offending field names, when the error is field-specific.",
    )


class ErrorResponse(BaseModel):
    """Envelope for every non-2xx response."""

    error: ErrorBody

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "error": {
                        "code": "model_unavailable",
                        "message": "Model artifact failed integrity verification and was not loaded. "
                        "Only checksum-verified trusted artifacts are accepted.",
                    }
                },
                {
                    "error": {
                        "code": "validation_error",
                        "message": "Request validation failed: machine_type: Input should be 'L', 'M' or 'H'",
                        "fields": ["machine_type"],
                    }
                },
            ]
        }
    }
