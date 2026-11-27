"""Model lifecycle management (Stage 3 authorization sections 3 and 6).

Responsibilities:

- Load the trained Stage 2 pipeline ONCE at application startup through the
  existing trusted loader (``ml.predict.load_model``: pointer checksum ->
  best_model.joblib bytes -> versioned artifact checksum -> metadata), with
  no retraining and no fallback to any other version.
- Validate artifact compatibility with the approved contract BEFORE serving:
  schema version, six canonical API keys, class ordering, positive class and
  pipeline interface (``predict``/``predict_proba`` present).
- Convert loader failures into the API's honest 503 states:
  missing/corrupt -> ``ModelUnavailableError``; schema mismatch ->
  ``ModelIncompatibleError``. The application still starts so /api/health
  can report the truth.

Checksums verify integrity against trusted metadata; they do NOT make
arbitrary joblib files safe. Only the repository's own pointer and artifacts
are ever loaded - never external or user-supplied files.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ml.features import API_FEATURE_NAMES
from ml.predict import load_model

from backend.app.errors import ModelIncompatibleError, ModelUnavailableError

logger = logging.getLogger("maintain_ai.model")

EXPECTED_SCHEMA_VERSION = 1
EXPECTED_CLASSES = [0, 1]


@dataclass(frozen=True)
class ModelRegistry:
    """The single, verified model instance used by the whole application."""

    pipeline: Any
    metadata: dict[str, Any]
    pointer: dict[str, Any]
    loaded_at_utc: str

    @property
    def model_version(self) -> str:
        return str(self.metadata["model_version"])

    @property
    def algorithm(self) -> str:
        return str(self.metadata["selected_algorithm"])

    @property
    def display_name(self) -> str:
        return str(self.metadata.get("selected_display_name", self.algorithm))


def _validate_compatibility(metadata: dict[str, Any]) -> None:
    """Fail closed if the artifact does not match the approved contract."""
    problems: list[str] = []
    if metadata.get("schema_version") != EXPECTED_SCHEMA_VERSION:
        problems.append(
            f"schema_version {metadata.get('schema_version')!r} != {EXPECTED_SCHEMA_VERSION}"
        )
    feature_schema = metadata.get("feature_schema") or {}
    if feature_schema.get("api_keys") != API_FEATURE_NAMES:
        problems.append("feature_schema.api_keys does not match the six canonical API keys")
    ordering = metadata.get("class_ordering") or {}
    if ordering.get("classes_") != EXPECTED_CLASSES:
        problems.append(f"class_ordering.classes_ {ordering.get('classes_')!r} != [0, 1]")
    if ordering.get("positive_class_index") != 1:
        problems.append("class_ordering.positive_class_index != 1")
    if not metadata.get("selected_algorithm"):
        problems.append("selected_algorithm missing")
    if problems:
        raise ModelIncompatibleError(
            "Model artifact is incompatible with the approved API contract: "
            + "; ".join(problems)
            + ".",
            code="model_incompatible",
        )


def _validate_pipeline_interface(pipeline: Any) -> None:
    steps = getattr(pipeline, "named_steps", None)
    classifier = steps.get("classifier") if isinstance(steps, dict) else None
    if classifier is None:
        raise ModelIncompatibleError(
            "Serialized pipeline has no 'classifier' step; incompatible with "
            "the approved artifact format.",
            code="model_incompatible",
        )
    for method in ("predict", "predict_proba"):
        if not hasattr(classifier, method):
            raise ModelIncompatibleError(
                f"Serialized classifier lacks {method}(); incompatible artifact.",
                code="model_incompatible",
            )


def load_registry(model_dir: Path) -> ModelRegistry:
    """Load and validate the active model; raises the API-mapped errors.

    Pointer path-resolution semantics (kept compatible with Stage 2):

    - Default repository layout (MODEL_DIR == <repo>/models): the pointer's
      recorded artifact paths are repository-relative, exactly as Stage 2
      wrote them, and resolve against the repository root.
    - Any other MODEL_DIR: recorded paths resolve against that directory
      (an external model directory owns its own pointer entries); absolute
      paths are always used as-is.
    """
    from ml.data import REPO_ROOT as ML_REPO_ROOT

    model_dir = Path(model_dir)
    pointer_path = model_dir / "best_model_pointer.json"
    default_layout = model_dir == ML_REPO_ROOT / "models"
    resolve_base = None if default_layout else model_dir
    try:
        pipeline, metadata, pointer = load_model(pointer_path, base_dir=resolve_base)
    except FileNotFoundError as exc:
        raise ModelUnavailableError(
            "Trusted model pointer not found in the configured model directory. "
            "Prediction service is unavailable until a trained artifact is "
            "registered (no automatic retraining)."
        ) from exc
    except (RuntimeError, ValueError, KeyError, json.JSONDecodeError) as exc:
        # Checksum mismatch, pointer/metadata disagreement, malformed JSON.
        raise ModelUnavailableError(
            "Model artifact failed integrity verification and was not loaded. "
            "Only checksum-verified trusted artifacts are accepted."
        ) from exc
    except OSError as exc:
        raise ModelUnavailableError(
            "Model artifact could not be read from the configured directory."
        ) from exc

    try:
        _validate_compatibility(metadata)
        _validate_pipeline_interface(pipeline)
    except KeyError as exc:
        raise ModelIncompatibleError(
            "Model metadata is missing required fields for contract validation."
        ) from exc

    registry = ModelRegistry(
        pipeline=pipeline,
        metadata=metadata,
        pointer=pointer,
        loaded_at_utc=datetime.now(timezone.utc).isoformat(timespec="microseconds"),
    )
    logger.info(
        "Active model loaded: %s (%s), checksum-verified at startup.",
        registry.model_version,
        registry.display_name,
    )
    return registry


def register_active_model_version(registry: ModelRegistry) -> dict[str, Any]:
    """Fields needed to insert the active version into ``model_versions``."""
    trained_at = registry.metadata.get("training_timestamp_utc")
    dataset_sha = (registry.metadata.get("dataset") or {}).get("sha256")
    if not trained_at or not dataset_sha:
        raise ModelIncompatibleError(
            "Model metadata lacks training timestamp or dataset checksum; "
            "model version registration refused."
        )
    return {
        "version": registry.model_version,
        "algorithm": registry.algorithm,
        "dataset_sha256": dataset_sha,
        "trained_at": trained_at,
        "metadata_path": str(registry.pointer.get("metadata_path", "")),
    }
