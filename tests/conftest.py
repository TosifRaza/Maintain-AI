"""Shared fixtures for MAINTAIN AI Stage 2 acceptance tests.

Partition discipline (docs/03; authorization section 15):
- Routine model tests use TRAINING-derived data only. The held-out test
  partition's FEATURES are never loaded by any fixture here.
- The split manifest indices may be read for ISOLATION ASSERTIONS (proving
  fold/fixture indices are disjoint from test indices) - counting/bookkeeping
  use only, as clarified in the Stage 2 authorization (section 2).
- The full-run artifacts under artifacts/stage2/ are treated as
  training-derived evidence: recomputation checks against them use the
  training partition or the OOF prediction file, never test features.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

# Headless matplotlib BEFORE importing ml.* (charts module imports pyplot).
os.environ.setdefault("MPLBACKEND", "Agg")

import numpy as np
import pytest
from sklearn.model_selection import train_test_split

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from ml.data import load_raw_csv  # noqa: E402
from ml.features import RAW_FEATURE_COLUMNS, TARGET_COLUMN  # noqa: E402

STAGE2_ARTIFACTS = REPO_ROOT / "artifacts" / "stage2"
SPLIT_MANIFEST_PATH = REPO_ROOT / "artifacts" / "split_manifest.json"


def _skip_if_no_dataset() -> None:
    if not (REPO_ROOT / "data" / "raw" / "ai4i2020.csv").exists():
        pytest.skip(
            "Official dataset not present (data/raw/ai4i2020.csv). Obtain it per "
            "data/README.md and verify its SHA-256 before running model tests."
        )


@pytest.fixture(scope="session")
def split_manifest() -> dict:
    if not SPLIT_MANIFEST_PATH.exists():
        pytest.skip("artifacts/split_manifest.json missing - run Stage 1 first.")
    return json.loads(SPLIT_MANIFEST_PATH.read_text())


@pytest.fixture(scope="session")
def full_df():
    _skip_if_no_dataset()
    return load_raw_csv()


@pytest.fixture(scope="session")
def train_frame(full_df, split_manifest):
    """The complete locked TRAINING partition (8,000 rows)."""
    train_idx = np.asarray(split_manifest["train_indices"], dtype=int)
    return full_df.iloc[train_idx].reset_index(drop=True)


@pytest.fixture(scope="session")
def small_train(train_frame):
    """Fast, stratified TRAINING-derived subsample for routine model tests.

    800 rows (~27 failures), deterministic seed. Asserted to be a subset of
    the training partition by construction (it is drawn from train_frame).
    """
    X = train_frame[RAW_FEATURE_COLUMNS]
    y = train_frame[TARGET_COLUMN].astype(int)
    idx, _ = train_test_split(
        np.arange(len(train_frame)), train_size=800, stratify=y, random_state=7
    )
    return train_frame.iloc[idx].reset_index(drop=True)


@pytest.fixture(scope="session")
def small_Xy(small_train):
    return (
        small_train[RAW_FEATURE_COLUMNS],
        small_train[TARGET_COLUMN].astype(int),
    )


@pytest.fixture(scope="session")
def stage2_artifacts() -> dict:
    """Load the committed Stage 2 artifact JSONs (skip tests if absent)."""
    names = [
        "baseline_metrics.json",
        "tuned_metrics.json",
        "model_selection_record.json",
        "test_metrics.json",
        "feature_importance.json",
    ]
    paths = {n: STAGE2_ARTIFACTS / n for n in names}
    missing = [str(p) for p in paths.values() if not p.exists()]
    if missing:
        pytest.skip(f"Stage 2 artifacts missing (run `python -m ml.train run` and "
                    f"`python -m ml.evaluate run` first): {missing}")
    return {n: json.loads(paths[n].read_text()) for n in names}


@pytest.fixture(scope="session")
def pointer_metadata():
    pointer_path = REPO_ROOT / "models" / "best_model_pointer.json"
    if not pointer_path.exists():
        pytest.skip("models/best_model_pointer.json missing - run `python -m ml.train run` first.")
    pointer = json.loads(pointer_path.read_text())
    metadata = json.loads((REPO_ROOT / pointer["metadata_path"]).read_text())
    return pointer, metadata
