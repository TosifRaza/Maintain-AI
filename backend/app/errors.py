"""Structured error envelope and exception handling (Stage 3 authorization §10).

Every error returned by this API uses the approved shape from docs/04::

    {"error": {"code": "<machine-readable code>",
               "message": "<human-readable explanation>",
               "fields": ["< offending field names, when field-specific >"]}}

- HTTP 422 for invalid requests (Pydantic validation mapped into the same
  envelope, consistently documented instead of the native FastAPI body).
- HTTP 503 for unavailable/incompatible model artifacts and for persistence
  failures.
- HTTP 500 for unexpected errors - a generic message only; raw stack traces
  are logged server-side and never returned to clients.
"""

from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger("maintain_ai.errors")


class AppError(Exception):
    """Base class for API errors carrying the approved envelope fields."""

    status_code: int = 500
    code: str = "internal_error"

    def __init__(self, message: str, *, fields: list[str] | None = None,
                 code: str | None = None, status_code: int | None = None):
        super().__init__(message)
        self.message = message
        self.fields = fields
        if code is not None:
            self.code = code
        if status_code is not None:
            self.status_code = status_code


class ModelUnavailableError(AppError):
    """Model artifact missing, unreadable or checksum-failed (HTTP 503)."""

    status_code = 503
    code = "model_unavailable"


class ModelIncompatibleError(AppError):
    """Model artifact loads but does not match the approved schema (HTTP 503)."""

    status_code = 503
    code = "model_incompatible"


class PersistenceError(AppError):
    """Database unavailable or write failed (HTTP 503)."""

    status_code = 503
    code = "persistence_error"


class AnalyticsArtifactError(AppError):
    """Analytics artifact missing or structurally invalid (HTTP 503)."""

    status_code = 503
    code = "analytics_artifact_unavailable"


def error_body(code: str, message: str, fields: list[str] | None = None) -> dict[str, Any]:
    error: dict[str, Any] = {"code": code, "message": message}
    if fields:
        error["fields"] = fields
    return {"error": error}


def _field_names(exc: RequestValidationError) -> list[str]:
    names: list[str] = []
    for err in exc.errors():
        loc = [str(part) for part in err.get("loc", []) if str(part) != "body"]
        names.append(".".join(loc) if loc else "body")
    return names


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(_: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content=error_body(exc.code, exc.message, exc.fields),
        )

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        # Consistent 422 envelope for all request validation failures.
        summary = "; ".join(
            f"{'.'.join(str(p) for p in err.get('loc', []))}: {err.get('msg', 'invalid')}"
            for err in exc.errors()[:5]
        )
        return JSONResponse(
            status_code=422,
            content=error_body(
                "validation_error",
                f"Request validation failed: {summary}",
                _field_names(exc),
            ),
        )

    @app.exception_handler(Exception)
    async def handle_unexpected_error(_: Request, exc: Exception) -> JSONResponse:
        # Logged server-side with traceback; clients get a generic message only.
        logger.exception("Unhandled server error: %s", exc)
        return JSONResponse(
            status_code=500,
            content=error_body(
                "internal_error",
                "Unexpected server error. The incident has been logged; no "
                "technical details are disclosed for security reasons.",
            ),
        )
