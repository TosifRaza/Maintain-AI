"""GET /api/model/metrics - serve the stored Stage 2 evaluation evidence."""

from __future__ import annotations

from fastapi import APIRouter, Request

from backend.app.errors import AnalyticsArtifactError
from backend.app.schemas.analytics import MetricsResponse
from backend.app.schemas.history import ErrorResponse
from backend.app.services.metrics_service import load_metrics_bundle

router = APIRouter(tags=["model"])


@router.get(
    "/api/model/metrics",
    response_model=MetricsResponse,
    summary="Model evaluation metrics from the Stage 2 artifacts",
    description=(
        "Returns the recorded Stage 2 evaluation evidence for the active "
        "model: baseline 5-fold CV, pooled training OOF results, tuned "
        "GridSearchCV comparison, the locked selection record, the single "
        "final held-out test evaluation (metrics, confusion matrix, "
        "classification report) and the global permutation feature "
        "importance. Everything is served from stored artifacts and is NOT "
        "recalculated at request time. CV, OOF and held-out results are "
        "returned under separate, explicitly-labelled sections. Fails with "
        "503 when artifacts are missing/malformed or when they describe a "
        "different model version than the active one."
    ),
    responses={
        200: {"description": "Stored evaluation evidence for the active model."},
        503: {
            "model": ErrorResponse,
            "description": "Metrics artifacts missing/malformed or version mismatch.",
            "content": {
                "application/json": {
                    "example": {
                        "error": {
                            "code": "metrics_model_version_mismatch",
                            "message": "Stored metrics describe model version v0.0.0-other, "
                            "but the active model is v1.0.0-20261127-decision_tree-2adf8c63. "
                            "Refusing to present metrics of a different model as active performance.",
                        }
                    }
                }
            },
        },
    },
)
def get_model_metrics(request: Request) -> MetricsResponse:
    settings = request.app.state.settings
    registry = getattr(request.app.state, "model", None)
    active_version = registry.model_version if registry else None
    if active_version is None:
        # No active model: stored metrics cannot be attributed to a served model.
        raise AnalyticsArtifactError(
            "No active model is loaded, so stored evaluation metrics cannot "
            "be attributed to a served model. Load a checksum-verified "
            "artifact first (see /api/health).",
            code="metrics_model_unavailable",
        )
    bundle = load_metrics_bundle(settings.artifacts_dir, active_version)
    return MetricsResponse(**bundle)
