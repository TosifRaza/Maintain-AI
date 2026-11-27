"""Dataset analytics service: serves the actual Stage 1 ``data_summary.json``.

Rules (Stage 3 authorization section 5):

- Only real stored statistics are served; NO fabricated fallback values when
  artifacts are missing or malformed (503 instead).
- Required artifact fields are validated before serving.
- Full-dataset integrity statistics and training-only exploratory statistics
  are clearly distinguished by explicit scope labels.
- Chart listing contains file names only (no filesystem paths).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from backend.app.errors import AnalyticsArtifactError

SUMMARY_FILENAME = "data_summary.json"
CHARTS_SUBDIR = "charts"

# Dotted paths that MUST exist in data_summary.json for the API to serve it.
REQUIRED_FIELDS = (
    "generated_at_utc",
    "dataset.name",
    "dataset.sha256",
    "dataset.shape.rows",
    "dataset.shape.columns",
    "dataset.target_counts_full_dataset",
    "dataset.target_failure_rate_full_dataset",
    "dataset.machine_type_counts_full_dataset",
    "dataset.missing_values_total",
    "dataset.exact_duplicate_rows",
    "split.train_rows",
    "split.test_rows",
    "split.train_class_counts",
    "split.test_class_counts",
    "split.overlap_rows",
    "training_partition",
)

SCOPE_NOTES = {
    "full_dataset": (
        "Integrity statistics computed over the complete official AI4I 2020 "
        "dataset (10,000 rows) during Stage 1 validation."
    ),
    "training_partition": (
        "Exploratory statistics computed on the locked 8,000-row training "
        "partition only; the held-out test partition was never explored for "
        "model development."
    ),
}


def _dig(obj: dict[str, Any], dotted: str) -> Any:
    cur: Any = obj
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            raise KeyError(dotted)
        cur = cur[part]
    return cur


def load_data_summary(artifacts_dir: Path) -> dict[str, Any]:
    """Validate and return the API response for GET /api/data/summary."""
    path = Path(artifacts_dir) / SUMMARY_FILENAME
    if not path.is_file():
        raise AnalyticsArtifactError(
            "Dataset summary artifact is missing. Run the Stage 1 EDA build "
            "(`python -m ml.eda build`) to generate data_summary.json; no "
            "fallback statistics are fabricated."
        )
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise AnalyticsArtifactError(
            "Dataset summary artifact is malformed and cannot be served."
        ) from exc

    missing = []
    for dotted in REQUIRED_FIELDS:
        try:
            _dig(raw, dotted)
        except KeyError:
            missing.append(dotted)
    if missing:
        raise AnalyticsArtifactError(
            "Dataset summary artifact is missing required field(s): "
            + ", ".join(missing)
        )

    dataset = raw["dataset"]
    shape = dataset["shape"]
    split = raw["split"]
    training = raw["training_partition"]

    charts: list[str] = []
    charts_dir = Path(artifacts_dir) / CHARTS_SUBDIR
    if charts_dir.is_dir():
        charts = sorted(p.name for p in charts_dir.iterdir() if p.is_file())

    return {
        "source": {
            "name": dataset["name"],
            "source_url": dataset.get("source_url"),
            "doi": dataset.get("doi"),
            "license": dataset.get("license"),
            "sha256": dataset["sha256"],
            "summary_generated_at_utc": raw["generated_at_utc"],
            "generator": raw.get("generator"),
        },
        "rows": int(shape["rows"]),
        "columns": int(shape["columns"]),
        "column_names": list(dataset.get("columns", [])),
        "class_counts": {
            "scope_note": SCOPE_NOTES["full_dataset"],
            "full_dataset": {str(k): int(v) for k, v in dataset["target_counts_full_dataset"].items()},
            "full_dataset_failure_rate": dataset["target_failure_rate_full_dataset"],
            "machine_type_counts_full_dataset": {
                str(k): int(v) for k, v in dataset["machine_type_counts_full_dataset"].items()
            },
            "training_partition_scope_note": SCOPE_NOTES["training_partition"],
            "training_partition": {str(k): int(v) for k, v in split["train_class_counts"].items()},
            "training_partition_failure_rate": split["train_failure_rate"],
            "test_partition_counts": {str(k): int(v) for k, v in split["test_class_counts"].items()},
            "test_partition_failure_rate": split["test_failure_rate"],
            "test_partition_note": (
                "Class counts only (recorded for the record); test features were "
                "never used for exploration, fitting, tuning or selection."
            ),
        },
        "missing": {
            "scope": "full_dataset",
            "missing_values_total": int(dataset["missing_values_total"]),
        },
        "duplicates": {
            "scope": "full_dataset",
            "exact_duplicate_rows": int(dataset["exact_duplicate_rows"]),
            "duplicate_feature_vector_rows": int(dataset["duplicate_feature_vector_rows"]),
        },
        "split": {
            "train_rows": int(split["train_rows"]),
            "test_rows": int(split["test_rows"]),
            "test_size": split.get("test_size"),
            "random_state": split.get("random_state"),
            "overlap_rows": int(split["overlap_rows"]),
            "covers_all_rows": bool(split["covers_all_rows"]),
            "indices_digest_sha256": split["indices_digest_sha256"],
        },
        "training_partition": training,
        "charts": charts,
        "charts_note": "PNG file names under artifacts/charts (file names only).",
        "scope_notes": SCOPE_NOTES,
    }
