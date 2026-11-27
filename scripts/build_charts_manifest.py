"""Build artifacts/charts_manifest.json — the committed inventory of approved
chart artifacts (Stage 5 approved enhancement A).

For every PNG under artifacts/charts this script records:
- file name (strict approved pattern enforced here),
- size in bytes,
- SHA-256 of the exact bytes,
- originating stage (01-12 Stage 1 EDA, 13-20 Stage 2 evaluation),
- short description.

The manifest is committed evidence. The read-only chart endpoint
(GET /api/artifacts/charts/{name}) derives its strict filename allowlist
from this manifest and verifies each file's SHA-256 before serving, so a
tampered or replaced image is refused instead of streamed.

Usage: python scripts/build_charts_manifest.py
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CHARTS_DIR = REPO_ROOT / "artifacts" / "charts"
OUT_PATH = REPO_ROOT / "artifacts" / "charts_manifest.json"

APPROVED_NAME = re.compile(r"^[0-9]{2}_[a-z0-9_]+\.png$")

DESCRIPTIONS = {
    "01_class_distribution.png": "Class distribution, full dataset (Stage 1 EDA).",
    "02_machine_type_distribution.png": "Machine type distribution, full dataset (Stage 1 EDA).",
    "03_failure_frequency_by_type.png": "Failure frequency by machine type, training partition (Stage 1 EDA).",
    "04_air_temperature_distribution.png": "Air temperature distribution, training partition (Stage 1 EDA).",
    "05_process_temperature_distribution.png": "Process temperature distribution, training partition (Stage 1 EDA).",
    "06_rotational_speed_distribution.png": "Rotational speed distribution, training partition (Stage 1 EDA).",
    "07_torque_distribution.png": "Torque distribution, training partition (Stage 1 EDA).",
    "08_tool_wear_distribution.png": "Tool wear distribution, training partition (Stage 1 EDA).",
    "09_correlation_heatmap.png": "Pearson correlation heatmap, training partition (Stage 1 EDA).",
    "10_features_by_failure_class.png": "Feature distributions by failure class, training partition (Stage 1 EDA).",
    "11_torque_vs_rotational_speed.png": "Torque vs rotational speed scatter, training partition (Stage 1 EDA).",
    "12_temperature_difference.png": "Process-air temperature difference analysis, training partition (Stage 1 EDA).",
    "13_baseline_model_comparison.png": "Baseline CV F1 comparison incl. DummyClassifier reference (Stage 2).",
    "14_cv_f1_comparison.png": "Five-fold CV F1 scores per model (Stage 2).",
    "15_baseline_vs_tuned.png": "Baseline vs tuned CV F1 per model (Stage 2).",
    "16_oof_confusion_matrices.png": "Baseline pooled out-of-fold confusion matrices (Stage 2).",
    "17_test_confusion_matrix.png": "Selected model confusion matrix, single held-out test evaluation (Stage 2).",
    "18_pr_curve.png": "Precision-Recall curves, cross-validated evidence (Stage 2).",
    "19_roc_curve.png": "ROC curves, cross-validated evidence (Stage 2).",
    "20_feature_importance.png": "Global permutation feature importance, selected model (Stage 2).",
}


def stage_of(name: str) -> str:
    number = int(name[:2])
    return "stage1_eda" if number <= 12 else "stage2_evaluation"


def main() -> int:
    if not CHARTS_DIR.is_dir():
        print("charts directory missing", file=sys.stderr)
        return 1

    entries = []
    seen = set()
    for path in sorted(CHARTS_DIR.iterdir()):
        if not path.is_file():
            continue
        if not APPROVED_NAME.fullmatch(path.name):
            print(f"REJECTED (pattern): {path.name}", file=sys.stderr)
            continue
        if path.name in seen:
            print(f"REJECTED (duplicate): {path.name}", file=sys.stderr)
            continue
        seen.add(path.name)
        data = path.read_bytes()
        entries.append({
            "file": path.name,
            "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "stage": stage_of(path.name),
            "description": DESCRIPTIONS.get(path.name, "Approved chart artifact."),
        })

    # Sanity: descriptions must cover every approved chart (no silent gaps).
    missing_desc = [e["file"] for e in entries if e["file"] not in DESCRIPTIONS]
    if missing_desc:
        print(f"Missing descriptions for: {missing_desc}", file=sys.stderr)
        return 1

    manifest = {
        "artifact": "charts_manifest",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "generator": "scripts/build_charts_manifest.py",
        "purpose": (
            "Committed inventory of the approved chart artifacts served by the "
            "read-only endpoint GET /api/artifacts/charts/{name}. The endpoint "
            "derives its strict filename allowlist from this manifest and "
            "verifies each file's SHA-256 before serving. Regenerate only when "
            "an approved analysis pipeline produces new charts; never edit by "
            "hand."
        ),
        "approved_name_pattern": APPROVED_NAME.pattern,
        "charts": entries,
    }
    OUT_PATH.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {OUT_PATH} with {len(entries)} approved charts.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
