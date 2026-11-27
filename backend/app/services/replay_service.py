"""Simulated machine monitoring replay service (Stage 5 approved feature 2).

Purpose and honest scope
------------------------
This module powers the *explicitly simulated* monitoring demonstration. It
replays a documented, deterministic sequence of ACTUAL records taken from
the official AI4I 2020 dataset's TRAINING partition only:

- Sequence definition: training-partition rows in original file order, as
  fixed by the committed stratified split manifest
  (``artifacts/split_manifest.json`` ``train_indices``). Position ``i`` of
  the replay always maps to dataset row ``train_indices[i]`` (UDI =
  i-th index + 1), so the provenance of every replay step is checkable.
- HELD-OUT TEST RECORDS ARE NEVER SERVED: the replay sequence contains
  exactly the 8000 training rows and nothing else.
- No fabricated sensor values: every reading comes verbatim from the
  official dataset file, whose SHA-256 is re-verified against the split
  manifest before anything is served.
- The replay does NOT imply that the dataset is a verified chronological
  history of one physical machine. It is a row-by-row demonstration of
  what the trained pipeline would estimate for each record.
- Inference uses the SAME trained pipeline as POST /api/predict
  (``ml.predict.predict_record``) - no separate prediction algorithm, no
  persistence (nothing is written to the prediction history).
"""

from __future__ import annotations

import hashlib
import json
from functools import lru_cache
from typing import Any

from ml.data import load_raw_csv
from ml.features import RAW_FEATURE_COLUMNS

from backend.app.errors import AnalyticsArtifactError
from backend.app.services.model_lifecycle import ModelRegistry

REPLAY_SIMULATED_NOTE = (
    "SIMULATED DATA. This replay shows a documented sequence of actual "
    "records from the TRAINING partition of the official AI4I 2020 synthetic "
    "benchmark dataset, in original file order. It is NOT live sensor "
    "monitoring, NOT a chronological history of one physical machine, and "
    "NOT a forecast of future failures. Predictions come from the same "
    "trained pipeline as single assessments; nothing from this replay is "
    "persisted to the prediction history."
)

REPLAY_PROVENANCE_NOTE = (
    "Every replay step is a real record from the official dataset: the "
    "source row (UDI) identifies the exact row in data/raw/ai4i2020.csv. "
    "Held-out test-partition records are never served by this feature."
)

_RECORDED_LABEL_NOTE = (
    "recorded_machine_failure is the failure label stored in the official "
    "dataset for this historical record - it is shown for transparency only "
    "and is NOT a live sensor outcome."
)


def _sha256_file(path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


class TrainingPartition:
    """Immutable, checksum-verified snapshot of the training partition."""

    def __init__(self, dataset_path, manifest_path, artifacts_dir):
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        actual_sha = _sha256_file(dataset_path)
        if actual_sha != manifest.get("dataset_sha256"):
            raise AnalyticsArtifactError(
                "The dataset file does not match the checksum recorded in the "
                "approved split manifest; the simulated replay refuses to "
                "serve unverified data."
            )
        if manifest.get("covers_all_rows") is not True or manifest.get("overlap_rows") != 0:
            raise AnalyticsArtifactError(
                "The split manifest is not the approved disjoint stratified "
                "split; the simulated replay refuses to run."
            )

        frame = load_raw_csv(dataset_path)
        train_indices = [int(i) for i in manifest["train_indices"]]
        if max(train_indices) >= len(frame) or min(train_indices) < 0:
            raise AnalyticsArtifactError(
                "Split manifest indices are out of the dataset bounds."
            )

        # Keep only the approved six sensor columns + recorded label, in
        # training-partition file order. Rows are never modified.
        # NB: column names come from ml.features constants — the official
        # header contains bracketed units (e.g. "Tool wear [min]") and must
        # never be retyped by hand (terminals can mangle bracket sequences).
        _C_AIR, _C_PROC, _C_RPM, _C_TORQUE, _C_WEAR = RAW_FEATURE_COLUMNS[1:6]
        partition = frame.iloc[train_indices]
        self.records: list[dict[str, Any]] = []
        for position, (row_index, row) in enumerate(partition.iterrows()):
            self.records.append({
                "index": position,
                "source_row_udi": int(row["UDI"]),
                "inputs": {
                    "machine_type": str(row["Type"]),
                    "air_temperature": float(row[_C_AIR]),
                    "process_temperature": float(row[_C_PROC]),
                    "rotational_speed": float(row[_C_RPM]),
                    "torque": float(row[_C_TORQUE]),
                    "tool_wear": float(row[_C_WEAR]),
                },
                "recorded_machine_failure": int(row["Machine failure"]),
                "_dataset_row": int(row_index),
            })

        self.total = len(self.records)
        self.dataset_sha256 = actual_sha
        self.manifest_sha256 = manifest.get("indices_digest_sha256")
        self.train_indices = train_indices

    def at(self, index: int) -> dict[str, Any]:
        if index < 0 or index >= self.total:
            raise IndexError(index)
        return self.records[index]


@lru_cache(maxsize=2)
def _load_partition_cached(dataset_path_str: str, manifest_path_str: str) -> TrainingPartition:
    from pathlib import Path

    return TrainingPartition(Path(dataset_path_str), Path(manifest_path_str), None)


def load_training_partition(settings) -> TrainingPartition:
    """Load (once per process) the verified training partition for replay."""
    dataset_path = settings.artifacts_dir.parent / "data" / "raw" / "ai4i2020.csv"
    manifest_path = settings.artifacts_dir / "split_manifest.json"
    if not dataset_path.is_file() or not manifest_path.is_file():
        raise AnalyticsArtifactError(
            "The official dataset or split manifest is not available; the "
            "simulated monitoring replay cannot run without verified "
            "training-partition records."
        )
    try:
        return _load_partition_cached(str(dataset_path), str(manifest_path))
    except AnalyticsArtifactError:
        raise
    except Exception as exc:
        raise AnalyticsArtifactError(
            "The training partition could not be loaded for the simulated "
            "replay (see server logs); no simulated data is served."
        ) from exc


def replay_meta(registry: ModelRegistry, partition: TrainingPartition) -> dict[str, Any]:
    """Metadata for the simulated monitoring replay feature."""
    return {
        "simulated": True,
        "total_records": partition.total,
        "sequence": (
            "training-partition records in original dataset file order, "
            "as fixed by the committed stratified split manifest"
        ),
        "fields": [
            "machine_type", "air_temperature", "process_temperature",
            "rotational_speed", "torque", "tool_wear",
        ],
        "field_units": {
            "air_temperature": "kelvin [K]",
            "process_temperature": "kelvin [K]",
            "rotational_speed": "revolutions per minute [rpm]",
            "torque": "newton metres [Nm]",
            "tool_wear": "minutes [min]",
        },
        "model_version": registry.model_version,
        "dataset": {
            "name": "UCI AI4I 2020 Predictive Maintenance Dataset",
            "doi": "10.24432/C5HS5V",
            "sha256": partition.dataset_sha256,
        },
        "persisted": False,
        "scope_note": REPLAY_SIMULATED_NOTE,
        "provenance_note": REPLAY_PROVENANCE_NOTE,
        "recorded_label_note": _RECORDED_LABEL_NOTE,
    }


def replay_record(registry: ModelRegistry, partition: TrainingPartition, index: int) -> dict[str, Any]:
    """One replay step: actual record + live inference through the pipeline."""
    try:
        record = partition.at(index)
    except IndexError:
        raise IndexError(index) from None

    from ml.predict import predict_record

    outcome = predict_record(registry.pipeline, registry.metadata, record["inputs"])
    machine_failure = int(outcome["predicted_class"])

    return {
        "index": record["index"],
        "total_records": partition.total,
        "simulated": True,
        "persisted": False,
        "source": {
            "dataset_row_udi": record["source_row_udi"],
            "partition": "training",
            "scope_note": REPLAY_PROVENANCE_NOTE,
        },
        "inputs": record["inputs"],
        "recorded": {
            "machine_failure": record["recorded_machine_failure"],
            "note": _RECORDED_LABEL_NOTE,
        },
        "inference": {
            "machine_failure": machine_failure,
            "prediction_label": str(outcome["prediction"]),
            "failure_score": outcome.get("estimated_failure_score"),
            "risk_band": outcome.get("risk_band"),
            "warnings": list(outcome.get("input_warnings", [])),
            "model_version": registry.model_version,
        },
        "scope_note": REPLAY_SIMULATED_NOTE,
    }


# Raw feature column list kept for tests/documentation parity.
RAW_COLUMNS = RAW_FEATURE_COLUMNS
