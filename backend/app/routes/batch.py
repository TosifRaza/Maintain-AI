"""Batch prediction endpoints (Stage 5 approved feature 1).

POST /api/predict/batch
    multipart/form-data with one file part named ``file`` (UTF-8 CSV).
    Row-wise processing through the SAME trained pipeline as POST
    /api/predict; NON-PERSISTING by design. Structural limits are enforced
    twice: coarse body cap by the request-size middleware (documented
    bounded reading), exact 1 MiB file limit here.

GET /api/predict/batch/template
    Downloads the documented sample CSV template (six approved headers plus
    four clearly-labelled illustrative rows). Formula-injection-safe.
"""

from __future__ import annotations

from fastapi import APIRouter, File, Request, UploadFile
from fastapi.responses import Response

from backend.app.errors import AppError, ModelIncompatibleError, ModelUnavailableError
from backend.app.routes.predictions import _require_model
from backend.app.schemas.batch import (
    BatchPredictionResponse,
    BatchTemplateMeta,
)
from backend.app.services import batch_service
from backend.app.services.batch_service import (
    MAX_DATA_ROWS,
    MAX_FILE_BYTES,
    TEMPLATE_FILENAME,
    build_template_csv,
    predict_batch,
)

router = APIRouter(tags=["batch"])


@router.post(
    "/api/predict/batch",
    response_model=BatchPredictionResponse,
    summary="Predict machine failure for a batch of CSV rows (non-persisting)",
    description=(
        "Accepts one multipart/form-data file part named `file` containing "
        "UTF-8 CSV text with EXACTLY the six documented API-compatible "
        "headers (machine_type, air_temperature, process_temperature, "
        "rotational_speed, torque, tool_wear; any order, no duplicates, no "
        "missing or unexpected columns). Limits: the CSV file must be at "
        "most 1 MiB and contain at most 1000 data rows. Valid rows are "
        "predicted by the same checksum-verified Stage 2 Decision Tree "
        "pipeline used by POST /api/predict; invalid rows are returned "
        "row-wise with actionable errors, so mixed valid/invalid uploads "
        "succeed partially. Batch assessments are NON-PERSISTING by design: "
        "nothing is written to the prediction history. The failure score is "
        "an uncalibrated model-estimated probability on the synthetic AI4I "
        "2020 benchmark; risk bands are heuristic display buckets."
    ),
    responses={
        200: {"description": "Row-wise outcomes (results + errors), even when some rows are invalid."},
        413: {
            "description": "Upload exceeds the documented size limits "
            "(1 MiB CSV file; outer multipart body guard).",
            "content": {
                "application/json": {
                    "example": {
                        "error": {
                            "code": "request_too_large",
                            "message": "The request body exceeds the maximum accepted size ...",
                        }
                    }
                }
            },
        },
        422: {
            "description": "Structural CSV problems: empty file, invalid encoding, "
            "malformed CSV, invalid/missing/duplicate headers, or more than 1000 data rows.",
            "content": {
                "application/json": {
                    "examples": {
                        "invalid_headers": {
                            "value": {"error": {"code": "invalid_headers",
                                                "message": "The CSV header must be exactly the six "
                                                "documented API-compatible headers (any order): missing "
                                                "header(s): torque; unexpected header(s): tool_wear_minutes."}},
                        },
                        "row_limit_exceeded": {
                            "value": {"error": {"code": "row_limit_exceeded",
                                                "message": "The CSV contains more than 1000 data rows."}},
                        },
                        "invalid_encoding": {
                            "value": {"error": {"code": "invalid_encoding",
                                                "message": "The uploaded file is not valid UTF-8 text."}},
                        },
                    }
                }
            },
        },
        503: {
            "description": "Model unavailable or incompatible; nothing is predicted and nothing is persisted.",
            "content": {
                "application/json": {
                    "example": {
                        "error": {"code": "model_unavailable",
                                  "message": "Prediction service is unavailable: no checksum-verified "
                                  "model is loaded."}
                    }
                }
            },
        },
    },
)
async def post_predict_batch(request: Request, file: UploadFile = File(..., description="CSV file (UTF-8, six documented headers, <= 1 MiB, <= 1000 data rows).")) -> BatchPredictionResponse:
    registry = _require_model(request)

    if not file.filename:
        raise AppError(
            "No file was provided. Attach one CSV file as the 'file' form field.",
            code="missing_file",
            status_code=422,
        )

    raw = await file.read()
    if len(raw) > MAX_FILE_BYTES:
        raise AppError(
            "The uploaded CSV file is larger than the approved 1 MiB limit. "
            "Reduce the file size (at most 1000 data rows) and retry.",
            code="file_too_large",
            status_code=413,
        )

    outcome = predict_batch(registry, raw)
    return BatchPredictionResponse(**outcome)


@router.get(
    "/api/predict/batch/template",
    summary="Download the documented sample CSV template",
    description=(
        "Returns the sample CSV template for POST /api/predict/batch: the six "
        "documented API-compatible headers followed by four clearly-labelled "
        "illustrative example rows (synthetic values, documented as such - "
        "not real machine measurements and not expected outcomes). The "
        "template is itself a valid upload. Text cells are protected against "
        "spreadsheet formula injection."
    ),
    responses={
        200: {
            "description": "CSV template (text/csv; charset=utf-8) as a download attachment.",
            "content": {
                "text/csv": {
                    "schema": {"type": "string"},
                    "example": (
                        "machine_type,air_temperature,process_temperature,rotational_speed,torque,tool_wear\r\n"
                        "L,298.1,308.6,1551,42.8,0\r\n"
                    ),
                }
            },
        },
    },
)
def get_batch_template() -> Response:
    meta = BatchTemplateMeta(
        filename=TEMPLATE_FILENAME,
        headers=list(batch_service.EXPECTED_HEADERS),
        illustrative_row_count=len(batch_service.TEMPLATE_ROWS) - 1,
        max_file_bytes=MAX_FILE_BYTES,
        max_data_rows=MAX_DATA_ROWS,
        note=(
            "Sample template for POST /api/predict/batch. The example rows are "
            "labelled illustrative inputs (synthetic values, not real machine "
            "measurements and not expected outcomes). Replace them with your "
            "own six-column rows; at most 1000 data rows and 1 MiB per upload."
        ),
    )
    csv_text = build_template_csv()
    return Response(
        content=csv_text,
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{meta.filename}"',
            "X-Batch-Template-Meta": "available-at-/api/predict/batch/template",
        },
    )


# Re-exported so contract tests (and the OpenAPI export) can reference the
# honest error classes used by this router without importing internals.
__all__ = [
    "router",
    "post_predict_batch",
    "get_batch_template",
    "ModelUnavailableError",
    "ModelIncompatibleError",
]
