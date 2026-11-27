"""GET /api/health - honest application, model and database readiness.

The response always uses HTTP 200 (the health endpoint itself is working)
and reports the TRUE state in the body:

- ``ok``          model loaded AND database ready
- ``degraded``    model loaded but database unavailable
- ``unavailable`` model not loaded (missing/incompatible/corrupt artifact)

No filesystem paths, credentials or exception traces are exposed.
"""

from __future__ import annotations

from fastapi import APIRouter, Request

from backend.app.db.init_db import database_ready
from backend.app.schemas.predict import HealthResponse

router = APIRouter(tags=["health"])

API_VERSION = "1.0.0"
APP_NAME = "MAINTAIN AI Predictive Maintenance API"


def health_payload(request: Request) -> dict:
    registry = getattr(request.app.state, "model", None)
    settings = request.app.state.settings
    model_loaded = registry is not None
    db_ready = database_ready(settings.db_path)
    if model_loaded and db_ready:
        status = "ok"
    elif model_loaded and not db_ready:
        status = "degraded"
    else:
        status = "unavailable"
    return {
        "status": status,
        "model_loaded": model_loaded,
        "model_version": registry.model_version if registry else None,
        "model_error": getattr(request.app.state, "model_error", None),
        "database": "ready" if db_ready else "unavailable",
        "app": APP_NAME,
        "api_version": API_VERSION,
    }


@router.get(
    "/api/health",
    response_model=HealthResponse,
    summary="Application, model and database readiness",
    description=(
        "Reports the honest operating state of the backend. `status` is `ok` "
        "only when BOTH the checksum-verified model is loaded and the SQLite "
        "database is ready; `degraded` means the model is available but "
        "persistence is not; `unavailable` means predictions cannot be served. "
        "No internal paths or error traces are included."
    ),
    responses={
        200: {"description": "Health document (always 200; the body carries the real state)."},
    },
)
def get_health(request: Request) -> HealthResponse:
    return HealthResponse(**health_payload(request))
