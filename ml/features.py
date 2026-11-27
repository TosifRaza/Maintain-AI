"""Canonical feature definitions for MAINTAIN AI.

This module is the SINGLE source of truth for column names, the six-feature
allowlist and the leakage exclusions (SRS FR03; ML experiment plan "Data
contract" section). Every other module must import names from here instead of
retyping raw strings.

Why a centralized mapping is required
-------------------------------------
1. The official CSV header contains a column literally named
   "Tool wear [min]". When such names are printed in some terminals, the
   fragment "[m" is swallowed as a false-positive ANSI colour sequence, so
   copy-typing column names from console output is error-prone. Code must
   always reference the constants below.
2. The runtime API uses snake_case keys (machine_type, torque, ...). A single
   canonical map keeps the CSV world and the API world consistent.
3. The five failure-mode flags (TWF, HDF, PWF, OSF, RNF) and the identifiers
   (UDI, Product ID) are EXCLUDED from model inputs. Keeping the exclusion
   list beside the allowlist makes the leakage control auditable by tests.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Raw CSV header, in official file order (verified byte-level against the
# official UCI archive; see artifacts/dataset_manifest.json).
# ---------------------------------------------------------------------------
EXPECTED_CSV_HEADER: list[str] = [
    "UDI",
    "Product ID",
    "Type",
    "Air temperature [K]",
    "Process temperature [K]",
    "Rotational speed [rpm]",
    "Torque [Nm]",
    "Tool wear [min]",
    "Machine failure",
    "TWF",
    "HDF",
    "PWF",
    "OSF",
    "RNF",
]

# ---------------------------------------------------------------------------
# Strict six-feature allowlist (model inputs). Nothing else may enter the
# feature matrix. Order is significant: it defines the canonical feature order
# for preprocessing and metadata.
# ---------------------------------------------------------------------------
RAW_FEATURE_COLUMNS: list[str] = [
    "Type",
    "Air temperature [K]",
    "Process temperature [K]",
    "Rotational speed [rpm]",
    "Torque [Nm]",
    "Tool wear [min]",
]

# Canonical raw -> API key mapping (mirrors contracts/predict_request.schema.json
# and the feature dictionary in docs/03_ML_Experiment_Plan.md).
CANONICAL_FEATURE_MAP: dict[str, str] = {
    "Type": "machine_type",
    "Air temperature [K]": "air_temperature",
    "Process temperature [K]": "process_temperature",
    "Rotational speed [rpm]": "rotational_speed",
    "Torque [Nm]": "torque",
    "Tool wear [min]": "tool_wear",
}

API_FEATURE_NAMES: list[str] = [CANONICAL_FEATURE_MAP[c] for c in RAW_FEATURE_COLUMNS]

# Target variable (binary 0/1, positive class = 1 = failure).
TARGET_COLUMN: str = "Machine failure"
POSITIVE_CLASS: int = 1

# ---------------------------------------------------------------------------
# Leakage exclusions: never model inputs.
#   UDI / Product ID            : row identifier and product code (Product ID
#                                 additionally encodes Type in its first char,
#                                 so it would smuggle the categorical feature
#                                 back in as a near-unique string).
#   TWF/HDF/PWF/OSF/RNF         : five failure-mode flags. They are derived
#                                 from the failure process itself (target
#                                 leakage); they are also not measurable as
#                                 inputs at prediction time.
# ---------------------------------------------------------------------------
EXCLUDED_COLUMNS: list[str] = [
    "UDI",
    "Product ID",
    "TWF",
    "HDF",
    "PWF",
    "OSF",
    "RNF",
]

# Feature kind split used by the Stage 2 preprocessing pipeline.
CATEGORICAL_FEATURES: list[str] = ["Type"]
NUMERIC_FEATURES: list[str] = [
    "Air temperature [K]",
    "Process temperature [K]",
    "Rotational speed [rpm]",
    "Torque [Nm]",
    "Tool wear [min]",
]

# Machine type categories accepted at prediction time (docs/03: "do not accept
# unknown quality type").
MACHINE_TYPES: list[str] = ["L", "M", "H"]

# Official dataset identity (docs/data README; verified in Phase 0 audit).
DATASET_SHA256 = "dc6630cd9b1f0f853922fad78a1b6436570d3f1ec863f1dd5c4340ac56bc8a8e"
DATASET_ROWS = 10_000
DATASET_COLUMNS = 14


def validate_definitions() -> None:
    """Self-consistency checks on the constants above (import-time safety net)."""
    assert len(RAW_FEATURE_COLUMNS) == 6, "allowlist must contain exactly six features"
    assert len(set(RAW_FEATURE_COLUMNS)) == 6, "allowlist must not contain duplicates"
    assert set(CANONICAL_FEATURE_MAP) == set(RAW_FEATURE_COLUMNS)
    assert len(NUMERIC_FEATURES) == 5 and len(CATEGORICAL_FEATURES) == 1
    assert set(NUMERIC_FEATURES) | set(CATEGORICAL_FEATURES) == set(RAW_FEATURE_COLUMNS)
    overlap = set(EXCLUDED_COLUMNS) & set(RAW_FEATURE_COLUMNS)
    assert not overlap, f"leakage: excluded columns also in allowlist: {overlap}"
    assert TARGET_COLUMN in EXPECTED_CSV_HEADER
    assert set(EXCLUDED_COLUMNS) | set(RAW_FEATURE_COLUMNS) | {TARGET_COLUMN} == set(
        EXPECTED_CSV_HEADER
    ), "allowlist + exclusions + target must exactly tile the CSV header"


validate_definitions()
