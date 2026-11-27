# MAINTAIN AI — Stage 2 Completion Report

Project: AI-Based Industrial Machine Failure Prediction and Predictive Maintenance System (MCA, Section C)
Stage: 2 — Machine Learning Core (baselines, cross-validation, tuning, selection lock, single test evaluation, serialization, prediction)
Date: 27 November 2026 | Reference environment: Python 3.12.16, Linux x86_64, 2 vCPU
Verification basis: every number below comes from executed commands and committed artifacts (`artifacts/stage2/`, `models/`); nothing is estimated or hand-written.

---

## 1. Executive summary

Stage 2 is **complete and verified**. The three mandatory models (Logistic Regression, Decision Tree, Random Forest) plus the DummyClassifier floor were cross-validated on five **shared, precomputed** stratified folds of the locked 8,000-row training partition; preprocessing (imputation, one-hot encoding, scaling for LR only) lives inside each `Pipeline` and is therefore fitted per fold. `GridSearchCV` searched the docs/03 grids verbatim (6/24/24 candidates → 30/120/120 fits) with failure-class F1 as the refit metric and bounded parallelism. The winner — **Decision Tree** (tuned CV F1 0.7271 ± 0.0442, best: `max_depth=10, min_samples_leaf=10, class_weight=None`) — was chosen by the approved rule and **locked to disk in `model_selection_record.json` before the test partition was touched**. The locked pipeline, refit on all 8,000 training rows, was evaluated **exactly once** on the untouched 2,000-row test partition: accuracy 0.9860, precision 0.8333, recall 0.7353, F1 0.7813, AP 0.7861, ROC-AUC 0.9057, confusion matrix [[1922, 10], [18, 50]]. The model is serialized as immutable version `v1.0.0-20261127-decision_tree-2adf8c63` with full metadata, checksums, a pointer file for Stage 3, and a validated prediction module whose CLI demo runs without retraining. All **71 acceptance checks (T01–T04) pass in a real run (13.77 s)**. No threshold, parameter, model or preprocessing choice was changed after seeing test results. Stage 2 ends here; Stage 3 has not been started.

## 2. Stage 1 preflight verification

| Check | Result |
|---|---|
| Git branch / latest commit at start | `main` @ `1854ffb` ("Stage 1: completion report") |
| Working tree at start | Stage 1 files clean; **uncommitted Stage 2 work-in-progress** from the interrupted prior session was present (`ml/pipelines.py`, `ml/train.py`, `ml/evaluate.py`, `ml/predict.py`, `ml/charts.py`, `artifacts/stage2/`, `models/`, charts 13–20, T03/T04 tests, `scripts/`) — per authorization §1 this was **continued and verified, never recreated from scratch** |
| T01 + T02 regression | 30/30 checks pass (re-run in this session's full suite, see §13) |
| Dataset SHA-256 | `dc6630cd9b1f0f853922fad78a1b6436570d3f1ec863f1dd5c4340ac56bc8a8e` — matches official archive |
| Split manifest digest | recomputed live from the stored indices → `719abfb0c5cd455343bb0e7cf76ffa88f4332ee03c061f45c143c1063a7dd522` — matches the committed manifest (asserted by `ml.train.load_locked_split` on every run) |
| Train / test counts | 8,000 / 2,000 rows; train 271 failures, test 68 failures; **zero overlap**; union covers all 10,000 rows (T02 asserts all of these) |
| EDA notebook inspection | `notebooks/analysis.ipynb`: 18 code + 20 markdown cells, every code cell has outputs, **zero error outputs** |
| Documented commands audit | `python -m ml.data validate|split`, `python -m ml.eda build`, `python -m ml.train run`, `python -m ml.evaluate run`, `python -m ml.predict demo`, `pytest`, and both `scripts/execute_notebook.py` invocations all resolve against existing files. **One discrepancy found:** the Stage 1 report §8 referenced `python3 scripts/build_notebook.py`, which was session-local tooling and had never been committed. **Resolution:** `scripts/execute_notebook.py` (committed in Stage 2) now provides reproducible clean-kernel execution from inside the repository; the Stage 1 notebook itself is committed with its outputs, and the gap is recorded here rather than silently patched in the historical report |
| Clarification recorded | Recording test **class counts** (68/1,932) is split-integrity bookkeeping and is permitted (it proves stratification and isolation); using test **observations/features** for any development decision is prohibited. In the implementation `ml/train.py` loads training indices only; `ml/evaluate.py` reads test features once, strictly after the lock, and refuses to run without the locked record |
| Reviewer correction acknowledged | The Stage 1 note that a process-minus-air temperature feature is "redundant for trees" was rightly challenged — a derived interaction *can* add value for axis-aligned tree splits. The approved **six-feature core experiment is preserved unchanged**; the derived feature stays a documented candidate for a future, separately-approved experiment (see §15) |

No unresolved discrepancy remains.

## 3. Implementation details

**Modules (all reused by the notebook; nothing duplicated):**

| Module | Responsibility |
|---|---|
| `ml/pipelines.py` | `Pipeline(ColumnTransformer → classifier)` per algorithm. Categorical: most-frequent imputation → `OneHotEncoder(handle_unknown="ignore")`; numeric: median imputation → `StandardScaler` **for LR only** (trees unscaled per docs/03). `remainder="drop"` makes the six-feature allowlist structural — `UDI`, `Product ID` and the five failure flags physically cannot enter the feature matrix. Approved `PARAM_GRIDS` verbatim from docs/03; multi-metric `SCORING` dict (`accuracy, precision, recall, f1, average_precision, roc_auc`; failure class positive label 1, `zero_division=0`); `cv_worker_count()=2` bounded parallelism; import-time self-checks (allowlist coverage, grid candidate counts 6/24/24) |
| `ml/train.py` | Orchestrator, **training rows only**: verifies manifest digest and dataset SHA → precomputes the five `StratifiedKFold(5, shuffle=True, random_state=42)` folds **once** (structurally identical folds for every model and the grid search) → baselines with per-fold scores + pooled OOF predictions → `GridSearchCV(refit="f1")` → approved selection rule → **writes `model_selection_record.json` (the LOCK)** → refits winner on the entire training partition → insert-only versioned serialization + `best_model.joblib` + pointer + metadata + comparison CSV + OOF CSV + charts 13–16 |
| `ml/evaluate.py` | The **only** module that reads test features; refuses to run unless the selection record exists, is locked, agrees with the pointer, and the artifact checksums match. One evaluation; positive-class column from `classes_` (never assumed); post-lock permutation importance (test partition, F1, 10 repeats, seed 42 — docs/03 item 7); writes `test_metrics.json`, `feature_importance.json`, backfills `final_test_metrics` in metadata (append-only guard), charts 17–20 |
| `ml/predict.py` | Trusted loading (pointer checksum → best_model bytes → versioned checksum → metadata agreement, all verified **before** `joblib.load`); six-field contract validation with typed error codes (`missing_fields`, `unexpected_fields`, `invalid_type`, `non_finite`, `unknown_category`); booleans rejected; out-of-training-range values produce **warnings, not errors**; returns class from `predict()`, estimated failure score from the verified `classes_` column, heuristic band (<0.30 Low, 0.30–<0.70 Moderate, ≥0.70 High — never used for the class), model version, warnings |
| `ml/charts.py` | Charts 13–20, 150 dpi PNG, every figure labelled with its partition ("training cross-validation", "training out-of-fold (pooled)", "final held-out test"); values come exclusively from computed results |

**Determinism:** split seed 42 (locked in Stage 1), CV `random_state=42`, estimator `random_state=42`, permutation importance `random_state=42`; run-id `uuid4().hex[:8]` distinguishes versions without affecting model behaviour.

**Bounded parallelism:** `n_jobs=2` outer workers for `cross_validate` / `cross_val_predict` / `GridSearchCV`; every `RandomForestClassifier` runs `n_jobs=1` — never more than two busy processes on the 2-vCPU reference machine (docs/03 item 5).

## 4. Baseline model results

Five shared folds on the training partition (n = 8,000; 271 failures). Per-fold failure-F1 values are quoted to show fold-to-fold spread; "OOF" metrics are pooled out-of-fold (each training row predicted exactly once by a fold-fitted model).

| Model | CV F1 (5 folds) | CV F1 mean ± std | OOF acc | OOF prec | OOF rec | OOF F1 | OOF AP | OOF ROC-AUC |
|---|---|---|---|---|---|---|---|---|
| Dummy (majority) | 0.000 ×5 | 0.0000 ± 0.0000 | 0.9661 | 0.0000 | 0.0000 | 0.0000 | 0.0339 | 0.5000 |
| Logistic Regression | 0.294, 0.388, 0.310, 0.235, 0.338 | 0.3131 ± 0.0503 | 0.9704 | 0.7297* | 0.1993 | 0.3130 | 0.4612 | 0.8949 |
| Decision Tree | 0.655, 0.673, 0.679, 0.633, 0.703 | 0.6685 ± 0.0236 | 0.9768 | 0.6471 | 0.6900 | 0.6679 | 0.4570 | 0.8384 |
| Random Forest | 0.681, 0.731, 0.571, 0.578, 0.659 | 0.6441 ± 0.0612 | 0.9811 | 0.8797 | 0.5129 | 0.6480 | 0.7564 | 0.9642 |

\* Pooled OOF precision; the per-fold mean is 0.7366 ± 0.1452 (one fold predicts almost no positives, inflating fold variance).

**The accuracy trap, demonstrated by the Dummy floor:** 96.61% OOF accuracy with **zero** failures caught (recall = F1 = 0). This is the pre-registered evidence for why accuracy alone is misleading at 3.39% positives and why the protocol optimizes failure-class F1.

Baseline settings per docs/03 item 4: `LogisticRegression(max_iter=2000, random_state=42)`, `DecisionTreeClassifier(random_state=42)`, `RandomForestClassifier(random_state=42, n_estimators=100)`, `DummyClassifier(strategy="most_frequent")`.

## 5. Five-fold cross-validation results

Mean ± std of the per-fold scores across the five shared folds (identical folds for all models; `StratifiedKFold(n_splits=5, shuffle=True, random_state=42)`; every fold is stratified to within 1 pp of the 3.39% failure rate — asserted by T03):

| Model | Accuracy | Precision (fail) | Recall (fail) | F1 (fail) | AP | ROC-AUC |
|---|---|---|---|---|---|---|
| Dummy (majority) | 0.9661 ± 0.0003 | 0.0000 ± 0.0000 | 0.0000 ± 0.0000 | 0.0000 ± 0.0000 | 0.0339 ± 0.0003 | 0.5000 ± 0.0000 |
| Logistic Regression | 0.9704 ± 0.0023 | 0.7366 ± 0.1452 | 0.1992 ± 0.0313 | 0.3131 ± 0.0503 | 0.4716 ± 0.0727 | 0.8957 ± 0.0140 |
| Decision Tree | 0.9768 ± 0.0024 | 0.6499 ± 0.0433 | 0.6900 ± 0.0151 | 0.6685 ± 0.0236 | 0.4589 ± 0.0305 | 0.8384 ± 0.0074 |
| Random Forest | 0.9811 ± 0.0022 | 0.8912 ± 0.0760 | 0.5130 ± 0.0852 | 0.6441 ± 0.0612 | 0.7623 ± 0.0351 | 0.9645 ± 0.0181 |

**Mean-fold vs pooled-OOF distinction (kept explicit everywhere):** mean-fold scores average five validation-fold metrics; pooled OOF metrics recompute from the concatenated per-row out-of-fold predictions (`artifacts/stage2/oof_baseline_predictions.csv`, 8,000 rows). Example: Random Forest OOF AP is 0.7564 while its mean-fold AP is 0.7623 — close but not identical, because pooling re-weights rows differently than averaging folds. Both are stored; neither is presented as test performance.

Fold integrity evidence: folds are deterministic and identical across models (T03 recomputes and compares), validation folds cover every training row exactly once, and the committed OOF file's row positions are a subset of training indices and disjoint from test indices (T03 isolation proof).

## 6. Hyperparameter search results

`GridSearchCV` on the same shared folds, multi-metric scoring, `refit="f1"`, `n_jobs=2`, forests single-threaded. Grids are docs/03 item 5 **verbatim** (T04 compares `PARAM_GRIDS` against a hard-coded copy of the approved plan and fails on any drift). No grid was altered after seeing test performance; none had to be skipped for technical reasons.

| Model | Approved grid | Candidates × folds = fits | Best parameters | Tuned CV F1 | Recall @best | Precision @best | Accuracy @best | AP @best | ROC-AUC @best | Time |
|---|---|---|---|---|---|---|---|---|---|---|
| Logistic Regression | C ∈ {0.1, 1, 10} × class_weight ∈ {None, balanced} | 6 × 5 = 30 | C=10, class_weight=None | 0.3146 ± 0.0426 | 0.2029 | 0.7120 | 0.9700 | 0.4694 | 0.8961 | 0.63 s |
| Decision Tree | max_depth ∈ {3, 5, 10, None} × min_samples_leaf ∈ {1, 5, 10} × class_weight ∈ {None, balanced} | 24 × 5 = 120 | max_depth=10, min_samples_leaf=10, class_weight=None | **0.7271 ± 0.0442** | 0.6677 | 0.8029 | 0.9831 | 0.7050 | 0.9111 | 2.89 s |
| Random Forest | n_estimators ∈ {100, 200} × max_depth ∈ {5, 10, None} × min_samples_leaf ∈ {1, 5} × class_weight ∈ {None, balanced} | 24 × 5 = 120 | n_estimators=100, max_depth=10, min_samples_leaf=5, class_weight=balanced | 0.6504 ± 0.0352 | 0.7640 | 0.5673 | 0.9721 | 0.6866 | 0.9690 | 49.46 s |

Total tuning time ≈ 52.98 s on the 2-vCPU reference machine. Every artifact records `n_candidates`, `expected_candidates`, `n_fits`, best-parameter membership in the approved grid, best mean CV score, validation-score standard deviations and actual execution time (T04 asserts completeness).

Tuning effects worth noting: the Decision Tree gained +0.059 F1 over its default baseline **by becoming more regularized** (depth cap 10, min 10 samples/leaf); Random Forest chose `balanced` weighting — it raised recall to 0.7640 but halved precision, netting lower F1 at the 0.5 threshold despite the best raw ranking (ROC-AUC 0.9690).

## 7. Best model selection rationale

Approved rule (docs/03 item 6): **1)** highest mean tuned training-CV F1 → **2)** higher mean failure recall on tie → **3)** simpler model (LR < DT < RF). Comparison at 6 decimal places (documented in the record; stricter than exact float equality).

| Rank | Model | Mean CV F1 | Mean CV recall | Simplicity |
|---|---|---|---|---|
| **1 — winner** | Decision Tree | **0.727100** | 0.667744 | 1 |
| 2 | Random Forest | 0.650419 | 0.763973 | 2 |
| 3 | Logistic Regression | 0.314637 | 0.202896 | 0 |

No tie occurred (winner leads by **0.076682** F1), so tie-breakers were not exercised on the real data (they are unit-tested with synthetic tie cases in T04: equal F1 → higher recall wins; still tied → simpler model wins).

**Why the Decision Tree won:** its threshold-style inductive bias matches the synthetic failure rules surfaced by Stage 1 EDA (torque extremes, high tool wear, speed tails); the RF has the best *ranking* (ROC-AUC 0.969) but its `balanced` weighting moves the 0.5-threshold operating point to low precision, hurting F1; the LR cannot express the torque/speed interaction linearly. The winner was **locked before test access**: `model_selection_record.json` (selected algorithm, hyperparameters, rationale, training CV metrics, dataset checksum `dc6630cd…bc8a8e`, split digest `719abfb0…dd522`, seeds, `decision_timestamp_utc = 2026-11-27T08:46:02Z`, `test_partition_accessed_during_training = false`) was written to disk before `ml/evaluate.py` could load a single test row — and `ml/evaluate.py` **refuses to run** without a locked record matching the serialized artifact. Tuned CV scores are model-selection estimates, not independent final evidence — stated in the record itself.

## 8. Final held-out test results

One evaluation of the locked, refit pipeline (`models/best_model.joblib`, sha256 `4e71602d…30bc`) on the untouched test partition, strictly after the lock (docs/03 item 6). Scores from `predict_proba` column **1**, verified against `classes_ = [0, 1]` (never assumed). Nothing was changed afterwards — no threshold, no parameter, no preprocessing, no model.

| Metric | Value |
|---|---|
| Accuracy | 0.9860 |
| Precision (failure) | 0.8333 |
| Recall (failure) | 0.7353 |
| F1 (failure) | 0.7813 |
| Average precision (AP) | 0.7861 |
| ROC-AUC | 0.9057 |
| Test rows | 2,000 (68 failure / 1,932 no-failure) |

Consistency of evidence: tuned CV F1 0.7271 (selection estimate) vs test F1 0.7813 (single unseen-partition draw) — same order of magnitude, consistent with a protocol that did not overfit its selection; the test figure carries ±1.47 pp granularity per single failure (below) and must not be averaged, re-selected upon, or presented as a stable expectation.

## 9. Confusion matrix

Layout `[[TN, FP], [FN, TP]]`, rows = truth, columns = prediction:

| | Predicted no-failure | Predicted failure |
|---|---|---|
| **Actual no-failure** | TN = 1922 | FP = 10 |
| **Actual failure** | FN = 18 | TP = 50 |

- **TP 50** — failures caught (recall 50/68 = 0.7353).
- **FN 18** — failures missed; each one is worth ≈ **1.47 percentage points** of recall (68 test positives), which is why the report quotes this sensitivity explicitly.
- **FP 10** — false alarms out of 60 failure predictions (precision 50/60 = 0.8333); in a maintenance context these cost unnecessary inspections, not missed failures.
- **TN 1922** — correctly left alone.
- Classification report (failure class): precision 0.8333, recall 0.7353, F1 0.7813, support 68; no-failure class: precision 0.9907, recall 0.9948, F1 0.9928, support 1,932. Arithmetic consistency of every derived figure is asserted by T04 without loading test features.

## 10. Feature importance findings

Global **permutation importance** on the full pipeline, computed **after** the lock on the test partition (docs/03 item 7), scoring = failure F1, 10 repeats, seed 42; mean ± std F1 drop per feature; original six feature names preserved.

| Feature | Mean F1 drop | Std |
|---|---|---|
| Air temperature [K] | 0.3845 | 0.0301 |
| Torque [Nm] | 0.3741 | 0.0201 |
| Rotational speed [rpm] | 0.3284 | 0.0353 |
| Tool wear [min] | 0.1829 | 0.0271 |
| Process temperature [K] | 0.1522 | 0.0228 |
| Type | 0.0428 | 0.0105 |

Reading, with the guard-rails stated in the artifact itself: these are **associations with model behaviour, not causes**, and not explanations of individual predictions. Air temperature, torque and rotational speed dominate — consistent with the Stage 1 EDA (temperature shifts, torque–speed coupling r = −0.874, speed tail widening among failures). `Type` scores lowest *for this tree* even though type-L failure rates were ~2× higher: the tree reaches type-L risk through the process variables themselves, so shuffling `Type` is partially recoverable. No SHAP or extra dependency was introduced; importance did not influence model selection (computed post-lock only).

## 11. Saved model artifacts

```
models/
  v1.0.0-20261127-decision_tree-2adf8c63/     # immutable version (winner)
    model.joblib                              # 11,793 bytes; sha256 4e71602d…30bc
    metadata.json                             # complete model card (below)
  v1.0.0-20261127-decision_tree-500a4bd2/     # earlier interrupted run, retained
                                              # (insert-only policy: never overwritten)
  best_model.joblib                           # byte-identical copy of the winner (11,793 B)
  best_model_pointer.json                     # Stage 3 integration pointer + checksums
```

- **Versioning** follows approved A5: `vX.Y.Z-YYYYMMDD-<algorithm>-<run-id>`; `serialize_model` refuses to overwrite an existing version directory (the presence of two version dirs from the interrupted prior session demonstrates the rule working as designed; the pointer identifies the verified winner).
- **Pointer integrity chain:** `best_model_sha256` = `versioned_artifact_sha256` = metadata `artifact.sha256` = `4e71602d78e0c92db959a61845330693d9f9b6d29859f1d2651e8dfa938630bc` (asserted by T04; `ml/predict.py` re-verifies **before every** `joblib.load`, so untrusted external artifacts are never loaded).
- **`metadata.json` contents (all required fields present, T04-asserted):** model version; selected algorithm + display name; selected hyperparameters; feature schema (raw columns, API keys, categorical/numeric split, preprocessing description); target definition (positive class 1 = "Failure"); class ordering (`classes_ = [0, 1]`, positive index 1); decision threshold 0.5 (not tuned on test); risk-band definition with heuristic-only note; training feature ranges (min/median/max for the five numerics); dataset SHA-256 + source; split block (8,000/2,000, seed 42, indices digest); random seeds; cross-validation block (protocol, baseline/tuned F1 means, primary metric); `final_test_metrics` (backfilled once, append-only); dependency versions (Python 3.12.16, numpy 2.1.3, pandas 2.2.3, scikit-learn 1.5.2, joblib 1.5.3, platform); training timestamp `2026-11-27T08:46:02Z`; training duration 63.23 s; artifact path/format/sha256/bytes; selection rationale; six `known_limitations`; and the three explicit flags `test_partition_used_in_fitting/tuning/selection = false`.
- Structured metrics artifacts: `artifacts/stage2/baseline_metrics.json`, `tuned_metrics.json`, `model_selection_record.json`, `test_metrics.json`, `feature_importance.json`, `model_comparison_table.csv`, `oof_baseline_predictions.csv` (8,000 rows: raw position, truth, per-model OOF class + score).

## 12. New-data prediction examples

`python -m ml.predict demo` (actual output; the model loads via the checksum-verified pointer; records are **illustrative and clearly labelled** — no expected class is hardcoded):

```
Loaded model v1.0.0-20261127-decision_tree-2adf8c63 (Decision Tree) via trusted pointer + checksum verification.

== Illustrative prediction records (not real machines; no expected class is hardcoded) ==
- Illustrative A - L-type machine, mid-range readings
  -> No Failure | estimated failure score 0.0004 | band Low (heuristic) | model v1.0.0-20261127-decision_tree-2adf8c63
- Illustrative B - high tool wear + high torque (EDA-risky pattern)
  -> Failure | estimated failure score 1.0000 | band High (heuristic) | model v1.0.0-20261127-decision_tree-2adf8c63
- Illustrative C - H-type machine, mild conditions
  -> No Failure | estimated failure score 0.0004 | band Low (heuristic) | model v1.0.0-20261127-decision_tree-2adf8c63
- Illustrative D - value OUTSIDE the training torque range (warning demo)
  -> Failure | estimated failure score 1.0000 | band High (heuristic) | model v1.0.0-20261127-decision_tree-2adf8c63
  warnings: ['torque=95 is outside the training range [3.8, 76.6] - prediction reliability is
              not guaranteed for out-of-distribution inputs.']

== Invalid-input demonstration (each is rejected with a code) ==
- missing field: rejected -> code=missing_fields | Missing required field(s): tool_wear
- unknown machine type: rejected -> code=unknown_category | machine_type must be one of ['L', 'M', 'H'], got 'X'.
- non-finite torque: rejected -> code=non_finite | torque must be a finite number, got nan.
- wrong type: rejected -> code=invalid_type | air_temperature must be a number, got str ('hot').
- extra field: rejected -> code=unexpected_fields | Unexpected field(s): tool_wear_minutes
  (the contract accepts exactly six fields)
```

Honest terminology is enforced in the payload itself: the score is labelled an *"estimated failure score = model-estimated probability on the synthetic AI4I 2020 benchmark (uncalibrated); not a guaranteed real-world failure probability"*, and the band note states *"the class comes from predict(), not from the band"*. Prediction consistency before/after serialization is proven two ways: T04's independent-refit test (the saved artifact equals a fresh deterministic refit on the full training partition) and the reload-determinism test (two loads give identical class and score).

## 13. Actual automated test results

Command: `python -m pytest tests/ -v` (with `pytest.ini` fixing the rootdir). Actual result from this session's run:

```
======================= 71 passed, 14 warnings in 13.77s =======================
```

(Breakdown verified from the collection output: T01 16 + T02 14 + T03 15 + T04 26 = 71; the 14 warnings are pre-existing matplotlib/pyparsing deprecation notices, no test failures, no skips.)

| Suite | Checks | Coverage (authorization §15 mapping) |
|---|---|---|
| T01 dataset integrity | 16 | file/hash/schema/dtypes/missing/duplicates/class & type counts/label anomalies/encoding/ranges/drift rejection/manifest consistency |
| T02 split & leakage | 14 | allowlist of six, exclusions, header tiling, feature-matrix purity, partition counts & stratification, zero overlap, full coverage, determinism, manifest match, anti-fabrication summary guards |
| T03 baselines & CV | 15 | preprocessor structure (median/most-frequent/OHE-ignore, LR-only scaler), unknown-category tolerance, allowlist feature matrix, shared-fold determinism & stratification, fold coverage, **OOF rows disjoint from test indices**, all four models × 5 folds × 6 metrics, OOF metrics re-derivable from stored predictions, Dummy accuracy trap, confusion-matrix layout/sum, committed artifacts reproduce from the OOF CSV |
| T04 grids/selection/serialization/prediction | 26 | grids verbatim vs docs/03, candidate counts, live GridSearchCV on training subsample, artifact records complete grid execution (n_candidates/fits/time, best params ∈ approved grid), selection record locked & auditable (hashes, timestamps, no-test-access flag), selection rule deterministic + tie-breaker unit tests, serialization round-trip, saved model equals independent training refit, positive-class extraction via `classes_`, metadata completeness, artifact checksum integrity, no-test-partition flags, 8 invalid-input rejections with exact codes, out-of-range warning behaviour, reload determinism, class-from-`predict()`-not-band, test-metrics arithmetic consistency, metadata↔artifact agreement |

Partition discipline in the tests themselves (conftest): every routine model test uses **training-derived** data only (a deterministic stratified 800-row subsample of the training partition, seed 7); test indices are read exclusively for *isolation assertions* (bookkeeping); no test features are ever loaded by any fixture; consistency with test evidence uses only the committed `test_metrics.json` numbers.

## 14. Problems encountered and solutions

1. **Notebook cell `AttributeError` (`transformers_` on an unfitted `ColumnTransformer`)** — caught by the clean-kernel execution; fixed in the committed builder by using the unfitted `.transformers` list (as the T03 helper does), then a `dict()`-of-3-tuples error, fixed with an explicit comprehension. Rebuilt and re-executed: 14 code cells, 0 errors.
2. **Stage 1 report referenced a non-committed script** (`scripts/build_notebook.py`) — recorded as a preflight discrepancy (§2) and resolved functionally by committing `scripts/execute_notebook.py`, which makes every "clean-kernel execution" claim reproducible from inside the repository; the historical report text was left unmodified (it is a point-in-time record).
3. **Console display mangles `Tool wear [min]`** — terminals/transport layers strip the literal `[m` fragment as a false-positive ANSI colour code, so the column *displays* as `Tool wear in]`. Byte-level inspection of `metadata.json`, `feature_importance.json` and `ml/features.py` in this session confirmed the correct names everywhere (`correct_name=True, corrupted_name=False`); code uses centralized name constants, and T01/T04 assert exact names, so no file was affected.
4. **Interrupted prior session left two model versions** (`…-500a4bd2`, `…-2adf8c63`) — treated as evidence that insert-only versioning works; the pointer was verified against the winner's checksums and the earlier directory was deliberately retained rather than deleted.
5. **Nested-parallelism risk during RF tuning** — avoided by construction: 2 outer GridSearchCV workers with single-threaded forests (docs/03 item 5); the full RF grid (120 fits) completed in 49.46 s without oversubscription.
6. **Re-running `ml.data validate`/`split` rewrites manifests with a fresh timestamp** — during Stage 1 preflight this was shown to be the *only* diff (byte-identical otherwise); the committed manifests were restored via `git checkout --` and the split re-run reproduced the identical indices digest `719abfb0…dd522`.

## 15. Remaining scientific and technical limitations

1. **Synthetic benchmark.** AI4I 2020 encodes synthetic failure rules over six variables; nothing here establishes real-plant reliability, and no report/UI may claim it.
2. **Single-partition test estimate.** One 2,000-row draw with 68 positives: recall/F1 move ≈1.47 pp per single failure; the test numbers are one realisation, not a distribution. No confidence intervals are claimed.
3. **Uncalibrated scores.** `predict_proba` is not calibrated; the Decision Tree's leaf-frequency scores are coarse (0.0004 / 1.0000 in the demo). A calibration study (isotonic/Platt fitted on training folds) is future work; until then the terminology stays "model-estimated failure score" with heuristic bands.
4. **Random split only.** No temporal or cross-machine split: future-time and plant-level generalization remain unproven (predefined as future work in docs/03 item 7's optional contiguous-row sensitivity analysis, not executed in Stage 2 core scope).
5. **Six-feature scope.** The reviewer's correction is on record: a process-minus-air temperature feature is *not* automatically redundant for trees (a precomputed interaction can create split points axis-aligned splits on the originals cannot). The approved six-feature core experiment was preserved; adding the derived feature requires a new approved experiment.
6. **Importance ≠ causation; no local explanations.** Permutation importance describes model-level associations only; no individual-prediction explanation is claimed without a validated explainer.
7. **Model size/complexity choice is data-specific.** The winner's margins (F1 gap 0.0767 over RF) are benchmark-specific; re-running on other data may select differently — the pipeline is parameterised to re-run the whole protocol deterministically.
8. **Version portability.** Exact metric values can shift on other library versions; pins + recorded versions (metadata `dependency_versions`) keep the reference environment reproducible; code uses relative paths only (Windows/macOS activation differences documented in README).

## 16. Files created or modified

Created (all inside `workspace/maintain-ai/`):

| Path | Purpose |
|---|---|
| `ml/pipelines.py` | Pipelines, approved grids, scoring set, bounded parallelism, self-checks |
| `ml/train.py` | Training core: shared folds, baselines + OOF, GridSearchCV, selection lock, refit, versioned serialization |
| `ml/evaluate.py` | Single locked test evaluation + post-lock permutation importance |
| `ml/predict.py` | Trusted loading, input validation, risk bands, CLI demo/predict |
| `ml/charts.py` | Charts 13–20 builders (scope-labelled) |
| `artifacts/stage2/baseline_metrics.json` | Per-model fold scores, means/stds, pooled OOF metrics, confusion matrices, classification reports |
| `artifacts/stage2/tuned_metrics.json` | Grids, candidate/fit counts, best params, scores at best, timings |
| `artifacts/stage2/model_selection_record.json` | The pre-test selection LOCK |
| `artifacts/stage2/test_metrics.json` | The single held-out test evaluation |
| `artifacts/stage2/feature_importance.json` | Post-lock permutation importance |
| `artifacts/stage2/model_comparison_table.csv` | Baseline vs tuned comparison table |
| `artifacts/stage2/oof_baseline_predictions.csv` | 8,000-row OOF predictions/scores per model |
| `artifacts/charts/13…20_*.png` | Eight Stage 2 charts (comparison, CV-F1, baseline-vs-tuned, OOF confusion matrices, test confusion matrix, PR, ROC, importance) |
| `models/v1.0.0-20261127-decision_tree-2adf8c63/{model.joblib,metadata.json}` | Immutable winner version |
| `models/v1.0.0-20261127-decision_tree-500a4bd2/{model.joblib,metadata.json}` | Earlier interrupted run (retained, insert-only) |
| `models/best_model.joblib`, `models/best_model_pointer.json` | Stage 3 integration artifact + checksum pointer |
| `notebooks/model_development.ipynb` | Executed Stage 2 notebook (14 code + 16 markdown cells, clean kernel, 0 errors) |
| `scripts/execute_notebook.py` | Clean-kernel notebook executor (resolves the Stage 1 script-reference gap) |
| `scripts/build_stage2_notebook.py` | Committed notebook builder (reproducible authoring) |
| `tests/conftest.py` | Training-derived fixtures; partition-discipline guarantees |
| `tests/test_t03_baselines_cv.py`, `tests/test_t04_grid_selection_serialization.py` | Acceptance tests T03/T04 |
| `MAINTAIN_AI_Stage2_Completion_Report.md` | This report |

Modified: `README.md` (v1.2 — Stage 2 layout, execution instructions, Stage 2 key facts). **Unchanged:** all `docs/`, `contracts/`, `diagrams/`, `data/README.md`, `AGENTS.md`, `START_HERE.md`, all Stage 1 code and artifacts (including the committed Stage 1 notebook).

## 17. Git commit information

Branch `main`, working tree clean after the Stage 2 commits; nothing pushed (no remote exists, per the standing authorization). Stage 2 commits (oldest → newest):

```
da9bdfc Stage 2: ML core modules (pipelines, train, evaluate, predict, charts) and scripts
866d49f Stage 2: training artifacts, serialized model versions and charts 13-20
e2ea985 Stage 2: acceptance tests T03/T04 with training-derived fixtures
0c54e80 Stage 2: executed development notebook and notebook builder
0871980 Stage 2: README v1.2 with reproduction instructions
```

This completion report itself is committed immediately after those five (its hash is visible as the next entry in `git log` — a document cannot contain its own hash). `data/raw/ai4i2020.csv` remains untracked by design (hash-pinned official download; provenance in the committed `artifacts/dataset_manifest.json`); model binaries are tracked (12 KB joblib artifacts with recorded checksums).

## 18. Stage 3 readiness assessment

**READY — awaiting your explicit approval.** Everything Stage 3 needs is in place:

- `models/best_model.joblib` + `best_model_pointer.json` (checksum-verified loading chain already implemented in `ml/predict.py.load_model`).
- `ml/predict.py`'s six-field validation with typed error codes maps directly onto the FastAPI 422 contract (`contracts/predict_request.schema.json`, `additionalProperties: false`); `PredictionError.code` values are ready to become API error codes.
- `ml/pipelines.py` exports the feature schema and canonical raw↔API mapping the request model needs; metadata.json carries training ranges for out-of-range warnings (docs/06 T08) and the risk-band thresholds.
- docs/04's SQLite design + `contracts/schema.sql` await the per-connection `PRAGMA foreign_keys=ON` discipline (T10 will assert it); Stage 3 adds `ml`-external backend code without touching training code or artifacts.

Stage 3 will implement (per docs/04 and the approved plan, nothing more): FastAPI app with `/predict` (validation → prediction → 201 record) and `/predictions` history; SQLite via per-connection foreign-keys pragma; T05–T08 + T10 acceptance tests; no new ML work, no retraining, no frontend (Stage 4).

**STOP: Stage 3 has not been started and will not begin without your explicit approval.**

---

## Appendix — Academic explanations (viva preparation)

The full beginner-friendly explanations (Logistic Regression, Decision Trees, Random Forests, preprocessing, class weighting, precision vs recall, F1, confusion matrices, five-fold CV, GridSearchCV, over/under-fitting, why the DT won, why accuracy misleads, calibration, synthetic-data limits, random-split limits) are embedded in the executed notebook (`notebooks/model_development.ipynb`, section 12) with the evidence inline. One-line versions:

- **LR** — weighted linear score through a sigmoid; fast and interpretable, but one linear boundary cannot express threshold-like failure rules (here: tuned CV F1 0.3146).
- **DT** — axis-aligned threshold questions grown greedily; matches the data's rule structure; regularization (depth 10, leaf 10) prevented overfit (tuned CV F1 0.7271 — the winner).
- **RF** — bootstrap + feature-randomized tree ensemble, averaged votes; best ranking (OOF AP 0.7564) but `balanced` weighting moved its 0.5-threshold operating point and cost F1 (tuned 0.6504).
- **Preprocessing inside folds** — prevents validation-fold statistics from leaking into training; scaling only for LR; OHE `handle_unknown="ignore"` keeps deployment safe.
- **Class weighting** — re-weights the loss for 3.39% positives; chosen per-model inside the grids; no SMOTE anywhere.
- **Precision vs recall / F1** — false-alarm cost vs missed-failure cost; F1's harmonic mean punishes one-sided models; recall is the tie-breaker because missed failures dominate maintenance cost.
- **Confusion matrix** — the four numbers (1922/10/18/50) behind every class metric; FN is the expensive quadrant.
- **Five-fold CV** — five stratified validation rounds on training rows only, identical folds for all models, std exposes instability.
- **GridSearchCV** — exhaustive approved grids × shared folds, refit on F1, recorded side-metrics; bounded parallelism.
- **Over/under-fitting** — the DT's tuned regularization *raised* CV F1 (variance reduction); LR underfit the rule structure.
- **Why accuracy misleads** — the Dummy's 96.61% beats every real model while catching zero failures.
- **Why the DT won** — pre-registered rule on tuned CV F1 (0.7271 vs 0.6504 vs 0.3146), locked before test access; test result consistent, not used for selection.
- **Calibration** — uncalibrated leaf frequencies ≠ true probabilities; honest "estimated score" wording; calibration study future work.
- **Synthetic data / random split** — methodology demonstrated on a public benchmark; real-world and future-time/cross-machine claims require data and validation designs this project deliberately does not have.
