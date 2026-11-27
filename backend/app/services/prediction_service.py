"""Prediction service (Stage 3 authorization section 6).

Flow for POST /api/predict:

1. Build the six-key record from the validated Pydantic request.
2. Reuse ``ml.predict.predict_record`` unchanged: it validates against the
   trusted metadata, constructs the six raw-name columns, calls the loaded
   pipeline's ``predict()`` (the class NEVER comes from the heuristic band)
   and ``predict_proba`` (positive column chosen via ``classes_``), applies
   the approved heuristic risk bands and collects out-of-training-range
   warnings. No preprocessing or prediction logic is duplicated here.
3. Persist AFTER a successful inference, inside one explicit transaction
   (foreign key to the registered model version; parameterized SQL).
4. Return the contract response; HTTP 201 is produced by the route only
   after this function returns, i.e. only after persistence succeeded.

Honest terminology: the score is a model-estimated, uncalibrated failure
score on the synthetic AI4I 2020 benchmark; maintenance recommendations are
conservative inspection suggestions, never machinery-control instructions
and never safety guarantees. A "No Failure" prediction never implies
guaranteed safe operation.
"""

from __future__ import annotations

import logging
import sqlite3
from datetime import datetime, timezone
from typing import Any

from ml.predict import predict_record

from backend.app.db.connection import transaction
from backend.app.db.repositories import predictions as predictions_repo
from backend.app.errors import PersistenceError
from backend.app.schemas.predict import PredictionRequest
from backend.app.services.model_lifecycle import ModelRegistry

logger = logging.getLogger("maintain_ai.prediction")

# Conservative, generic inspection-support recommendations (docs/04:
# "Recommendation is generic inspection support, not diagnosis").
RECOMMENDATION_FAILURE = (
    "Model flags a failure condition. Recommended action: schedule a manual "
    "inspection of the machine and verify sensor readings. This is a "
    "decision-support suggestion from a model trained on synthetic benchmark "
    "data - not a diagnosis and not an automated control instruction."
)
RECOMMENDATION_NO_FAILURE = (
    "Model does not flag a failure condition. Recommended action: continue "
    "the routine inspection and monitoring schedule. This is not a safety "
    "guarantee; the model can miss failures and is trained on synthetic "
    "benchmark data."
)
SCORE_TERMINOLOGY = (
    "estimated failure score = model-estimated probability on the synthetic "
    "AI4I 2020 benchmark (uncalibrated); not a guaranteed real-world failure "
    "probability"
)


def utc_now_iso() -> str:
    """Documented UTC timestamp format for all persisted/response times.

    Fixed-length ISO 8601 with microsecond precision and explicit +00:00
    offset; lexicographic ordering equals chronological ordering.
    """
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def predict_and_record(
    registry: ModelRegistry,
    db_path,
    request: PredictionRequest,
) -> dict[str, Any]:
    """Run one inference, persist it, and build the contract response."""
    api_record: dict[str, Any] = {
        "machine_type": request.machine_type,
        "air_temperature": request.air_temperature,
        "process_temperature": request.process_temperature,
        "rotational_speed": request.rotational_speed,
        "torque": request.torque,
        "tool_wear": request.tool_wear,
    }

    # Inference via the existing Stage 2 module (single source of truth).
    result = predict_record(registry.pipeline, registry.metadata, api_record)

    created_at = utc_now_iso()
    machine_failure = int(result["predicted_class"])
    recommendation = (
        RECOMMENDATION_FAILURE if machine_failure == 1 else RECOMMENDATION_NO_FAILURE
    )
    warnings = list(result.get("input_warnings", []))

    try:
        with transaction(db_path) as conn:
            prediction_id = predictions_repo.insert_prediction(
                conn,
                created_at=created_at,
                machine_type=str(api_record["machine_type"]),
                air_temperature=api_record["air_temperature"],
                process_temperature=api_record["process_temperature"],
                rotational_speed=api_record["rotational_speed"],
                torque=api_record["torque"],
                tool_wear=api_record["tool_wear"],
                machine_failure=machine_failure,
                failure_score=result.get("estimated_failure_score"),
                risk_band=result.get("risk_band"),
                model_version=registry.model_version,
                recommendation=recommendation,
                warnings=warnings,
            )
    except sqlite3.Error as exc:
        logger.error("Prediction persistence failed: %s", exc)
        raise PersistenceError(
            "The prediction was computed but could not be recorded. No "
            "successful prediction is returned and no history entry was "
            "created. Please retry."
        ) from exc

    return {
        "prediction_id": prediction_id,
        "machine_failure": machine_failure,
        "prediction_label": str(result["prediction"]),
        "failure_score": result.get("estimated_failure_score"),
        "risk_band": result.get("risk_band"),
        "model_version": registry.model_version,
        "created_at": created_at,
        "recommendation": recommendation,
        "warnings": warnings,
        "score_terminology": SCORE_TERMINOLOGY,
    }
