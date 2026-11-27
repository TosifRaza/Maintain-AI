"""Shared fixtures for the Stage 3 backend acceptance tests (T05-T08, T10).

Partition and artifact discipline (mirror of tests/conftest.py rules):

- Routine backend tests NEVER load held-out test features. Prediction
  fixtures are dedicated illustrative records (in-range / out-of-range),
  clearly labelled, with no expected class hardcoded anywhere.
- The real trained model is loaded only through the trusted pointer and
  checksum chain; corrupted/missing/incompatible variants are built in
  temporary directories for T07 without touching repository files.
- Every test uses an ISOLATED temporary SQLite database (function-scoped
  tmp_path); analytics endpoints read the committed Stage 1/2 artifacts as
  read-only evidence.

The app fixture runs the real lifespan (model load + DB init + version
registration) via the TestClient context manager, exactly like production.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

os.environ.setdefault("MPLBACKEND", "Agg")

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from backend.app.config import Settings  # noqa: E402
from backend.app.main import create_app  # noqa: E402

DEFAULT_MODEL_DIR = REPO_ROOT / "models"
DEFAULT_ARTIFACTS_DIR = REPO_ROOT / "artifacts"

APPROVED_MODEL_VERSION = "v1.0.0-20261127-decision_tree-2adf8c63"

# ---------------------------------------------------------------------------
# Dedicated illustrative prediction fixtures (NOT real machines; no expected
# class is hardcoded - see Stage 2 report section 12 for the same convention).
# ---------------------------------------------------------------------------
IN_RANGE_RECORD = {
    "machine_type": "L",
    "air_temperature": 298.1,
    "process_temperature": 308.6,
    "rotational_speed": 1551,
    "torque": 42.8,
    "tool_wear": 0,
}

# 'high-load' pattern at the risky end of the training ranges (still in range).
RISKY_IN_RANGE_RECORD = {
    "machine_type": "L",
    "air_temperature": 299.4,
    "process_temperature": 309.8,
    "rotational_speed": 1380,
    "torque": 62.5,
    "tool_wear": 230,
}

# Torque 95.0 is OUTSIDE the recorded training range [3.8, 76.6].
OUT_OF_RANGE_RECORD = {
    "machine_type": "M",
    "air_temperature": 298.0,
    "process_temperature": 308.0,
    "rotational_speed": 1500,
    "torque": 95.0,
    "tool_wear": 80,
}

# Every numeric value exactly at a recorded training-range boundary.
BOUNDARY_RECORD = {
    "machine_type": "H",
    "air_temperature": 295.3,      # training min
    "process_temperature": 313.8,  # training max
    "rotational_speed": 2886,      # training max
    "torque": 76.6,                # training max
    "tool_wear": 0.0,              # training min
}

# Boundary risk-band scores (docs/03 item 8; authorization section 13).
BAND_BOUNDARY_SCORES = [
    (0.0, "Low"),
    (0.2999999, "Low"),
    (0.30, "Moderate"),
    (0.4999, "Moderate"),
    (0.6999999, "Moderate"),
    (0.70, "High"),
    (1.0, "High"),
]


def make_settings(tmp_path: Path, **overrides) -> Settings:
    """Settings pointing DB (and optionally other dirs) at temp locations."""
    env = {"DB_PATH": str(tmp_path / "test.db")}
    for key, value in overrides.items():
        env[key] = str(value)
    return Settings.from_env(env=env, repo_root=REPO_ROOT)


@pytest.fixture()
def settings(tmp_path):
    """Default test settings: temp DB, real model dir, real artifacts dir."""
    return make_settings(tmp_path)


@pytest.fixture()
def app(settings):
    """FastAPI app whose lifespan has run (model loaded, DB initialized)."""
    application = create_app(settings)
    with TestClient(application) as test_client:
        yield application, test_client


@pytest.fixture()
def client(app):
    """Just the TestClient (lifespan already run)."""
    _application, test_client = app
    return test_client


# ---------------------------------------------------------------------------
# T07 fixtures: broken model directories built in tmp (repository untouched)
# ---------------------------------------------------------------------------
def _copy_models_with_absolute_pointer(target: Path) -> Path:
    """Copy the active model into tmp; pointer uses absolute paths."""
    pointer = json.loads((DEFAULT_MODEL_DIR / "best_model_pointer.json").read_text())
    meta_rel = pointer["metadata_path"]
    target.mkdir(parents=True, exist_ok=True)
    shutil.copy(REPO_ROOT / pointer["versioned_artifact"], target / "model.joblib")
    shutil.copy(DEFAULT_MODEL_DIR / "best_model.joblib", target / "best_model.joblib")
    new_pointer = {
        "artifact": "best_model_pointer",
        "model_version": pointer["model_version"],
        "versioned_artifact": str(target / "model.joblib"),
        "versioned_artifact_sha256": pointer["versioned_artifact_sha256"],
        "best_model_path": str(target / "best_model.joblib"),
        "best_model_sha256": pointer["best_model_sha256"],
        "metadata_path": str(target / "metadata.json"),
        "selected_algorithm": pointer["selected_algorithm"],
        "created_at_utc": pointer["created_at_utc"],
        "note": "test fixture copy",
    }
    metadata = json.loads((REPO_ROOT / meta_rel).read_text())
    (target / "metadata.json").write_text(json.dumps(metadata, indent=2))
    (target / "best_model_pointer.json").write_text(json.dumps(new_pointer, indent=2))
    return target


@pytest.fixture()
def corrupt_model_dir(tmp_path):
    """Model dir whose best_model.joblib bytes fail the pointer checksum."""
    target = _copy_models_with_absolute_pointer(tmp_path / "corrupt_models")
    joblib_path = target / "best_model.joblib"
    joblib_path.write_bytes(joblib_path.read_bytes() + b"\x00tampered")
    return target


@pytest.fixture()
def missing_model_dir(tmp_path):
    """Empty model directory: the trusted pointer does not exist."""
    target = tmp_path / "empty_models"
    target.mkdir()
    return target


@pytest.fixture()
def incompatible_model_dir(tmp_path):
    """Metadata whose feature schema disagrees with the six API keys."""
    target = _copy_models_with_absolute_pointer(tmp_path / "incompatible_models")
    metadata = json.loads((target / "metadata.json").read_text())
    metadata["feature_schema"]["api_keys"] = ["type", "temp1", "temp2", "rpm", "tau", "wear"]
    (target / "metadata.json").write_text(json.dumps(metadata, indent=2))
    return target
