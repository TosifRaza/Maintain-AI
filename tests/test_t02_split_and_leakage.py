"""T02 — feature allowlist, split overlap, split determinism (FR03-FR04).

Also cross-checks the committed split manifest against a live recomputation,
so a stale or hand-edited manifest cannot pass.
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ml.data import build_feature_matrix, load_raw_csv, make_stratified_split
from ml.features import (
    DATASET_SHA256,
    EXCLUDED_COLUMNS,
    RAW_FEATURE_COLUMNS,
    TARGET_COLUMN,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = REPO_ROOT / "data" / "raw" / "ai4i2020.csv"
SPLIT_MANIFEST_PATH = REPO_ROOT / "artifacts" / "split_manifest.json"
SUMMARY_PATH = REPO_ROOT / "artifacts" / "data_summary.json"


@pytest.fixture(scope="module")
def df() -> pd.DataFrame:
    return load_raw_csv(DATA_PATH)


def test_allowlist_contains_exactly_six_features() -> None:
    assert len(RAW_FEATURE_COLUMNS) == 6


def test_excluded_columns_never_overlap_allowlist() -> None:
    assert not set(EXCLUDED_COLUMNS) & set(RAW_FEATURE_COLUMNS)


def test_allowlist_and_exclusions_tile_the_header(df: pd.DataFrame) -> None:
    all_columns = set(df.columns)
    covered = set(RAW_FEATURE_COLUMNS) | set(EXCLUDED_COLUMNS) | {TARGET_COLUMN}
    assert covered == all_columns, "feature definitions must exactly tile the CSV header"


def test_feature_matrix_has_only_allowlisted_columns(df: pd.DataFrame) -> None:
    X = build_feature_matrix(df)
    assert list(X.columns) == RAW_FEATURE_COLUMNS
    for excluded in EXCLUDED_COLUMNS:
        assert excluded not in X.columns


def test_feature_matrix_shape(df: pd.DataFrame) -> None:
    X = build_feature_matrix(df)
    assert X.shape == (10_000, 6)


@pytest.fixture(scope="module")
def split(df: pd.DataFrame) -> dict:
    return make_stratified_split(df, test_size=0.20, random_state=42, dataset_sha256=DATASET_SHA256)


def test_split_row_counts(split: dict) -> None:
    assert split["train_rows"] == 8000
    assert split["test_rows"] == 2000


def test_split_class_counts_stratified(split: dict) -> None:
    assert split["train_class_counts"] == {"0": 7729, "1": 271}
    assert split["test_class_counts"] == {"0": 1932, "1": 68}
    assert split["train_failure_rate"] == pytest.approx(0.0339, abs=1e-4)
    assert split["test_failure_rate"] == pytest.approx(0.0340, abs=1e-4)


def test_partitions_do_not_overlap(split: dict) -> None:
    assert split["overlap_rows"] == 0
    train, test = set(split["train_indices"]), set(split["test_indices"])
    assert len(train & test) == 0


def test_partitions_cover_every_row_exactly_once(split: dict) -> None:
    assert split["covers_all_rows"] is True
    combined = sorted(split["train_indices"] + split["test_indices"])
    assert combined == list(range(10_000))


def test_split_is_deterministic(df: pd.DataFrame, split: dict) -> None:
    again = make_stratified_split(df, test_size=0.20, random_state=42, dataset_sha256=DATASET_SHA256)
    assert again["train_indices"] == split["train_indices"]
    assert again["test_indices"] == split["test_indices"]
    assert again["indices_digest_sha256"] == split["indices_digest_sha256"]


def test_split_manifest_matches_recomputation(df: pd.DataFrame, split: dict) -> None:
    assert SPLIT_MANIFEST_PATH.exists(), "run `python -m ml.data split` first"
    manifest = json.loads(SPLIT_MANIFEST_PATH.read_text())
    assert manifest["random_state"] == 42
    assert manifest["dataset_sha256"] == DATASET_SHA256
    assert manifest["train_indices"] == split["train_indices"]
    assert manifest["test_indices"] == split["test_indices"]
    assert manifest["indices_digest_sha256"] == split["indices_digest_sha256"]


def test_split_indices_are_valid_positions(df: pd.DataFrame, split: dict) -> None:
    n = len(df)
    assert max(split["train_indices"]) < n
    assert max(split["test_indices"]) < n
    assert min(split["train_indices"]) >= 0 and min(split["test_indices"]) >= 0
    assert len(set(split["train_indices"])) == 8000
    assert len(set(split["test_indices"])) == 2000


def test_summary_training_stats_match_recomputation(df: pd.DataFrame, split: dict) -> None:
    """Anti-fabrication guard: the committed data_summary.json must contain
    statistics that a fresh recomputation on the training partition reproduces."""
    assert SUMMARY_PATH.exists(), "run `python -m ml.eda build` first"
    summary = json.loads(SUMMARY_PATH.read_text())
    train_df = df.iloc[split["train_indices"]]
    tp = summary["training_partition"]

    assert tp["rows"] == 8000
    assert tp["failures"] == int(train_df[TARGET_COLUMN].sum())

    torque_mean = round(float(train_df["Torque [Nm]"].mean()), 4)
    assert tp["descriptive_stats"]["Torque [Nm]"]["mean"] == torque_mean

    r = float(np.corrcoef(train_df["Rotational speed [rpm]"], train_df["Torque [Nm]"])[0, 1])
    assert tp["torque_vs_speed_pearson_r"] == pytest.approx(r, abs=1e-6)

    rate_l = float(train_df.loc[train_df["Type"] == "L", TARGET_COLUMN].mean())
    assert tp["failure_rate_by_type"]["L"]["rate"] == pytest.approx(round(rate_l, 6), abs=1e-6)


def test_no_test_partition_statistics_in_summary(df: pd.DataFrame, split: dict) -> None:
    """The summary must not contain descriptive statistics of the test partition."""
    summary = json.loads(SUMMARY_PATH.read_text())
    blob = json.dumps(summary["training_partition"])
    test_df = df.iloc[split["test_indices"]]
    test_torque_mean = round(float(test_df["Torque [Nm]"].mean()), 4)
    train_torque_mean = round(float(df.iloc[split["train_indices"]]["Torque [Nm]"].mean()), 4)
    # They differ, so if the test mean appears anywhere in the training section
    # the isolation discipline was violated.
    assert str(test_torque_mean) not in blob or test_torque_mean == train_torque_mean
