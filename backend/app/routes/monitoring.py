"""Simulated monitoring replay endpoints (Stage 5 approved feature 2).

Read-only, additive, non-persisting:

- GET /api/monitoring/replay/meta
    Feature metadata: simulated flag, sequence definition, record count,
    dataset provenance, honest-labelling notes. Model unavailable -> 503.

- GET /api/monitoring/replay/{index}
    One replay step (0-based position in the documented training-partition
    sequence): the actual six sensor values from the official dataset, the
    recorded historical label (transparency only), and the LIVE inference
    through the same trained pipeline as POST /api/predict. Out-of-range
    index -> 422. Nothing is persisted anywhere.
"""

from __future__ import annotations

import math

from fastapi import APIRouter, Path as PathParam, Request
from pydantic import BaseModel, Field

from backend.app.errors import AnalyticsArtifactError
from backend.app.routes.predictions import _require_model
from backend.app.services import replay_service
from backend.app.services.replay_service import (
    load_training_partition,
    replay_meta,
    replay_record,
)

router = APIRouter(tags=["monitoring"])


class ReplayMetaResponse(BaseModel):
    simulated: bool = Field(description="Always true: this feature replays recorded benchmark data.")
    total_records: int = Field(ge=1, description="Number of records in the replay sequence (training partition size).")
    sequence: str = Field(description="How the replay sequence is defined.")
    fields: list[str] = Field(description="Approved sensor fields returned per step.")
    field_units: dict[str, str] = Field(description="Units per sensor field.")
    model_version: str = Field(description="Active model version used for replay inference.")
    dataset: dict = Field(description="Dataset provenance (name, DOI, SHA-256).")
    persisted: bool = Field(description="Always false: replay assessments never write to the prediction history.")
    scope_note: str = Field(description="Honest-scope note (simulated data, not live monitoring).")
    provenance_note: str = Field(description="Record provenance note.")
    recorded_label_note: str = Field(description="Explanation of the recorded historical label field.")


class ReplayInference(BaseModel):
    machine_failure: int = Field(ge=0, le=1, description="Predicted class from pipeline.predict().")
    prediction_label: str = Field(description='"Failure" or "No Failure".')
    failure_score: float = Field(ge=0, le=1, description="Estimated failure score (uncalibrated, synthetic benchmark).")
    risk_band: str = Field(description="Heuristic display band (Low/Moderate/High).")
    warnings: list[str] = Field(description="Reliability warnings (e.g. out-of-training-range values).")
    model_version: str = Field(description="Model version used for this inference.")


class ReplayRecordResponse(BaseModel):
    index: int = Field(ge=0, description="0-based position in the replay sequence.")
    total_records: int = Field(ge=1, description="Sequence length (training partition size).")
    simulated: bool = Field(description="Always true.")
    persisted: bool = Field(description="Always false: nothing is written for replay steps.")
    source: dict = Field(description="Record provenance (source dataset row / UDI, training partition).")
    inputs: dict = Field(description="The six actual sensor values of the dataset record.")
    recorded: dict = Field(description="Recorded historical label from the dataset (transparency only).")
    inference: ReplayInference = Field(description="Live inference result from the trained pipeline.")
    scope_note: str = Field(description="Honest-scope note.")


@router.get(
    "/api/monitoring/replay/meta",
    response_model=ReplayMetaResponse,
    summary="Simulated monitoring replay metadata (read-only, simulated)",
    description=(
        "Metadata for the explicitly SIMULATED monitoring feature: the "
        "replay sequence is the documented training-partition records of the "
        "official AI4I 2020 dataset in original file order. This is NOT live "
        "sensor monitoring and NOT a chronological history of one machine. "
        "Held-out test records are never served. Replay assessments are "
        "never persisted."
    ),
    responses={
        503: {"description": "Model unavailable, or the verified dataset/manifest is unavailable."},
    },
)
def get_replay_meta(request: Request) -> ReplayMetaResponse:
    registry = _require_model(request)
    partition = load_training_partition(request.app.state.settings)
    return ReplayMetaResponse(**replay_meta(registry, partition))


@router.get(
    "/api/monitoring/replay/{index}",
    response_model=ReplayRecordResponse,
    summary="One simulated replay step: actual training record + live inference",
    description=(
        "Returns replay step `index` (0-based, within the documented "
        "training-partition sequence): the actual six sensor values from the "
        "official dataset, the recorded historical failure label "
        "(transparency only, not a live outcome) and the inference of the "
        "same checksum-verified pipeline used by POST /api/predict. "
        "Simulated data; never persisted; held-out test records are never "
        "served."
    ),
    responses={
        422: {
            "description": "Index outside the replay sequence (0 .. total_records-1).",
            "content": {
                "application/json": {
                    "example": {
                        "error": {
                            "code": "replay_index_out_of_range",
                            "message": "Replay index 8000 is outside the sequence of 8000 training-partition records.",
                        }
                    }
                }
            },
        },
        503: {"description": "Model or verified dataset unavailable."},
    },
)
def get_replay_record(
    request: Request,
    index: int = PathParam(ge=0, description="0-based replay position."),
) -> ReplayRecordResponse:
    registry = _require_model(request)
    partition = load_training_partition(request.app.state.settings)
    if index >= partition.total or index < 0:
        raise AnalyticsArtifactError(
            f"Replay index {index} is outside the sequence of "
            f"{partition.total} training-partition records.",
            status_code=422,
            code="replay_index_out_of_range",
        )
    if isinstance(index, bool) or not math.isfinite(index):
        raise AnalyticsArtifactError(
            "Replay index must be a finite non-negative integer.",
            status_code=422,
            code="replay_index_out_of_range",
        )
    return ReplayRecordResponse(**replay_record(registry, partition, index))
