"""Dataset loading, validation and stratified splitting for MAINTAIN AI (Stage 1).

Design rules enforced here (AGENTS.md; docs/03_ML_Experiment_Plan.md):
- Official UCI AI4I 2020 CSV only; schema drift is rejected, never guessed around.
- Raw rows are preserved: this module never deletes, relabels or "fixes" records.
- Feature access goes through build_feature_matrix(), which can only ever return
  the six allowlisted columns (ml/features.py).
- The stratified split is fully deterministic (random_state=42) and its manifest
  records indices so the test partition can be proven untouched later.

CLI:
    python -m ml.data validate [--data PATH] [--out PATH]
"""

from __future__ import annotations

import argparse
import hashlib
import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn

from ml.features import (
    DATASET_SHA256,
    EXCLUDED_COLUMNS,
    EXPECTED_CSV_HEADER,
    POSITIVE_CLASS,
    RAW_FEATURE_COLUMNS,
    TARGET_COLUMN,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA_PATH = REPO_ROOT / "data" / "raw" / "ai4i2020.csv"
DEFAULT_MANIFEST_PATH = REPO_ROOT / "artifacts" / "dataset_manifest.json"


# ---------------------------------------------------------------------------
# File-level helpers
# ---------------------------------------------------------------------------
def compute_sha256(path: Path) -> str:
    """SHA-256 of the exact file bytes (used for provenance, not analysis)."""
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def inspect_file_encoding(path: Path) -> dict:
    """Detect BOM and line-ending style of the raw file (no parsing)."""
    raw = path.read_bytes()
    has_bom = raw.startswith(b"\xef\xbb\xbf")
    crlf = raw.count(b"\r\n")
    lone_lf = raw.count(b"\n") - crlf
    return {
        "size_bytes": len(raw),
        "has_utf8_bom": has_bom,
        "crlf_line_count": crlf,
        "lone_lf_count": lone_lf,
        "read_encoding": "utf-8-sig" if has_bom else "utf-8",
    }


# ---------------------------------------------------------------------------
# Loading with strict schema assertion
# ---------------------------------------------------------------------------
def load_raw_csv(path: Path | str = DEFAULT_DATA_PATH) -> pd.DataFrame:
    """Load the official CSV with schema-drift rejection.

    - encoding='utf-8-sig' transparently strips the UTF-8 BOM present in the
      official file.
    - The header must equal EXPECTED_CSV_HEADER exactly (names AND order);
      any drift raises instead of being silently tolerated.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(
            f"Official dataset not found at {path}. Obtain it per data/README.md "
            "(official UCI source only) and verify its SHA-256."
        )
    df = pd.read_csv(path, encoding="utf-8-sig")
    observed = list(df.columns)
    if observed != EXPECTED_CSV_HEADER:
        raise ValueError(
            "Schema drift rejected: observed columns differ from the official "
            f"header.\nExpected: {EXPECTED_CSV_HEADER}\nObserved: {observed}"
        )
    return df


# ---------------------------------------------------------------------------
# Validation (full-dataset integrity checks — allowed on the whole CSV)
# ---------------------------------------------------------------------------
def validate_dataset(df: pd.DataFrame) -> dict:
    """Full-dataset integrity report.

    Scope note (docs/03): schema/integrity checks may run on the complete CSV;
    feature-target analysis is confined to the training partition elsewhere.
    """
    flags = ["TWF", "HDF", "PWF", "OSF", "RNF"]

    # Exact duplicate records (all 14 columns identical).
    exact_dupes = int(df.duplicated(keep=False).sum())

    # Duplicate six-feature vectors (same input measured more than once).
    feat_dupe_mask = df.duplicated(subset=RAW_FEATURE_COLUMNS, keep=False)
    duplicate_feature_vector_rows = int(feat_dupe_mask.sum())
    distinct_duplicated_vectors = int(df.loc[feat_dupe_mask].groupby(RAW_FEATURE_COLUMNS).ngroups)

    # Label consistency between Machine failure and the five mode flags.
    any_flag = df[flags].sum(axis=1) > 0
    flag_but_no_failure = int((any_flag & (df[TARGET_COLUMN] == 0)).sum())
    failure_but_no_flag = int(((~any_flag) & (df[TARGET_COLUMN] == POSITIVE_CLASS)).sum())

    per_flag_no_failure = {}
    for f in flags:
        per_flag_no_failure[f] = int(((df[f] == 1) & (df[TARGET_COLUMN] == 0)).sum())

    target_counts = {
        "0": int((df[TARGET_COLUMN] == 0).sum()),
        "1": int((df[TARGET_COLUMN] == POSITIVE_CLASS).sum()),
    }
    numeric = df.select_dtypes(include=[np.number])
    numeric_ranges = {
        col: {
            "min": float(numeric[col].min()),
            "max": float(numeric[col].max()),
            "dtype": str(numeric[col].dtype),
        }
        for col in numeric.columns
    }
    type_counts = {k: int(v) for k, v in df["Type"].value_counts().items()}

    udi_ok = bool((df["UDI"].values == np.arange(1, len(df) + 1)).all())

    return {
        "shape": {"rows": int(df.shape[0]), "columns": int(df.shape[1])},
        "columns": list(df.columns),
        "dtypes": {c: str(t) for c, t in df.dtypes.items()},
        "missing_values_per_column": {c: int(v) for c, v in df.isna().sum().items()},
        "missing_values_total": int(df.isna().sum().sum()),
        "exact_duplicate_rows": exact_dupes,
        "duplicate_feature_vector_rows": duplicate_feature_vector_rows,
        "distinct_duplicated_feature_vectors": distinct_duplicated_vectors,
        "label_anomalies": {
            "flag_set_but_no_failure": flag_but_no_failure,
            "flag_set_but_no_failure_by_flag": per_flag_no_failure,
            "failure_but_no_flag_set": failure_but_no_flag,
            "total_anomalous_rows": flag_but_no_failure + failure_but_no_flag,
            "note": (
                "Known traits of the official benchmark: RNF (random failure) rows "
                "where Machine failure stays 0, and rows where the machine failed "
                "without any single mode flag. Records are preserved as-is; the "
                "five flags are excluded from features, so these rows cannot leak."
            ),
        },
        "target_counts": target_counts,
        "target_failure_rate": round(target_counts["1"] / len(df), 6),
        "machine_type_counts": type_counts,
        "numeric_ranges": numeric_ranges,
        "udi_is_sequential_1_to_n": udi_ok,
    }


def build_feature_matrix(df: pd.DataFrame) -> pd.DataFrame:
    """The ONLY sanctioned way to obtain model inputs from the raw frame.

    Selects strictly from the six-column allowlist, so excluded columns can
    never leak into the feature matrix by construction.
    """
    missing = [c for c in RAW_FEATURE_COLUMNS if c not in df.columns]
    if missing:
        raise KeyError(f"Feature columns absent from frame: {missing}")
    return df.loc[:, RAW_FEATURE_COLUMNS].copy()


def build_target_vector(df: pd.DataFrame) -> pd.Series:
    """Binary target (0 = no failure, 1 = failure)."""
    return df.loc[:, TARGET_COLUMN].astype(int)


# ---------------------------------------------------------------------------
# Stratified train/test split (deterministic)
# ---------------------------------------------------------------------------
def make_stratified_split(
    df: pd.DataFrame,
    test_size: float = 0.20,
    random_state: int = 42,
    dataset_sha256: str | None = None,
) -> dict:
    """Reproducible stratified 80/20 split over row positions.

    Uses sklearn train_test_split with stratify=y and a fixed seed. Returns the
    positional indices plus self-checks (no overlap, full coverage, class
    counts). The split object is pure data — nothing here touches test rows
    beyond counting, which is required for the manifest.
    """
    from sklearn.model_selection import train_test_split

    y = build_target_vector(df).to_numpy()
    all_idx = np.arange(len(df))
    train_idx, test_idx = train_test_split(
        all_idx,
        test_size=test_size,
        stratify=y,
        random_state=random_state,
        shuffle=True,
    )
    train_idx = np.sort(train_idx)
    test_idx = np.sort(test_idx)

    overlap = np.intersect1d(train_idx, test_idx)
    coverage_ok = len(np.union1d(train_idx, test_idx)) == len(df)

    def counts(idx: np.ndarray) -> dict:
        vals, nums = np.unique(y[idx], return_counts=True)
        return {str(int(v)): int(n) for v, n in zip(vals, nums)}

    idx_digest = hashlib.sha256(
        json.dumps(
            {"train": train_idx.tolist(), "test": test_idx.tolist()},
            separators=(",", ":"),
        ).encode()
    ).hexdigest()

    train_counts = counts(train_idx)
    test_counts = counts(test_idx)
    return {
        "method": "sklearn.model_selection.train_test_split",
        "stratified": True,
        "shuffle": True,
        "test_size": test_size,
        "random_state": random_state,
        "dataset_sha256": dataset_sha256,
        "dataset_rows": int(len(df)),
        "train_rows": int(len(train_idx)),
        "test_rows": int(len(test_idx)),
        "train_class_counts": train_counts,
        "test_class_counts": test_counts,
        "train_failure_rate": round(train_counts.get("1", 0) / len(train_idx), 6),
        "test_failure_rate": round(test_counts.get("1", 0) / len(test_idx), 6),
        "overlap_rows": int(len(overlap)),
        "covers_all_rows": bool(coverage_ok),
        "train_indices_sha256": hashlib.sha256(
            json.dumps(train_idx.tolist(), separators=(",", ":")).encode()
        ).hexdigest(),
        "test_indices_sha256": hashlib.sha256(
            json.dumps(test_idx.tolist(), separators=(",", ":")).encode()
        ).hexdigest(),
        "indices_digest_sha256": idx_digest,
        "train_indices": train_idx.tolist(),
        "test_indices": test_idx.tolist(),
        "environment": {
            "python": platform.python_version(),
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "scikit-learn": sklearn.__version__,
        },
        "note": (
            "Row positions are 0-based into the raw CSV (after BOM-safe header "
            "parse). Test partition is isolated: no preprocessing fit, feature "
            "engineering, model selection or tuning may use it (docs/03)."
        ),
    }


def save_split_manifest(split: dict, out_path: Path | str) -> Path:
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(split, indent=2) + "\n", encoding="utf-8")
    return out_path


def save_dataset_manifest(
    validation: dict,
    file_info: dict,
    data_path: Path,
    out_path: Path | str,
) -> Path:
    manifest = {
        "artifact": "dataset_manifest",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "dataset": {
            "name": "AI4I 2020 Predictive Maintenance Dataset",
            "source_url": "https://archive.ics.uci.edu/dataset/601/ai4i",
            "download_url": "https://archive.ics.uci.edu/static/public/601/ai4i+2020+predictive+maintenance+dataset.zip",
            "doi": "https://doi.org/10.24432/C5HS5C",
            "license": "CC BY 4.0",
            "attribution": "AI4I 2020 Predictive Maintenance Dataset (2020), UCI Machine Learning Repository; donated by Stephan Matzka.",
            "file": str(Path(data_path).relative_to(REPO_ROOT)),
            "sha256": compute_sha256(data_path),
            "expected_sha256": DATASET_SHA256,
            "sha256_matches_official": compute_sha256(data_path) == DATASET_SHA256,
        },
        "file_encoding": file_info,
        "validation": validation,
    }
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return out_path


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate the official AI4I 2020 CSV and build the split manifest."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_val = sub.add_parser("validate", help="schema/integrity validation -> dataset_manifest.json")
    p_val.add_argument("--data", default=str(DEFAULT_DATA_PATH))
    p_val.add_argument("--out", default=str(DEFAULT_MANIFEST_PATH))

    p_split = sub.add_parser("split", help="stratified 80/20 split -> split_manifest.json")
    p_split.add_argument("--data", default=str(DEFAULT_DATA_PATH))
    p_split.add_argument("--out", default=str(REPO_ROOT / "artifacts" / "split_manifest.json"))
    p_split.add_argument("--test-size", type=float, default=0.20)
    p_split.add_argument("--seed", type=int, default=42)

    args = parser.parse_args(argv)

    if args.command == "validate":
        data_path = Path(args.data)
        file_info = inspect_file_encoding(data_path)
        df = load_raw_csv(data_path)
        validation = validate_dataset(df)
        sha = compute_sha256(data_path)
        out = save_dataset_manifest(validation, file_info, data_path, args.out)

        print(f"File                : {data_path}")
        print(f"SHA-256             : {sha}")
        print(f"Matches official    : {sha == DATASET_SHA256}")
        print(f"Encoding            : BOM={file_info['has_utf8_bom']}  "
              f"CRLF lines={file_info['crlf_line_count']}  lone LF={file_info['lone_lf_count']}")
        print(f"Shape               : {validation['shape']['rows']} rows x {validation['shape']['columns']} columns")
        print(f"Missing values      : {validation['missing_values_total']}")
        print(f"Exact duplicate rows: {validation['exact_duplicate_rows']}")
        print(f"Duplicate feature vectors (rows)      : {validation['duplicate_feature_vector_rows']}")
        print(f"Label anomalies     : {validation['label_anomalies']['total_anomalous_rows']} "
              f"(flag-no-failure={validation['label_anomalies']['flag_set_but_no_failure']}, "
              f"failure-no-flag={validation['label_anomalies']['failure_but_no_flag_set']})")
        print(f"Target counts       : {validation['target_counts']} "
              f"(failure rate {validation['target_failure_rate']:.4f})")
        print(f"Machine type counts : {validation['machine_type_counts']}")
        print(f"Manifest written    : {out}")
        return 0

    if args.command == "split":
        data_path = Path(args.data)
        sha = compute_sha256(data_path)
        df = load_raw_csv(data_path)
        split = make_stratified_split(
            df, test_size=args.test_size, random_state=args.seed, dataset_sha256=sha
        )
        out = save_split_manifest(split, args.out)
        print(f"Dataset SHA-256        : {sha}")
        print(f"Seed                   : {split['random_state']}   test_size: {split['test_size']}")
        print(f"Train rows             : {split['train_rows']}  (class counts {split['train_class_counts']})")
        print(f"Test  rows             : {split['test_rows']}  (class counts {split['test_class_counts']})")
        print(f"Train / test failure rate: {split['train_failure_rate']:.4f} / {split['test_failure_rate']:.4f}")
        print(f"Overlap rows           : {split['overlap_rows']}")
        print(f"Covers all rows        : {split['covers_all_rows']}")
        print(f"Indices digest SHA-256 : {split['indices_digest_sha256']}")
        print(f"Manifest written       : {out}")
        return 0

    return 2


if __name__ == "__main__":
    sys.exit(_cli())
