"""T01 — raw dataset schema/hash, missing and duplicate checks (FR01-FR02).

Expected values asserted here were established in the Phase 0 audit by
byte-verification and parsing of the OFFICIAL UCI archive file, and are
re-derivable at any time via `python -m ml.data validate`. They are dataset
integrity constants (like a checksum), not fabricated results.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import pytest

from ml.data import (
    compute_sha256,
    inspect_file_encoding,
    load_raw_csv,
    validate_dataset,
)
from ml.features import DATASET_SHA256, EXPECTED_CSV_HEADER, RAW_FEATURE_COLUMNS

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = REPO_ROOT / "data" / "raw" / "ai4i2020.csv"
MANIFEST_PATH = REPO_ROOT / "artifacts" / "dataset_manifest.json"


@pytest.fixture(scope="module")
def df() -> pd.DataFrame:
    return load_raw_csv(DATA_PATH)


@pytest.fixture(scope="module")
def validation(df: pd.DataFrame) -> dict:
    return validate_dataset(df)


def test_official_file_exists() -> None:
    assert DATA_PATH.exists(), (
        f"Official dataset missing at {DATA_PATH}. Obtain it per data/README.md "
        "(official UCI source only) and verify its SHA-256."
    )


def test_sha256_matches_official_archive() -> None:
    assert compute_sha256(DATA_PATH) == DATASET_SHA256


def test_shape_is_10000_by_14(df: pd.DataFrame) -> None:
    assert df.shape == (10_000, 14)


def test_column_names_and_order_exact(df: pd.DataFrame) -> None:
    assert list(df.columns) == EXPECTED_CSV_HEADER


def test_dtypes(df: pd.DataFrame) -> None:
    assert df["UDI"].dtype.kind == "i"
    assert df["Product ID"].dtype == object
    assert df["Type"].dtype == object
    for col in [
        "Air temperature [K]", "Process temperature [K]", "Torque [Nm]",
    ]:
        assert df[col].dtype.kind == "f", col
    for col in [
        "Rotational speed [rpm]", "Tool wear [min]", "Machine failure",
        "TWF", "HDF", "PWF", "OSF", "RNF",
    ]:
        assert df[col].dtype.kind == "i", col


def test_no_missing_values(validation: dict) -> None:
    assert validation["missing_values_total"] == 0


def test_no_exact_duplicate_rows(validation: dict) -> None:
    assert validation["exact_duplicate_rows"] == 0


def test_no_duplicate_feature_vectors(validation: dict) -> None:
    # Evidence for the docs/03 group-split contingency decision.
    assert validation["duplicate_feature_vector_rows"] == 0
    assert validation["distinct_duplicated_feature_vectors"] == 0


def test_target_class_counts(validation: dict) -> None:
    assert validation["target_counts"] == {"0": 9661, "1": 339}
    assert validation["target_failure_rate"] == pytest.approx(0.0339, abs=1e-6)


def test_machine_type_counts(validation: dict) -> None:
    assert validation["machine_type_counts"] == {"L": 6000, "M": 2997, "H": 1003}


def test_known_label_anomalies_documented(validation: dict) -> None:
    anomalies = validation["label_anomalies"]
    assert anomalies["flag_set_but_no_failure"] == 18
    assert anomalies["flag_set_but_no_failure_by_flag"] == {
        "TWF": 0, "HDF": 0, "PWF": 0, "OSF": 0, "RNF": 18,
    }
    assert anomalies["failure_but_no_flag_set"] == 9
    assert anomalies["total_anomalous_rows"] == 27


def test_file_encoding_official_traits() -> None:
    info = inspect_file_encoding(DATA_PATH)
    assert info["has_utf8_bom"] is True
    assert info["crlf_line_count"] == 10_001  # header + 10,000 data rows
    assert info["lone_lf_count"] == 0
    assert info["size_bytes"] == 522_048


def test_udi_sequential(validation: dict) -> None:
    assert validation["udi_is_sequential_1_to_n"] is True


def test_numeric_ranges_plausible(validation: dict) -> None:
    ranges = validation["numeric_ranges"]
    assert ranges["Air temperature [K]"]["min"] == pytest.approx(295.3)
    assert ranges["Air temperature [K]"]["max"] == pytest.approx(304.5)
    assert ranges["Process temperature [K]"]["min"] == pytest.approx(305.7)
    assert ranges["Process temperature [K]"]["max"] == pytest.approx(313.8)
    assert ranges["Rotational speed [rpm]"]["min"] == 1168
    assert ranges["Rotational speed [rpm]"]["max"] == 2886
    assert ranges["Torque [Nm]"]["min"] == pytest.approx(3.8)
    assert ranges["Torque [Nm]"]["max"] == pytest.approx(76.6)
    assert ranges["Tool wear [min]"]["min"] == 0
    assert ranges["Tool wear [min]"]["max"] == 253


def test_schema_drift_is_rejected(tmp_path: Path) -> None:
    mutated = tmp_path / "drifted.csv"
    text = DATA_PATH.read_text(encoding="utf-8-sig")
    mutated.write_text(text.replace("Torque [Nm]", "Torque"), encoding="utf-8")
    with pytest.raises(ValueError, match="Schema drift"):
        load_raw_csv(mutated)


def test_dataset_manifest_is_consistent(validation: dict) -> None:
    # The committed manifest must contain the same real statistics, guarding
    # against hand-edited or stale artifacts (no fabricated outputs).
    assert MANIFEST_PATH.exists(), "run `python -m ml.data validate` first"
    manifest = json.loads(MANIFEST_PATH.read_text())
    assert manifest["dataset"]["sha256"] == DATASET_SHA256
    assert manifest["dataset"]["sha256_matches_official"] is True
    assert manifest["dataset"]["license"] == "CC BY 4.0"
    assert manifest["validation"]["target_counts"] == validation["target_counts"]
    assert manifest["validation"]["machine_type_counts"] == validation["machine_type_counts"]
    assert manifest["validation"]["label_anomalies"]["total_anomalous_rows"] == 27
