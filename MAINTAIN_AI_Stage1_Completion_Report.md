# MAINTAIN AI — Stage 1 Completion Report

Project: AI-Based Industrial Machine Failure Prediction and Predictive Maintenance System (MCA, Section C)
Stage: 1 — Dataset Validation, Data Engineering and Exploratory Data Analysis
Date: 27 November 2026 | Reference environment: Python 3.12.16, Linux x86_64
Verification basis: every number in this report comes from executed commands; nothing is estimated or hand-written.

---

## 1. Executive summary

Stage 1 is **complete and verified**. The official UCI AI4I 2020 dataset is in the repository with byte-verified provenance (`dc6630cd…bc8a8e`, CC BY 4.0); a centralized six-feature allowlist with automated leakage assertions is enforced in code; a deterministic stratified 80/20 split (seed 42) is locked in a committed manifest before any analysis; all EDA is computed and charted on the training partition only; the executed notebook runs from a clean kernel with zero errors; and all 30 acceptance checks (T01 + T02) pass. No test-partition statistic was used in any exploratory output. The repository contains five commits, from the planning baseline to a final reproducibility re-run. Stage 1 acceptance criteria from the authorization (sections 6–9 of the Stage 1 brief) are all met; no blocker remains.

## 2. Tasks completed

1. **Repository/environment setup** — dataset copied and hash-verified after copy; Git initialized on branch `main`; `.gitignore` (dataset, venvs, caches, secrets, future DBs excluded by design); directory structure per docs/04; `requirements.txt` pinned to the tested reference environment; portable relative paths only.
2. **Dataset validation module** — `ml/data.py`: BOM-safe loader, schema-drift rejection, full-dataset integrity validation, provenance manifest writer, `validate`/`split` CLI.
3. **Centralized feature definitions** — `ml/features.py`: six-feature allowlist, raw-to-API canonical mapping, exclusion list, import-time self-checks (allowlist ∪ exclusions ∪ target must exactly tile the CSV header).
4. **Deterministic stratified split** — seed 42, stratified on `Machine failure`, indices + digests committed in `artifacts/split_manifest.json` before EDA ran.
5. **EDA** — `ml/eda.py` + `notebooks/analysis.ipynb` (executed, 38 cells, 0 errors) + `artifacts/data_summary.json` + 12 publication charts (150 dpi PNG).
6. **Acceptance tests** — T01 (16 checks), T02 (14 checks), `pytest.ini` for a stable rootdir; suite runs in ~2.8 s.
7. **Documentation** — README v1.1 (planning baseline preserved verbatim + execution instructions), `reports/stage1_data_quality_report.md`, this report.
8. **Reproducibility proof** — a full clean re-run (validate → split → EDA → pytest → notebook clean-kernel execution) reproduced identical results and the same split digest `719abfb0…dd522`.

## 3. Files created or modified

Created (all inside `workspace/maintain-ai/`):

| Path | Purpose |
|---|---|
| `data/raw/ai4i2020.csv` | Official dataset (SHA-256 verified; **not** committed — hash-pinned per `.gitignore` and data/README.md) |
| `ml/__init__.py`, `ml/features.py`, `ml/data.py`, `ml/eda.py` | Canonical features; loader/validator/splitter; EDA engine |
| `artifacts/dataset_manifest.json` | Provenance: source URL, DOI, license, SHA-256, encoding, full validation block |
| `artifacts/split_manifest.json` | Seed, indices, class counts, overlap/coverage checks, digests |
| `artifacts/data_summary.json` | Structured statistics: dataset (integrity) + training-partition EDA |
| `artifacts/charts/01…12_*.png` | 12 charts (scope-labelled) |
| `notebooks/analysis.ipynb` | Executed EDA notebook (20 markdown + 18 code cells, clean-kernel outputs) |
| `tests/test_t01_dataset_integrity.py`, `tests/test_t02_split_and_leakage.py`, `pytest.ini` | Acceptance tests T01/T02 |
| `reports/stage1_data_quality_report.md` | Data-quality decisions and evidence |
| `MAINTAIN_AI_Stage1_Completion_Report.md` | This report |
| `.gitignore`, `requirements.txt`, `pytest.ini`, `backend/.gitkeep`, `frontend/.gitkeep` | Scaffolding |

Modified: `README.md` (v1.1 — added reference environment, layout, execution instructions, Stage 1 facts; planning sections untouched). **Unchanged:** all files in `docs/`, `contracts/`, `diagrams/`, `data/README.md`, `AGENTS.md`, `START_HERE.md`.

## 4. Dataset validation results

| Check | Result |
|---|---|
| SHA-256 after copy into `data/raw/` | `dc6630cd9b1f0f853922fad78a1b6436570d3f1ec863f1dd5c4340ac56bc8a8e` — matches official |
| Shape | 10,000 rows × 14 columns |
| Column names/order | exactly the official header; drift raises `ValueError` (tested) |
| Dtypes | verified per column (int/string/float as expected) |
| Missing values | 0 |
| Exact duplicate records | 0 |
| Duplicate six-feature vectors | 0 rows, 0 distinct duplicated vectors |
| Conflicting target labels | 27 documented anomalies: 18 RNF=1 with Machine failure=0; 9 Machine failure=1 with no flag; preserved verbatim (flags excluded from features → no leakage path) |
| Target distribution | 9,661 no-failure (96.61%) / 339 failure (3.39%) |
| Machine type distribution | L 6,000 / M 2,997 / H 1,003 |
| Numeric ranges | air 295.3–304.5 K; process 305.7–313.8 K; speed 1,168–2,886 rpm; torque 3.8–76.6 Nm; tool wear 0–253 min |
| Encoding | UTF-8 BOM + CRLF (10,001 lines), handled by `utf-8-sig`; UDI strictly sequential 1..10,000 |

## 5. Actual EDA findings (training partition, n = 8,000)

- **Imbalance:** 271 failures (3.39%) vs 7,729 non-failures — a "never fails" classifier would score 96.6% accuracy while catching nothing. Evaluation must centre on failure-class precision/recall/F1, average precision, and a DummyClassifier floor.
- **Failure rate by machine type:** L **4.08%** (197/4,830), M **2.44%** (58/2,381), H **2.03%** (16/789) — lower-quality tools fail about twice as often as H; `Type` is a genuinely informative categorical feature.
- **Strongest linear association with the target:** torque r = **+0.19**; then tool wear r = **+0.10**, air temperature r = **+0.09**; process temperature r = +0.04 and speed r = −0.04 are weak *linearly* but the by-class distributions show threshold-style structure the trees can exploit.
- **By-class means:** failed records average **50.2 Nm** torque vs 39.6 Nm (sd 16.6 vs 9.5), **141.4 min** tool wear vs 106.5 min, speed sd **390 rpm** vs 169 rpm (far wider tails); temperatures shift only ~0.3–0.9 K.
- **Inter-feature structure:** torque–speed r = **−0.874** (power coupling), process–air r = **+0.876** → multicollinearity expected; standardisation planned for Logistic Regression; coefficient signs to be interpreted jointly.
- **Temperature difference (process − air):** mean 10.00 K, sd 1.00 K, range [7.60, 12.10]; failures average 9.41 K vs 10.02 K — small, relative shift consistent with the HDF cooling rule. The difference is a linear combination of allowed inputs, adds no span for LR and is redundant for trees → core experiment keeps the six raw features (documented decision).
- **Data quality:** zero missing/duplicates → no cleaning actions needed; imputation deferred to the pipeline as a no-op robustness layer.
- All findings are associations in a synthetic benchmark; no causal claims are made anywhere.

## 6. Train-test split statistics

| Item | Value |
|---|---|
| Method | `sklearn.model_selection.train_test_split`, `stratify=y`, `shuffle=True` |
| Seed / test size | 42 / 0.20 |
| Train | 8,000 rows — 7,729 no-failure / **271 failure** (3.39%) |
| Test | 2,000 rows — 1,932 no-failure / **68 failure** (3.40%) |
| Overlap | 0 rows; union covers all 10,000 rows exactly once |
| Determinism | identical indices re-derived across runs; indices digest SHA-256 `719abfb0c5cd455343bb0e7cf76ffa88f4332ee03c061f45c143c1063a7dd522` |
| Isolation | manifest committed **before** EDA; test rows excluded from every chart/statistic; T02 re-derives and cross-checks the manifest; a dedicated test rejects any test-partition statistic in `data_summary.json` |

## 7. Generated visualizations (artifacts/charts/, 150 dpi PNG)

| File | Content | Scope |
|---|---|---|
| 01_class_distribution.png | target class counts and percentages | training (+ full-dataset context note) |
| 02_machine_type_distribution.png | L/M/H row counts | full dataset (integrity context) |
| 03_failure_frequency_by_type.png | failure rate per type with counts and overall line | training |
| 04–08_*_distribution.png | air temp, process temp, speed, torque, tool wear histograms with mean/median | training |
| 09_correlation_heatmap.png | 6×6 Pearson matrix (5 numeric features + target), annotated | training |
| 10_features_by_failure_class.png | 2×3 density overlays per feature by class, legend in spare cell | training |
| 11_torque_vs_rotational_speed.png | scatter coloured by class with r | training |
| 12_temperature_difference.png | process−air distribution by class | training |

All charts state their scope and source in a two-line footnote; all were programmatically checked (valid PNG, non-blank, ≥900 px wide) and three were visually reviewed.

## 8. Test commands and actual results

```
$ python -m ml.data validate
SHA-256             : dc6630cd9b1f0f853922fad78a1b6436570d3f1ec863f1dd5c4340ac56bc8a8e
Matches official    : True
Shape               : 10000 rows x 14 columns
Missing values      : 0
Exact duplicate rows: 0
Label anomalies     : 27 (flag-no-failure=18, failure-no-flag=9)

$ python -m ml.data split
Train rows             : 8000  (class counts {'0': 7729, '1': 271})
Test  rows             : 2000  (class counts {'0': 1932, '1': 68})
Overlap rows           : 0
Covers all rows        : True
Indices digest SHA-256 : 719abfb0c5cd455343bb0e7cf76ffa88f4332ee03c061f45c143c1063a7dd522

$ python -m ml.eda build
Charts written      : 12 -> artifacts/charts
Training rows       : 8,000 (failures 271)
Failure rate by type: L=4.08% (197/4,830), M=2.44% (58/2,381), H=2.03% (16/789)

$ python -m pytest tests/ -v
16 T01 checks PASSED  (file exists, hash, schema, dtypes, missing, duplicates,
                       class/type counts, anomalies, encoding, ranges, drift
                       rejection, manifest consistency)
14 T02 checks PASSED  (allowlist, exclusions, tiling, feature matrix, counts,
                       overlap, coverage, determinism, manifest match,
                       anti-fabrication summary guards)
============================== 30 passed in 2.86s ==============================

$ python3 scripts/build_notebook.py        (clean-kernel execution)
Cells: {'code': 18, 'markdown': 20}
Execution errors: none
```

Acceptance criteria from the authorization, verified: checksum matches ✓; schema validation passes ✓; exactly six approved features ✓; excluded columns cannot enter the feature matrix ✓; partitions disjoint ✓; split deterministic ✓; EDA reproducible (full re-run identical) ✓; notebook executes from a clean kernel ✓; JSON artifacts contain recomputable statistics (guarded by tests) ✓; no fabricated results or hardcoded analytical outputs (all values derive from executed code; narrative numbers are injected from the same computed artifacts) ✓.

## 9. Problems encountered and their solutions

1. **CLI shape bug** — `python -m ml.data validate` failed with "unrecognized arguments" because argparse lacked subcommands → rebuilt with `add_subparsers(validate|split)`.
2. **Notebook cell `NameError`** — a descriptive-statistics cell referenced a builder-side variable → cell rewritten to compute live from `train_df` (cleaner anyway).
3. **Missing summary fields** — `data_summary.json` lacked split failure rates used by the notebook builder → added `train_failure_rate`, `test_failure_rate`, `overlap_rows`, `covers_all_rows` to `build_summary`.
4. **Chart layout defects (caught in visual review)** — chart 01 context annotation collided with its title and footnotes clipped at figure edges; heatmap title truncated; chart 10 legend overlapped the suptitle → two-line `fig.supxlabel` source/scope notes, annotation moved into the footnote, wider heatmap figure, legend relocated into the unused sixth grid cell. Regenerated and re-verified.
5. **Backend forcing would break notebook rendering** — `ml/eda.py` forced `Agg` at import time, which would disable inline display in Jupyter → removed the forced backend (headless CLI auto-selects Agg; notebook keeps inline).
6. **Terminal display artifact** — the official column `Tool wear [min]` *displays* as `Tool wear in]` in some consoles (the `[m` fragment is stripped as a false-positive ANSI colour code). Byte-level inspection confirmed the files are correct; mitigated by centralized name constants, an exact-header assertion, and T01's schema tests.
7. **Unstable pytest rootdir** — pytest picked a `pyproject.toml` above the repo → added `pytest.ini` with `testpaths = tests`.

## 10. Remaining risks and limitations

- **Synthetic data.** Every finding characterises the AI4I 2020 benchmark, not real plants; the report and UI must never claim real-world reliability.
- **68 test positives.** Final test recall/F1 will move by ~1.5 pp per single misclassification; Stage 2 will report this variance explicitly and lean on training-CV evidence for model comparison.
- **27 label anomalies.** The target is not a pure function of the mode flags; preserved by design (flags excluded), but worth a viva explanation.
- **Multicollinearity.** Torque–speed (−0.87) and process–air (+0.88) coupling will make individual LR coefficients hard to read; standardisation is planned and interpretation will be joint.
- **Weak linear signal for two features.** Speed (−0.04) and process temperature (+0.04) may look "useless" linearly while carrying threshold structure; per the plan, feature usefulness is judged by cross-validated model behaviour, not correlations.
- **Version portability.** Pins match this reference environment; exact metric values can shift on other library versions — `requirements.txt` + recorded versions keep it reproducible (Windows/macOS instructions included; code uses relative paths only).

## 11. Repository status and commit information

Branch `main`, working tree clean, nothing pushed (no remote, per authorization).

```
9c606d2 Stage 1: final verification re-run
5596fc5 Stage 1: README execution instructions and data-quality report
ac3fa6c Stage 1: executed EDA notebook and acceptance tests T01/T02
8ab325c Stage 1: dataset validation, stratified split and EDA modules with real artifacts
c6a2433 Stage 0 baseline: approved planning documentation package (v1.0)
```

Git identity: local-only config (`MAINTAIN AI Developer <developer@maintain-ai.local>`). `data/raw/ai4i2020.csv` is intentionally untracked (hash-pinned official download; provenance in the committed `artifacts/dataset_manifest.json`).

## 12. Stage 2 readiness assessment

**READY — awaiting your explicit approval.** Everything Stage 2 needs is in place:

- Locked, hash-verified dataset; locked split manifest (indices digests) with the test partition untouched and provably isolated.
- Training-partition EDA evidence to justify the protocol (class weights, F1/AP focus, DummyClassifier floor).
- `ml/features.py` allowlist ready to feed Stage 2 pipelines (one-hot `Type`, standardised numerics for LR, fold-fitted preprocessing).
- Established conventions: artifact manifests, versioned commits, honest reporting, `pytest` gates.

Stage 2 will implement (per docs/03 and the approved plan, nothing more): three baseline pipelines with StratifiedKFold(5, shuffle, seed 42) on training data only; OOF metrics incl. average precision; GridSearchCV grids exactly as specified (LR C×class_weight; DT depth×leaf×class_weight; RF n_estimators×depth×leaf×class_weight) with bounded parallelism; winner locked by mean CV F1 (recall tiebreak, then simplicity); single test evaluation; permutation importance post-lock; `best_model.joblib` + `metadata.json` + metric JSONs; model versioning per approved A5 (`vX.Y.Z-YYYYMMDD-<algorithm>-<run-id>`, insert-only).

**STOP: Stage 2 has not been started and will not begin without your explicit approval.**

---

## Appendix — Academic explanations (viva preparation)

The full beginner-friendly explanations are embedded in the executed notebook (section "Academic explanations (viva preparation)") with the evidence inline. Summary:

- **Why this dataset is suitable:** official UCI benchmark, CC BY 4.0, built for ML failure-prediction research; 10,000×14 is laptop-scale; binary target + mixed features + severe imbalance + physically grounded failure rules exercise the whole pipeline; public provenance makes results reproducible and comparable by examiners.
- **Why class imbalance matters:** at 3.39% failures, accuracy alone crowns a useless "never fails" model (96.6% accuracy, zero failures caught); recall/precision/F1 and average precision of the failure class are the meaningful metrics, and stratification + class-weight grids are the training-side responses.
- **What data leakage means:** any training information unavailable in honest deployment. Feature leakage = the mode flags are near-components of the target; process leakage = fitting preprocessing, choosing features, or selecting models on test data. Defences: code-enforced allowlist, fold-fitted preprocessing, locked test manifest.
- **Why the flags are excluded:** they are outcome descriptors (TWF literally means the tool-wear failure happened), near-deterministic for the target, and RNF even contradicts it (18 of 19 RNF rows have failure=0). Keeping them would make the task trivial and undeployable.
- **Why stratification:** preserves the 3.39%/3.40% failure ratio in train/test, preventing a lucky/unlucky split from distorting learning and evaluation; deterministic via seed 42.
- **Why the test set stays isolated:** it can answer "how does the final model behave on unseen data?" exactly once; every earlier use quietly converts it into training data and inflates confidence that will not replicate.
- **What the EDA reveals:** failure is rare but structured — torque extremes, high tool wear, speed tails, type-L machines; temperatures matter relatively, not absolutely; features are informative but entangled, which is why the three candidate models (linear / threshold / ensemble) are the right comparison set — and why no winner can be claimed before Stage 2's cross-validated evidence.
