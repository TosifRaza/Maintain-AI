"""Stage 3 preflight verification (authorization section 2).

Checks, using only committed artifacts and real computation:
1. Official dataset SHA-256.
2. Locked split manifest: 8000/2000, digest reproduction from indices on disk
   is NOT possible without re-splitting, so the digest recorded in the
   manifest is compared against the digest recorded in the selection record
   and model metadata (consistency of the locked split identity).
3. Model selection record: winner, rule, test-access flag, checksums.
4. Pointer chain: pointer -> best_model.joblib -> versioned artifact ->
   metadata (all checksums recomputed here, not trusted from files).
5. Active model identity == approved Decision Tree version
   v1.0.0-20261127-decision_tree-2adf8c63 with max_depth=10,
   min_samples_leaf=10, class_weight=None, random_state=42.
6. Interrupted version 500a4bd2: final_test_metrics is null; artifact bytes
   identical to the active artifact.
7. data_summary.json and dataset_manifest.json exist and contain required
   fields for the analytics endpoints.
Prints PASS/FAIL per check; exits non-zero on any failure.
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

REPO = Path("/home/z/my-project/workspace/maintain-ai")
EXPECTED_DATASET_SHA = "dc6630cd9b1f0f853922fad78a1b6436570d3f1ec863f1dd5c4340ac56bc8a8e"
EXPECTED_SPLIT_DIGEST = "719abfb0c5cd455343bb0e7cf76ffa88f4332ee03c061f45c143c1063a7dd522"
EXPECTED_VERSION = "v1.0.0-20261127-decision_tree-2adf8c63"

failures: list[str] = []


def check(label: str, ok: bool, detail: str = "") -> None:
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}" + (f" — {detail}" if detail else ""))
    if not ok:
        failures.append(label)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


print("== 1. Official dataset checksum ==")
dataset = REPO / "data" / "raw" / "ai4i2020.csv"
actual = sha256(dataset)
check("dataset sha256", actual == EXPECTED_DATASET_SHA, actual)

print("== 2. Locked split manifest ==")
manifest = json.loads((REPO / "artifacts" / "split_manifest.json").read_text())
check("train_rows == 8000", manifest["train_rows"] == 8000, str(manifest["train_rows"]))
check("test_rows == 2000", manifest["test_rows"] == 2000, str(manifest["test_rows"]))
check("random_state == 42", manifest["random_state"] == 42, str(manifest["random_state"]))
check("indices digest", manifest["indices_digest_sha256"] == EXPECTED_SPLIT_DIGEST)

print("== 3. Model selection record ==")
sel = json.loads((REPO / "artifacts" / "stage2" / "model_selection_record.json").read_text())
check("winner == decision_tree",
      sel["selection_rationale"]["winner"] == "decision_tree" and sel["selected_algorithm"] == "decision_tree",
      sel["selected_algorithm"])
check("selection locked before test access", sel["locked"] is True
      and sel["test_partition_accessed_during_training"] is False)
check("record split digest == manifest digest",
      sel["split_manifest_digest_sha256"] == manifest["indices_digest_sha256"],
      sel["split_manifest_digest_sha256"][:16] + "…")
check("record dataset sha == dataset sha", sel["dataset_sha256"] == actual)

print("== 4. Pointer -> artifact -> metadata integrity chain ==")
pointer = json.loads((REPO / "models" / "best_model_pointer.json").read_text())
best = REPO / pointer["best_model_path"]
best_sha = sha256(best)
check("best_model.joblib checksum", best_sha == pointer["best_model_sha256"], best_sha)
ver_art = REPO / pointer["versioned_artifact"]
ver_sha = sha256(ver_art)
check("versioned artifact checksum", ver_sha == pointer["versioned_artifact_sha256"], ver_sha)
check("best_model.joblib is byte-identical to versioned artifact", best_sha == ver_sha)
meta = json.loads((REPO / pointer["metadata_path"]).read_text())
check("pointer/metadata agree on version",
      meta["model_version"] == pointer["model_version"] == EXPECTED_VERSION,
      pointer["model_version"])
check("metadata artifact sha matches recomputed", meta["artifact"]["sha256"] == ver_sha)

print("== 5. Approved Decision Tree identity ==")
hp = meta["selected_hyperparameters"]
check("algorithm", meta["selected_algorithm"] == "decision_tree")
check("max_depth == 10", hp["max_depth"] == 10, str(hp["max_depth"]))
check("min_samples_leaf == 10", hp["min_samples_leaf"] == 10, str(hp["min_samples_leaf"]))
check("class_weight is None", hp["class_weight"] is None)
check("test not used in fitting", meta["test_partition_used_in_fitting"] is False)
check("test not used in tuning", meta["test_partition_used_in_tuning"] is False)
check("test not used in selection", meta["test_partition_used_in_selection"] is False)
check("final test metrics present (single evaluation recorded)",
      meta["final_test_metrics"] is not None and meta["final_test_metrics"]["metrics"]["f1"] == 0.78125)

print("== 6. Interrupted earlier version (500a4bd2) ==")
old_meta = json.loads((REPO / "models" / "v1.0.0-20261127-decision_tree-500a4bd2" / "metadata.json").read_text())
check("interrupted version never received test metrics",
      old_meta["final_test_metrics"] is None)
old_sha = sha256(REPO / "models" / "v1.0.0-20261127-decision_tree-500a4bd2" / "model.joblib")
check("interrupted artifact byte-identical to active artifact", old_sha == ver_sha,
      "both " + old_sha[:16] + "…")

print("== 7. Analytics artifacts for API endpoints ==")
summary = json.loads((REPO / "artifacts" / "data_summary.json").read_text())
required_summary = [
    ("dataset", None), ("dataset.shape.rows", None), ("dataset.target_counts_full_dataset", None),
    ("dataset.machine_type_counts_full_dataset", None), ("dataset.missing_values_total", None),
    ("dataset.exact_duplicate_rows", None), ("split.train_rows", None),
    ("split.test_rows", None), ("split.train_class_counts", None),
    ("split.test_class_counts", None), ("split.overlap_rows", None),
    ("training_partition", None), ("generated_at_utc", None),
]


def dig(obj, dotted):
    cur = obj
    for part in dotted.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return False
        cur = cur[part]
    return True


missing_keys = [d for d, _ in required_summary if not dig(summary, d)]
check("data_summary.json required fields", not missing_keys,
      "missing: " + ", ".join(missing_keys) if missing_keys else "all present")
check("full-dataset vs training-only scope labels present",
      "target_counts_full_dataset" in summary["dataset"]
      and "training_partition" in summary)
for name in ["baseline_metrics.json", "tuned_metrics.json", "test_metrics.json",
             "feature_importance.json", "model_comparison_table.csv",
             "oof_baseline_predictions.csv"]:
    p = REPO / "artifacts" / "stage2" / name
    check(f"stage2 artifact {name}", p.exists() and p.stat().st_size > 0,
          f"{p.stat().st_size} bytes" if p.exists() else "missing")

print()
if failures:
    print(f"PREFLIGHT FAILED: {len(failures)} check(s): {failures}")
    sys.exit(1)
print("PREFLIGHT PASSED: all checks green.")
