"""MAINTAIN AI backend application factory (Stage 3).

Startup (lifespan) sequence, in order:

1. Load the trained Stage 2 pipeline ONCE via the trusted pointer/checksum
   chain (``services.model_lifecycle.load_registry``). Failure never aborts
   the process: the app starts so /api/health can honestly report
   `unavailable` and prediction endpoints answer 503. No retraining, no
   fallback to any other model version.
2. Initialize the SQLite database idempotently from contracts/schema.sql.
3. Register the active model version in ``model_versions`` (INSERT OR
   IGNORE; immutable identifiers; historical rows never overwritten).

Runtime characteristics:

- CORS restricted to explicitly configured origins (no wildcard, no
  credentials - the API uses no cookies).
- Every error uses the approved envelope {error: {code, message, fields?}}.
- The OpenAPI schema is generated from these models and is checked against
  contracts/predict_request.schema.json by an automated contract-drift test.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.config import Settings
from backend.app.db.connection import transaction
from backend.app.db.init_db import init_db
from backend.app.db.repositories.model_versions import (
    count_model_versions,
    register_model_version,
)
from backend.app.errors import (
    ModelIncompatibleError,
    ModelUnavailableError,
    PersistenceError,
    register_exception_handlers,
)
from backend.app.middleware.request_size import RequestSizeLimitMiddleware, build_size_limits
from backend.app.routes import artifacts, batch, data, health, model, monitoring, predictions
from backend.app.services.model_lifecycle import (
    load_registry,
    register_active_model_version,
)

logger = logging.getLogger("maintain_ai.app")

API_TITLE = "MAINTAIN AI Predictive Maintenance API"
API_VERSION = "1.0.0"
API_DESCRIPTION = """
Machine-failure prediction API for the MAINTAIN AI project (MCA final-year
project), backed by the frozen Stage 2 Decision Tree pipeline trained on the
official UCI AI4I 2020 synthetic benchmark dataset.

**Honest-model disclaimer.** The estimated failure score is an *uncalibrated
model-estimated probability learned from a synthetic benchmark* - not a
guaranteed real-world failure probability. Risk bands (Low / Moderate /
High) are heuristic display buckets derived from the score; the predicted
class always comes from the trained pipeline's `predict()` method, never
from the band. Recommendations are conservative inspection suggestions -
never automated machinery control instructions and never safety guarantees;
a *No Failure* response does not imply safe operation.

**Endpoints.** `GET /api/health` (readiness), `GET /api/data/summary`
(Stage 1 dataset statistics), `GET /api/model/metrics` (stored Stage 2
evaluation evidence), `POST /api/predict` (single prediction, persisted),
`GET /api/predictions` (history), `GET /api/predictions/export` (CSV),
`POST /api/predict/batch` (CSV batch upload, non-persisting, Stage 5),
`GET /api/predict/batch/template` (sample CSV template),
`GET /api/monitoring/replay/meta` and `GET /api/monitoring/replay/{index}`
(explicitly SIMULATED training-partition replay, Stage 5) and
`GET /api/artifacts/charts/{name}` (read-only approved chart artifacts,
Stage 5). The illustrative request values shown in examples are labelled
as such and are not real machine measurements.
"""


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the FastAPI application with the configured settings."""
    settings = settings or Settings.from_env()
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # --- 1. model: load once, honestly report failure -------------------
        app.state.model = None
        app.state.model_error = None
        app.state.model_error_code = None
        try:
            registry = load_registry(settings.model_dir)
            app.state.model = registry
        except (ModelUnavailableError, ModelIncompatibleError) as exc:
            # Keep the SPECIFIC failure code so 503 responses can honestly
            # distinguish model_unavailable from model_incompatible.
            app.state.model_error = f"{exc.code}: {exc.message}"
            app.state.model_error_code = exc.code
            logger.error("Model unavailable at startup: %s", exc.message)

        # --- 2. database: idempotent init from the approved contract --------
        app.state.db_ready = False
        app.state.db_error = None
        try:
            init_db(settings.db_path)
            app.state.db_ready = True
        except PersistenceError as exc:
            app.state.db_error = exc.message
            logger.error("Database unavailable at startup: %s", exc.message)

        # --- 3. register the active model version (immutable) ---------------
        if app.state.model is not None and app.state.db_ready:
            try:
                fields = register_active_model_version(app.state.model)
                with transaction(settings.db_path) as conn:
                    inserted = register_model_version(conn, **fields)
                    total = count_model_versions(conn)
                if inserted:
                    logger.info("Registered model version %s.", fields["version"])
                else:
                    logger.info(
                        "Model version %s already registered; history preserved "
                        "(insert-only).", fields["version"]
                    )
                logger.info("model_versions rows: %d.", total)
            except (PersistenceError, ModelIncompatibleError) as exc:
                # Without its model_versions row, prediction inserts would
                # violate the FK; degrade the database honestly instead.
                app.state.db_ready = False
                app.state.db_error = (
                    f"Active model version could not be registered: {exc.message}"
                )
                logger.error("Model version registration failed: %s", exc.message)

        logger.info(
            "Startup complete: model=%s, database=%s.",
            app.state.model.model_version if app.state.model else "unavailable",
            "ready" if app.state.db_ready else "unavailable",
        )
        yield
        # Nothing to release: connections are per-operation, the pipeline is
        # an in-memory object, SQLite needs no teardown.

    app = FastAPI(
        title=API_TITLE,
        version=API_VERSION,
        description=API_DESCRIPTION,
        lifespan=lifespan,
        docs_url="/docs",
        redoc_url="/redoc",
        openapi_url="/openapi.json",
    )
    app.state.settings = settings

    # Stage 5 approved enhancement C: actual server-side request-size
    # enforcement (bounded reading; structured 413). Limits are documented
    # in backend/app/middleware/request_size.py and docs/04. Registered
    # BEFORE CORS so CORS (added next, i.e. outermost) decorates even the
    # middleware-generated 413 responses with the approved origin headers.
    app.add_middleware(
        RequestSizeLimitMiddleware,
        limits=build_size_limits(),
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.allowed_origins),
        allow_credentials=False,  # the API uses no cookies/credentials
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
        # Stage 5 approved enhancement B: let the browser READ the backend-
        # generated CSV attachment filename (Content-Disposition is not a
        # CORS-safelisted response header). Still no wildcard origins and
        # no credentials support.
        expose_headers=["Content-Disposition"],
        max_age=600,
    )

    register_exception_handlers(app)
    app.include_router(health.router)
    app.include_router(data.router)
    app.include_router(model.router)
    app.include_router(predictions.router)
    app.include_router(batch.router)
    app.include_router(monitoring.router)
    app.include_router(artifacts.router)
    return app
