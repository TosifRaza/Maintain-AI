"""Reusable prediction module for the serialized Stage 2 model.

Responsibilities (authorization section 13):
- Load the trusted local artifact via models/best_model_pointer.json and
  verify checksums BEFORE loading (never load model artifacts from untrusted
  external sources; the pointer and metadata checksums must match).
- Accept exactly the six canonical API keys from
  contracts/predict_request.schema.json (additionalProperties: false):
      machine_type, air_temperature, process_temperature,
      rotational_speed, torque, tool_wear
- Validate: missing fields, unexpected fields, non-numeric types, booleans,
  non-finite values, unknown machine type (docs/03 item 3: "do not accept
  unknown quality type").
- Warn (not error) when a numeric value falls outside the TRAINING range
  recorded in metadata.json (docs/06 T08: warning, no reliability guarantee).
- Return: Failure/No Failure (from pipeline.predict()), the model-estimated
  failure score (predict_proba column chosen via classes_), a heuristic risk
  band, the model version and the warning list. The class NEVER comes from
  the band (docs/03 item 8).

Honest terminology: the score is an "estimated failure score" / "model-
estimated failure probability" on the synthetic benchmark - not a guaranteed
real-world failure probability (uncalibrated).

CLI demonstration:
    python -m ml.predict demo
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from ml.data import REPO_ROOT
from ml.features import (
    API_FEATURE_NAMES,
    MACHINE_TYPES,
    RAW_FEATURE_COLUMNS,
)

POINTER_PATH = REPO_ROOT / "models" / "best_model_pointer.json"

API_TO_RAW = dict(zip(API_FEATURE_NAMES, RAW_FEATURE_COLUMNS))
RAW_TO_API = dict(zip(RAW_FEATURE_COLUMNS, API_FEATURE_NAMES))

BAND_LOW = 0.30
BAND_HIGH = 0.70


class PredictionError(ValueError):
    """Raised for any invalid prediction input (maps to HTTP 422 in Stage 3)."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


# ---------------------------------------------------------------------------
# Trusted artifact loading
# ---------------------------------------------------------------------------
def load_model(pointer_path: Path = POINTER_PATH, base_dir: Path | None = None):
    """Load (pipeline, metadata, pointer) from the repository's pointer file.

    Integrity chain: pointer checksum -> best_model.joblib bytes -> metadata
    versioned-artifact checksum. Any mismatch aborts before joblib.load.

    base_dir: root used to resolve the pointer's recorded artifact paths.
    Defaults to the repository root (the Stage 2 layout). Path entries that
    are already absolute are used as-is, so alternative model directories
    (Stage 3 MODEL_DIR / test fixtures) can supply their own absolute paths.
    """
    from ml.data import compute_sha256

    resolve_root = Path(base_dir) if base_dir is not None else REPO_ROOT

    if not pointer_path.exists():
        raise FileNotFoundError(
            f"{pointer_path} not found. Train the model first: python -m ml.train run"
        )
    pointer = json.loads(pointer_path.read_text())

    best_path = resolve_root / pointer["best_model_path"]
    if compute_sha256(best_path) != pointer["best_model_sha256"]:
        raise RuntimeError(
            "best_model.joblib checksum mismatch - refusing to load a tampered artifact."
        )
    meta_path = resolve_root / pointer["metadata_path"]
    metadata = json.loads(meta_path.read_text())
    versioned_path = resolve_root / pointer["versioned_artifact"]
    if compute_sha256(versioned_path) != pointer["versioned_artifact_sha256"]:
        raise RuntimeError("Versioned artifact checksum mismatch.")
    if metadata["model_version"] != pointer["model_version"]:
        raise RuntimeError("Pointer and metadata disagree on the model version.")

    pipeline = joblib.load(best_path)
    classes = list(pipeline.named_steps["classifier"].classes_)
    if classes != [0, 1]:
        raise RuntimeError(f"Unexpected classes_ ordering in the saved pipeline: {classes}")
    return pipeline, metadata, pointer


# ---------------------------------------------------------------------------
# Input validation
# ---------------------------------------------------------------------------
def _validate_numeric(key: str, raw_api_name: str, value) -> float:
    if isinstance(value, bool):
        raise PredictionError("invalid_type", f"{key} must be a number, not a boolean.")
    if not isinstance(value, (int, float, np.integer, np.floating)):
        raise PredictionError(
            "invalid_type",
            f"{key} must be a number, got {type(value).__name__} ({value!r}).",
        )
    num = float(value)
    if math.isnan(num) or math.isinf(num):
        raise PredictionError("non_finite", f"{key} must be a finite number, got {num!r}.")
    return num


def validate_input(record: dict, metadata: dict) -> dict:
    """Validate one prediction request; return canonical raw-name features.

    Raises PredictionError for any contract violation; collects (not raises)
    out-of-training-range warnings.
    """
    expected = set(API_FEATURE_NAMES)
    given = set(record.keys())
    missing = sorted(expected - given)
    if missing:
        raise PredictionError("missing_fields", f"Missing required field(s): {', '.join(missing)}")
    extra = sorted(given - expected)
    if extra:
        raise PredictionError(
            "unexpected_fields",
            f"Unexpected field(s): {', '.join(extra)} (the contract accepts exactly six fields)",
        )

    mt = record["machine_type"]
    if not isinstance(mt, str):
        raise PredictionError("invalid_type", "machine_type must be a string (L, M or H).")
    mt_norm = mt.strip().upper()
    if mt_norm not in MACHINE_TYPES:
        raise PredictionError(
            "unknown_category",
            f"machine_type must be one of {MACHINE_TYPES}, got {mt!r}.",
        )

    validated = {"Type": mt_norm}
    warnings: list[str] = []
    ranges = metadata.get("training_feature_ranges", {})
    for api_key in API_FEATURE_NAMES[1:]:
        num = _validate_numeric(api_key, api_key, record[api_key])
        raw_name = API_TO_RAW[api_key]
        validated[raw_name] = num
        rng = ranges.get(raw_name)
        if rng and (num < rng["min"] or num > rng["max"]):
            warnings.append(
                f"{api_key}={num:g} is outside the training range "
                f"[{rng['min']:g}, {rng['max']:g}] - prediction reliability is not "
                "guaranteed for out-of-distribution inputs."
            )
    return {"features": validated, "warnings": warnings}


def risk_band(score: float) -> str:
    """Heuristic display band (docs/03 item 8). Never used for the class."""
    if score < BAND_LOW:
        return "Low"
    if score < BAND_HIGH:
        return "Moderate"
    return "High"


# ---------------------------------------------------------------------------
# Prediction
# ---------------------------------------------------------------------------
def predict_record(pipeline, metadata: dict, record: dict) -> dict:
    """Validate, build the six-column frame and predict once."""
    validation = validate_input(record, metadata)
    features = validation["features"]
    warnings = validation["warnings"]

    X = pd.DataFrame([features], columns=RAW_FEATURE_COLUMNS)
    X["Type"] = X["Type"].astype(object)
    for col in RAW_FEATURE_COLUMNS[1:]:
        X[col] = X[col].astype(float)

    pred = int(pipeline.predict(X)[0])
    pos_idx = int(np.where(np.asarray(pipeline.named_steps["classifier"].classes_) == 1)[0][0])
    score = float(pipeline.predict_proba(X)[0, pos_idx])

    return {
        "prediction": "Failure" if pred == 1 else "No Failure",
        "predicted_class": pred,
        "estimated_failure_score": round(score, 6),
        "risk_band": risk_band(score),
        "risk_band_note": "heuristic display band; the class comes from predict(), not from the band",
        "model_version": metadata["model_version"],
        "positive_class_index": pos_idx,
        "input_warnings": warnings,
        "terminology_note": (
            "estimated failure score = model-estimated probability on the synthetic "
            "AI4I 2020 benchmark (uncalibrated); not a guaranteed real-world failure probability"
        ),
    }


# ---------------------------------------------------------------------------
# CLI demonstration (illustrative records, clearly labelled)
# ---------------------------------------------------------------------------
DEMO_RECORDS = [
    {
        "label": "Illustrative A - L-type machine, mid-range readings",
        "record": {
            "machine_type": "L", "air_temperature": 298.1, "process_temperature": 308.6,
            "rotational_speed": 1551.0, "torque": 42.8, "tool_wear": 0.0,
        },
    },
    {
        "label": "Illustrative B - high tool wear + high torque (EDA-risky pattern)",
        "record": {
            "machine_type": "L", "air_temperature": 299.4, "process_temperature": 309.8,
            "rotational_speed": 1380.0, "torque": 62.5, "tool_wear": 230.0,
        },
    },
    {
        "label": "Illustrative C - H-type machine, mild conditions",
        "record": {
            "machine_type": "H", "air_temperature": 296.5, "process_temperature": 306.4,
            "rotational_speed": 1720.0, "torque": 33.0, "tool_wear": 45.0,
        },
    },
    {
        "label": "Illustrative D - value OUTSIDE the training torque range (warning demo)",
        "record": {
            "machine_type": "M", "air_temperature": 298.0, "process_temperature": 308.0,
            "rotational_speed": 1500.0, "torque": 95.0, "tool_wear": 80.0,
        },
    },
]

INVALID_DEMO = [
    ("missing field", {"machine_type": "L", "air_temperature": 298.0, "process_temperature": 308.0,
                       "rotational_speed": 1500.0, "torque": 40.0}),
    ("unknown machine type", {"machine_type": "X", "air_temperature": 298.0, "process_temperature": 308.0,
                              "rotational_speed": 1500.0, "torque": 40.0, "tool_wear": 10.0}),
    ("non-finite torque", {"machine_type": "L", "air_temperature": 298.0, "process_temperature": 308.0,
                           "rotational_speed": 1500.0, "torque": float("nan"), "tool_wear": 10.0}),
    ("wrong type", {"machine_type": "L", "air_temperature": "hot", "process_temperature": 308.0,
                    "rotational_speed": 1500.0, "torque": 40.0, "tool_wear": 10.0}),
    ("extra field", {"machine_type": "L", "air_temperature": 298.0, "process_temperature": 308.0,
                     "rotational_speed": 1500.0, "torque": 40.0, "tool_wear": 10.0,
                     "tool_wear_minutes": 10.0}),
]


def demo() -> int:
    pipeline, metadata, _pointer = load_model()
    print(f"Loaded model {metadata['model_version']} "
          f"({metadata['selected_display_name']}) via trusted pointer + checksum verification.\n")

    print("== Illustrative prediction records (not real machines; no expected class is hardcoded) ==")
    for item in DEMO_RECORDS:
        result = predict_record(pipeline, metadata, item["record"])
        warn = f"  warnings: {result['input_warnings']}" if result["input_warnings"] else ""
        print(f"- {item['label']}")
        print(f"  -> {result['prediction']} | estimated failure score "
              f"{result['estimated_failure_score']:.4f} | band {result['risk_band']} (heuristic) "
              f"| model {result['model_version']}{warn}")

    print("\n== Invalid-input demonstration (each is rejected with a code) ==")
    for label, bad in INVALID_DEMO:
        try:
            predict_record(pipeline, metadata, bad)
            print(f"- {label}: UNEXPECTEDLY ACCEPTED (bug!)")
        except PredictionError as exc:
            # NB: printed as code=<...> on purpose - the bracket form [m... can be
            # mangled by terminals that strip "[m" as a false ANSI colour code.
            print(f"- {label}: rejected -> code={exc.code} | {exc}")
    return 0


def _cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Prediction module CLI.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("demo", help="run the labelled illustrative prediction demonstration")
    sub.add_parser(
        "predict",
        help="predict one record from six JSON values on the command line",
    )
    p = parser.add_argument("--json")
    args = parser.parse_args(argv)
    if args.command == "demo":
        return demo()
    if args.command == "predict":
        if not p:
            print("Usage: python -m ml.predict predict --json '{...six API fields...}'")
            return 2
        pipeline, metadata, _ = load_model()
        record = json.loads(p)
        print(json.dumps(predict_record(pipeline, metadata, record), indent=2))
        return 0
    return 2


if __name__ == "__main__":
    sys.exit(_cli())
