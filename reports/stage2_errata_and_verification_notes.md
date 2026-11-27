# Stage 2 errata and verification notes

**Status:** Issued during Stage 3 preflight verification (2026-11-27).
**Scope:** Corrections to `MAINTAIN_AI_Stage2_Completion_Report.md` and an
independent verification of model-selection integrity. The original Stage 2
report is preserved unmodified as a historical record; this file is the
authoritative correction list. Where this file and the Stage 2 report
disagree, this file is correct.

---

## 1. Errata

### Erratum 1 — DummyClassifier accuracy does NOT beat the real models

- **Location:** Stage 2 report, section 18 ("Academic explanation"), bullet
  "Why accuracy misleads", wording: *"the Dummy's 96.61% beats every real
  model while catching zero failures"*.
- **Problem:** The claim is factually wrong and contradicts the report's own
  section 5 cross-validation table. The measured mean CV accuracies are:

  | Model | Mean CV accuracy |
  |---|---|
  | Dummy (majority) | 0.9661 |
  | Logistic Regression | 0.9704 |
  | Decision Tree | 0.9768 |
  | Random Forest | 0.9811 |

  The DummyClassifier's accuracy is the **lowest** of the four models, not
  higher than the real models.
- **Correction:** The accuracy trap is not that a useless model scores
  *higher* than useful ones. It is that a model with **zero predictive value**
  (always predicts "No Failure", recall = precision = F1 = 0) still achieves
  **96.61% accuracy** on a 3.39%-positive dataset. High accuracy is therefore
  *insufficient* evidence of usefulness: the ~3.39 pp of accuracy separating
  the Dummy from real models is far smaller than the gap in failure-class F1
  (0.0000 vs 0.3131/0.6685/0.6441). Accuracy must be read together with
  failure-class recall/F1, which is why the protocol optimizes failure-class
  F1.
- **Corrected viva wording:** "The DummyClassifier shows that predicting the
  majority class earns 96.61% accuracy while catching zero failures — so a
  high accuracy number alone proves nothing; only 3.39 pp of accuracy
  separate it from genuinely useful models, while failure-class F1 separates
  them completely (0.0000 vs 0.63–0.73 tuned)."

### Erratum 2 — the ≈1.47 pp sensitivity applies to RECALL, not to F1 in general

- **Locations:** Stage 2 report section 8 (last sentence: *"the test figure
  carries ±1.47 pp granularity per single failure"*, attached to the test F1
  discussion) and section 15 item 2 (*"recall/F1 move ≈1.47 pp per single
  failure"*). Section 9's confusion-matrix bullet is already correct ("each
  one is worth ≈1.47 percentage points of recall").
- **Problem:** 1/68 ≈ 1.47 pp is the granularity of a **single missed
  failure for recall** on the 2,000-row test partition (68 positives). F1
  does not move by a fixed 1.47 pp per failure; its change depends on the
  current TP/FP/FN counts (F1 = 2·TP / (2·TP + FP + FN)).
- **Correction (exact arithmetic, computed with `fractions.Fraction`):** with
  the observed test confusion counts (TP = 50, FP = 10, FN = 18; 68 actual
  positives):
  - Recall = 50/68 = 0.735294. One additional missed failure (TP 50→49,
    FN 18→19, FP unchanged, positives fixed at 68): recall = 49/68 =
    0.720588 → **change = 1/68 ≈ 1.47 pp**. This is a *recall* property: it
    holds for any TP because the denominator is the fixed 68.
  - F1 = 2·50/(2·50 + 10 + 18) = 100/128 = 0.78125. One additional missed
    failure (TP 49, FP 10, FN 19): F1 = 98/127 = 0.771654 → **change ≈
    0.96 pp at this specific confusion state**. Symmetrically, catching one
    more failure (TP 51, FN 17): F1 = 102/130 = 0.784615 → ≈ 0.94 pp. These
    F1 figures are *not* constants; F1's sensitivity depends on the current
    TP/FP/FN counts and shrinks as TP grows.
- **Corrected wording:** "On this test partition a single missed failure
  changes recall by approximately 1.47 percentage points (1/68). The F1
  change is not fixed; at the observed confusion counts (TP 50, FP 10,
  FN 18) one additional missed failure moves F1 by about 0.96 pp."

---

## 2. Verification of test-partition integrity across the two model versions

The repository retains two serialized model versions from the interrupted
prior session plus the active run:

| Version | Metadata `final_test_metrics` | Metadata last-modified (mtime) | Artifact SHA-256 |
|---|---|---|---|
| `v1.0.0-20261127-decision_tree-500a4bd2` (earlier, interrupted) | `null` | 2026-11-27 08:44:24 UTC (equals its own `training_timestamp_utc`) | `4e71602d…30bc` |
| `v1.0.0-20261127-decision_tree-2adf8c63` (active, pointer target) | filled (evaluated 08:46:26 UTC) | 2026-11-27 08:46:26 UTC | `4e71602d…30bc` |

Evidence chain:

1. `ml/train.py` writes `final_test_metrics: null` at training time; only
   `ml/evaluate.py` fills it, and it **refuses to overwrite** an already
   filled value (`raise RuntimeError("metadata.json already contains final
   test metrics; refusing to overwrite history.")`).
2. The interrupted version's metadata was never modified after its training
   write (mtime == training timestamp; `final_test_metrics` still `null`), so
   no completed test evaluation was recorded for it.
3. Filesystem timeline: interrupted-version metadata 08:44:24 → model
   selection record locked 08:46:02 → active-version metadata and
   `artifacts/stage2/test_metrics.json` both 08:46:26 — a **single** recorded
   test-evaluation event, strictly **after** selection was locked. The
   selection record itself flags `test_partition_accessed_during_training:
   false` and records only training-CV evidence.
4. Both artifacts are **byte-identical** (SHA-256 `4e71602d78e0c92db959a6184
   530693d9f9b6d29859f1d2651e8dfa938630bc`), as expected from the
   deterministic protocol (same data, split, seeds, hyperparameters); the two
   directories exist because serialization is insert-only by design.

**Honest uncertainty.** No execution logs exist, so the following residual
scenario cannot be excluded from artifacts alone: the interrupted session
could in principle have begun `ml/evaluate.py`, reached the point where
`artifacts/stage2/test_metrics.json` is written, and crashed before the
metadata backfill (the code writes the JSON artifact before updating
metadata). In that scenario the file would later have been overwritten by
the active run, erasing the trace. **Implications, stated plainly:** even in
that worst case, the evaluation would have been of the *same locked model*
(byte-identical artifact, same hyperparameters, same split), and model
selection and tuning were locked at 08:46:02 — before the only recorded test
contact at 08:46:26 — so test-driven selection or tuning is ruled out by the
selection-record design regardless. What the evidence does **not** prove is
that the literal string "the test partition was evaluated exactly once"
holds for the interrupted session. Per the Stage 3 authorization this
uncertainty is documented, not "fixed": nothing was retrained, the held-out
test partition was **not** re-evaluated during Stage 3, and the model was
not changed. The protocol's protections (locked selection record, checksums,
insert-only versioning, evaluate-once guard) remain the control against
repeated test use.

---

## 3. Preflight verification evidence (Stage 3 authorization §2)

Executed 2026-11-27 via `scripts/stage3_preflight.py` (all checks PASS):

- Git: branch `main`, HEAD `1979d27` ("Stage 2: completion report"), working
  tree clean before Stage 3 work began.
- Full regression: `python -m pytest tests/ -q` → **71 passed** in 14.10 s
  (14 pre-existing matplotlib/pyparsing deprecation warnings, no failures).
- Dataset SHA-256 recomputed from disk:
  `dc6630cd9b1f0f853922fad78a1b6436570d3f1ec863f1dd5c4340ac56bc8a8e` —
  matches `ml.features.DATASET_SHA256`, `dataset_manifest.json`, and the
  model metadata.
- Split manifest: train 8,000 / test 2,000, `random_state` 42, indices digest
  `719abfb0c5cd455343bb0e7cf76ffa88f4332ee03c061f45c143c1063a7dd522`;
  identical digest recorded in the selection record.
- Selection record: `locked: true`, winner `decision_tree`, runner-up
  `random_forest` (F1 gap 0.076682), decision basis training-CV-only.
- Pointer chain re-verified by recomputing every checksum from file bytes
  (not trusting stored values): `best_model.joblib` == versioned artifact ==
  metadata-recorded SHA-256 (`4e71602d…30bc`); pointer, metadata and
  authorized version string all equal
  `v1.0.0-20261127-decision_tree-2adf8c63`.
- Approved identity confirmed: Decision Tree, `max_depth=10`,
  `min_samples_leaf=10`, `class_weight=None`, random_state 42;
  `test_partition_used_in_fitting/tuning/selection` all `false`.
- Prediction CLI: `python -m ml.predict demo` runs the four illustrative
  predictions and five invalid-input rejections successfully against the
  checksum-verified artifact.
- Analytics artifacts for the API (`data_summary.json`, `baseline_metrics.json`,
  `tuned_metrics.json`, `test_metrics.json`, `feature_importance.json`,
  `model_comparison_table.csv`, `oof_baseline_predictions.csv`) all present
  and structurally valid.

No discrepancies required resolution beyond the two errata above.
