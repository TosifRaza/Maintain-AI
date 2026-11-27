"""Prediction endpoints: POST /api/predict, GET /api/predictions,
GET /api/predictions/export.

Contract anchors (docs/04, authoritative):

- POST /api/predict -> 201 after persistence, 422 invalid input (zero
  records created), 503 when the model is unavailable or persistence fails.
- GET /api/predictions -> 200 {items,total,limit,offset}, newest first;
  limit 1-100 default 20, offset >= 0, optional machine_failure 0/1.
- GET /api/predictions/export -> 200 text/csv, same filter, attachment
  filename, formula-injection-sanitized text cells.
"""

from __future__ import annotations

from fastapi import APIRouter, Query, Request, Response

from backend.app.db.connection import connection
from backend.app.db.repositories import predictions as predictions_repo
from backend.app.errors import (
    ModelIncompatibleError,
    ModelUnavailableError,
    PersistenceError,
)
from backend.app.schemas.history import ErrorResponse, PredictionHistoryResponse
from backend.app.schemas.predict import PredictionRequest, PredictionResponse
from backend.app.services import history_service
from backend.app.services.prediction_service import predict_and_record

router = APIRouter(tags=["predictions"])

_ORDERING_DOC = "created_at DESC, id DESC (newest first, id tie-breaker)"


def _require_model(request: Request):
    registry = getattr(request.app.state, "model", None)
    if registry is None:
        # Honest 503 taxonomy (Stage 5 bug-fix section 3): report the
        # SPECIFIC startup failure so clients can distinguish a missing/
        # corrupt artifact from an incompatible one.
        code = getattr(request.app.state, "model_error_code", None)
        if code == "model_incompatible":
            raise ModelIncompatibleError(
                "The loaded model artifact is incompatible with the approved "
                "contract (schema/metadata mismatch). Prediction is disabled; "
                "no prediction is ever fabricated. Restore the approved model "
                "artifact and restart the backend."
            )
        raise ModelUnavailableError(
            "Prediction service is unavailable: no checksum-verified model is "
            "loaded. Start the backend with the trusted model artifact in the "
            "configured model directory; the API never fabricates predictions "
            "and never retrains automatically."
        )
    return registry


@router.post(
    "/api/predict",
    status_code=201,
    response_model=PredictionResponse,
    summary="Predict machine failure for one measurement set",
    description=(
        "Runs the frozen Stage 2 Decision Tree pipeline on exactly six "
        "machine features (machine_type, air_temperature [K], "
        "process_temperature [K], rotational_speed [rpm], torque [Nm], "
        "tool_wear [min]). The predicted class comes from the pipeline's "
        "predict(); the score is the model-estimated, UNCALIBRATED failure "
        "probability on the synthetic AI4I 2020 benchmark (not a guaranteed "
        "real-world probability); the risk band is a heuristic display "
        "bucket (Low < 0.30, Moderate < 0.70, High >= 0.70) and is never "
        "used to derive the class. Inputs outside the training feature "
        "ranges are accepted with explicit reliability warnings - they are "
        "never clipped or modified. HTTP 201 is returned only after the "
        "prediction record has been persisted to SQLite."
    ),
    responses={
        201: {"description": "Prediction computed AND persisted."},
        422: {
            "model": ErrorResponse,
            "description": "Invalid request (missing/unexpected fields, invalid category, "
            "wrong types, boolean or non-finite values, out-of-domain values). "
            "No prediction record is created.",
            "content": {
                "application/json": {
                    "examples": {
                        "invalid_category": {
                            "summary": "Unknown machine type",
                            "value": {"error": {"code": "validation_error",
                                                "message": "Request validation failed: "
                                                "machine_type: Input should be 'L', 'M' or 'H'",
                                                "fields": ["machine_type"]}},
                        },
                        "unexpected_field": {
                            "summary": "Extra field beyond the six allowed",
                            "value": {"error": {"code": "validation_error",
                                                "message": "Request validation failed: "
                                                "extra field not permitted",
                                                "fields": ["tool_wear_minutes"]}},
                        },
                        "boolean_number": {
                            "summary": "Boolean in a numeric field",
                            "value": {"error": {"code": "validation_error",
                                                "message": "Request validation failed: "
                                                "torque: Input should be a valid number",
                                                "fields": ["torque"]}},
                        },
                    }
                }
            },
        },
        503: {
            "model": ErrorResponse,
            "description": "Model unavailable (missing/corrupt/incompatible artifact) or "
            "persistence failure. No fabricated prediction, no history entry on failure.",
            "content": {
                "application/json": {
                    "examples": {
                        "model_unavailable": {
                            "value": {"error": {"code": "model_unavailable",
                                                "message": "Prediction service is unavailable: "
                                                "no checksum-verified model is loaded."}},
                        },
                        "persistence_error": {
                            "value": {"error": {"code": "persistence_error",
                                                "message": "The prediction was computed but could "
                                                "not be recorded. No successful prediction is "
                                                "returned and no history entry was created."}},
                        },
                    }
                }
            },
        },
    },
)
def post_predict(request: Request, body: PredictionRequest) -> PredictionResponse:
    registry = _require_model(request)
    settings = request.app.state.settings
    result = predict_and_record(registry, settings.db_path, body)
    return PredictionResponse(**result)


@router.get(
    "/api/predictions",
    response_model=PredictionHistoryResponse,
    summary="Prediction history (paginated, filterable)",
    description=(
        "Returns stored prediction records newest first "
        f"({_ORDERING_DOC}). Query parameters: limit (1-100, default 20), "
        "offset (>= 0), optional machine_failure (0 or 1). The total refers "
        "to the whole filtered set, not just this page. An empty history is "
        "a normal 200 response with items: [] and total: 0."
    ),
    responses={
        200: {"description": "Page of stored predictions (possibly empty)."},
        422: {
            "model": ErrorResponse,
            "description": "Invalid pagination or filter parameters.",
            "content": {
                "application/json": {
                    "example": {
                        "error": {
                            "code": "validation_error",
                            "message": "Request validation failed: limit: Input should be less "
                            "than or equal to 100",
                            "fields": ["query.limit"],
                        }
                    }
                }
            },
        },
        503: {
            "model": ErrorResponse,
            "description": "Database unavailable.",
        },
    },
)
def get_predictions(
    request: Request,
    limit: int = Query(20, ge=1, le=100, description="Page size (1-100)."),
    offset: int = Query(0, ge=0, description="Number of records to skip."),
    machine_failure: int | None = Query(
        None, ge=0, le=1, description="Optional filter on the predicted class (0 or 1)."
    ),
) -> PredictionHistoryResponse:
    settings = request.app.state.settings
    try:
        with connection(settings.db_path) as conn:
            records, total = predictions_repo.list_predictions(
                conn, limit=limit, offset=offset, machine_failure=machine_failure
            )
    except Exception as exc:
        raise PersistenceError(
            "Prediction history is unavailable because the database could not "
            "be read."
        ) from exc
    return PredictionHistoryResponse(
        items=[history_service.history_item(r) for r in records],
        total=total,
        limit=limit,
        offset=offset,
        ordering=_ORDERING_DOC,
    )


@router.get(
    "/api/predictions/export",
    summary="Export prediction history as CSV",
    description=(
        "Streams the stored prediction records matching the same optional "
        "machine_failure filter as a CSV attachment (RFC 4180, UTF-8, "
        "header row). Exported rows contain actual stored data only - no "
        "secrets, internal filesystem paths or unsupported fields. Text "
        "cells are sanitized against spreadsheet formula injection (leading "
        "=, +, -, @, TAB or CR characters are prefixed with an apostrophe)."
    ),
    responses={
        200: {
            "description": "CSV file (text/csv; charset=utf-8) with a Content-Disposition attachment name.",
            "content": {
                "text/csv": {
                    "schema": {"type": "string"},
                    "example": (
                        "id,created_at,machine_type,air_temperature,process_temperature,"
                        "rotational_speed,torque,tool_wear,machine_failure,failure_score,"
                        "risk_band,model_version,recommendation,warnings\r\n"
                        '1,2026-11-27T10:15:30.123456+00:00,L,298.1,308.6,1551.0,42.8,0.0,0,'
                        '0.0004,Low,v1.0.0-20261127-decision_tree-2adf8c63,'
                        '"Model does not flag a failure condition...","[]"\r\n'
                    ),
                }
            },
        },
        503: {
            "model": ErrorResponse,
            "description": "Database unavailable.",
        },
    },
)
def export_predictions(
    request: Request,
    machine_failure: int | None = Query(
        None, ge=0, le=1, description="Optional filter on the predicted class (0 or 1)."
    ),
) -> Response:
    settings = request.app.state.settings
    try:
        with connection(settings.db_path) as conn:
            records = list(predictions_repo.iter_predictions(conn, machine_failure=machine_failure))
    except Exception as exc:
        raise PersistenceError(
            "Prediction export is unavailable because the database could not "
            "be read."
        ) from exc
    csv_text = history_service.export_csv(records)
    filename = history_service.export_filename()
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
