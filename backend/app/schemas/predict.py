"""Request and response schemas for the prediction API.

The request model is the strict Pydantic counterpart of
``contracts/predict_request.schema.json`` (the authoritative contract):

- exactly the six approved machine features (``extra="forbid"`` rejects
  unexpected fields, mirroring ``additionalProperties: false``);
- ``machine_type`` restricted to the L/M/H enum;
- numeric fields use Pydantic ``strict=True`` so booleans and numeric
  strings are REJECTED (JSON numbers only), with ``allow_inf_nan=False``
  (NaN/Infinity rejected) and the contract bounds
  (temperatures/RPM ``exclusiveMinimum: 0`` -> ``gt=0``;
  torque/tool wear ``minimum: 0`` -> ``ge=0``).

Validation happens BEFORE any model inference: invalid requests never touch
the pipeline and never create history records.

The response is the docs/04 contract response (prediction_id,
machine_failure, failure_score, risk_band, model_version, created_at,
recommendation, warnings) plus two clearly-additive honest-labelling fields
(``prediction_label`` human-readable class and ``score_terminology``);
the additive fields are documented in the OpenAPI schema and README.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class PredictionRequest(BaseModel):
    """POST /api/predict body - exactly the approved six machine features."""

    model_config = ConfigDict(extra="forbid", json_schema_extra={
        "title": "PredictionRequest",
        "examples": [
            {
                "machine_type": "L",
                "air_temperature": 298.1,
                "process_temperature": 308.6,
                "rotational_speed": 1551,
                "torque": 42.8,
                "tool_wear": 0,
            }
        ],
    })

    machine_type: Literal["L", "M", "H"] = Field(
        description="Machine quality type: L (low), M (medium) or H (high).",
    )
    air_temperature: float = Field(
        strict=True, gt=0, allow_inf_nan=False,
        description="Air temperature in kelvin [K]. Must be > 0.",
    )
    process_temperature: float = Field(
        strict=True, gt=0, allow_inf_nan=False,
        description="Process temperature in kelvin [K]. Must be > 0.",
    )
    rotational_speed: float = Field(
        strict=True, gt=0, allow_inf_nan=False,
        description="Rotational speed in revolutions per minute [rpm]. Must be > 0.",
    )
    torque: float = Field(
        strict=True, ge=0, allow_inf_nan=False,
        description="Torque in newton meters [Nm]. Must be >= 0.",
    )
    tool_wear: float = Field(
        strict=True, ge=0, allow_inf_nan=False,
        description="Tool wear in minutes [min]. Must be >= 0.",
    )


class PredictionResponse(BaseModel):
    """201 response for POST /api/predict (docs/04 contract + additive labels)."""

    prediction_id: int = Field(description="Database id of the persisted prediction record.")
    machine_failure: Literal[0, 1] = Field(
        description="Predicted class from the trained pipeline's predict(): 1 = failure, 0 = no failure.",
    )
    prediction_label: Literal["Failure", "No Failure"] = Field(
        description="Human-readable predicted class label (same evidence as machine_failure).",
    )
    failure_score: float = Field(
        ge=0, le=1,
        description=(
            "Estimated failure score (uncalibrated model-estimated probability "
            "on the synthetic AI4I 2020 benchmark)."
        ),
    )
    risk_band: Literal["Low", "Moderate", "High"] = Field(
        description=(
            "Heuristic display band on the score: Low < 0.30, Moderate "
            "0.30-<0.70, High >= 0.70. Never used to derive the class."
        ),
    )
    model_version: str = Field(description="Active model version string.")
    created_at: str = Field(
        description="UTC timestamp of the prediction, ISO 8601 with +00:00 offset.",
    )
    recommendation: str = Field(
        description=(
            "Conservative inspection recommendation (decision support only; "
            "not a diagnosis, control instruction or safety guarantee)."
        ),
    )
    warnings: list[str] = Field(
        description=(
            "Reliability warnings, e.g. inputs outside the training feature "
            "ranges. Empty list when all inputs are inside the training ranges."
        ),
    )
    score_terminology: str = Field(
        description="Fixed honest-terminology note explaining what the score is and is not.",
    )


class HealthResponse(BaseModel):
    """GET /api/health - honest ready/degraded/unavailable states."""

    status: Literal["ok", "degraded", "unavailable"] = Field(
        description=(
            "ok = model and database ready; degraded = model ready but "
            "database unavailable; unavailable = model not loaded."
        ),
    )
    model_loaded: bool = Field(description="True when the checksum-verified model is loaded.")
    model_version: str | None = Field(
        description="Active model version, or null when no model is loaded.",
    )
    model_error: str | None = Field(
        description=(
            "Sanitized startup failure reason when no model is loaded "
            "(no filesystem paths, no exception traces), else null."
        ),
    )
    database: Literal["ready", "unavailable"] = Field(
        description="SQLite database readiness.",
    )
    app: str = Field(description="Application name.")
    api_version: str = Field(description="API contract version implemented by this backend.")
