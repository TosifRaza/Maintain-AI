"""GET /api/data/summary - serve the real Stage 1 dataset statistics."""

from __future__ import annotations

from fastapi import APIRouter, Request

from backend.app.schemas.analytics import DataSummaryResponse
from backend.app.schemas.history import ErrorResponse
from backend.app.services.data_summary_service import load_data_summary

router = APIRouter(tags=["data"])


@router.get(
    "/api/data/summary",
    response_model=DataSummaryResponse,
    summary="Dataset summary from the Stage 1 artifact",
    description=(
        "Returns the actual statistics stored in artifacts/data_summary.json "
        "by the Stage 1 EDA build. Full-dataset integrity statistics "
        "(10,000 rows) and training-only exploratory statistics (8,000-row "
        "locked training partition) are returned with explicit scope labels. "
        "If the artifact is missing or structurally invalid the API answers "
        "503 and fabricates NO fallback statistics."
    ),
    responses={
        200: {"description": "Dataset summary (stored Stage 1 statistics)."},
        503: {
            "model": ErrorResponse,
            "description": "Summary artifact missing or malformed.",
            "content": {
                "application/json": {
                    "example": {
                        "error": {
                            "code": "analytics_artifact_unavailable",
                            "message": "Dataset summary artifact is missing. Run the "
                            "Stage 1 EDA build (`python -m ml.eda build`) to generate "
                            "data_summary.json; no fallback statistics are fabricated.",
                        }
                    }
                }
            },
        },
    },
)
def get_data_summary(request: Request) -> DataSummaryResponse:
    settings = request.app.state.settings
    return DataSummaryResponse(**load_data_summary(settings.artifacts_dir))
