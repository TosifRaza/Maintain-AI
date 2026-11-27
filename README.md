# MAINTAIN AI | Implementation repository

Version 1.2 — 27 November 2026 | MCA Section C

Status: Stage 1 (dataset validation, data engineering, EDA) and Stage 2 (ML core: baselines, five-fold CV, grid search, model selection lock, single held-out test evaluation, serialization, prediction module) implemented and verified. The planning baseline below is preserved unchanged. No backend, database or frontend code exists yet.

## Planning baseline (unchanged — read in this order)

1. docs/01_Synopsis.md — academic proposal and preliminary literature review.
2. docs/02_SRS_and_PRD.md — requirements and project boundaries.
3. docs/03_ML_Experiment_Plan.md — data, leakage, evaluation and experiments.
4. docs/04_System_Design.md — architecture, API, data model and security.
5. docs/05_UI_UX.md — screens, states and user flows.
6. docs/06_Test_and_Delivery_Plan.md — traceability, tests, schedule and risks.
7. contracts/ — proposed input schema and SQL design; not deployed.
8. diagrams/ — editable Graphviz DOT, SVG and PNG versions.
9. data/README.md — obtain and verify official dataset.
10. AGENTS.md — coding agent rules; START_HERE.md — first execution prompt.

The new baseline supersedes earlier illustrative diagrams where they imply logins, roles, real sensors, or training during prediction. Those are not MVP requirements. No fabricated data or metrics anywhere in the repository.

## Reference environment (verified 27 November 2026)

| Component | Version |
|---|---|
| OS | Linux x86_64 (portable: code uses relative paths only; commands below work on Windows/macOS with the noted activation differences) |
| Python | 3.12.16 |
| pandas / numpy / scikit-learn / joblib / matplotlib | 2.2.3 / 2.1.3 / 1.5.2 / 1.5.3 / 3.9.2 (pinned in requirements.txt) |
| pytest / nbformat / nbclient / ipykernel | 9.0.2 / 5.10.4 / 0.10.4 / 7.2.0 (pinned) |
| Node.js / npm (needed from Stage 4) | 24.22.3 / 11.19.1 (nothing installed yet) |
| Git | 2.47.3 |

## Repository layout (after Stage 2)

```
maintain-ai/
  ml/features.py    canonical six-feature allowlist, raw->API mapping, exclusions
  ml/data.py        BOM-safe loader, schema-drift rejection, integrity validation,
                    deterministic stratified split, manifest writers, CLI
  ml/eda.py         training-partition-only EDA, 12 charts, data summary, CLI
  ml/pipelines.py   Pipeline/ColumnTransformer per algorithm; approved grids; scoring set
  ml/train.py       baselines (shared folds) -> GridSearchCV -> selection LOCK ->
                    refit winner -> versioned serialization; training rows only
  ml/evaluate.py    the SINGLE locked-model test evaluation + permutation importance
  ml/predict.py     checksum-verified model loading, six-field input validation,
                    risk bands (heuristic), CLI demo/predict
  ml/charts.py      Stage 2 charts 13-20 (scope-labelled, computed values only)
  notebooks/analysis.ipynb            executed EDA notebook (Stage 1, 0 errors)
  notebooks/model_development.ipynb   executed Stage 2 notebook (clean kernel, 0 errors)
  artifacts/        dataset_manifest.json, split_manifest.json, data_summary.json,
                    charts/ (01-20), stage2/ (baseline/tuned/selection/test metrics,
                    feature importance, comparison CSV, OOF predictions CSV)
  models/           best_model.joblib + best_model_pointer.json + immutable
                    vX.Y.Z-YYYYMMDD-<algorithm>-<run-id>/ version directories
  scripts/          execute_notebook.py (clean-kernel execution),
                    build_stage2_notebook.py (notebook builder)
  reports/          stage reports and data-quality decisions
  tests/            T01 dataset integrity, T02 split/leakage, T03 baselines+CV,
                    T04 grids/selection/serialization/prediction (71 checks total)
  data/raw/         official ai4i2020.csv (NOT committed; SHA-256 verified)
```

## Reproducible execution

```bash
# 1. Environment (Python 3.12+ recommended; activate per OS)
python -m venv .venv
source .venv/bin/activate            # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt

# 2. Official dataset (once): download per data/README.md, place at data/raw/ai4i2020.csv
#    Expected SHA-256:
#    dc6630cd9b1f0f853922fad78a1b6436570d3f1ec863f1dd5c4340ac56bc8a8e

# 3. Stage 1 pipeline (each command writes a committed artifact)
python -m ml.data validate           # -> artifacts/dataset_manifest.json
python -m ml.data split              # -> artifacts/split_manifest.json (seed 42)
python -m ml.eda build               # -> artifacts/data_summary.json + artifacts/charts/*.png

# 4. Stage 2 ML pipeline (training rows only; writes artifacts/stage2/ + models/)
python -m ml.train run              # baselines -> GridSearchCV -> selection lock ->
                                    # refit winner -> versioned best_model.joblib
python -m ml.evaluate run           # the SINGLE locked-model test evaluation +
                                    # permutation importance (refuses without the lock)
python -m ml.predict demo           # prediction CLI demonstration (labelled examples)

# 5. Acceptance tests (71 checks: T01 + T02 + T03 + T04)
python -m pytest tests/ -v

# 6. Notebooks (clean-kernel re-execution any time)
python scripts/execute_notebook.py notebooks/analysis.ipynb
python scripts/execute_notebook.py notebooks/model_development.ipynb
jupyter lab notebooks/model_development.ipynb   # interactive viewing
```

Everything is deterministic: the split seed is 42, the dataset checksum is asserted at load, `make_stratified_split` re-run twice produces identical indices (verified by tests), all five CV folds are shared across all models and the grid search, and the model selection rule is a pure function of the tuned CV results (verified by tests). Relative paths only; no machine-specific configuration is required.

## Stage 1 key facts (from actual runs)

- Official file: 10,000 rows x 14 columns; SHA-256 verified against the UCI archive file.
- 0 missing values, 0 exact duplicate rows, 0 duplicate six-feature vectors.
- Target: 9,661 no-failure / 339 failure (3.39%); types L 6,000 / M 2,997 / H 1,003.
- 27 documented label anomalies (18 RNF-with-no-failure, 9 failure-without-flag) preserved verbatim.
- Stratified 80/20 split, seed 42: train 8,000 (271 failures) / test 2,000 (68 failures); zero overlap; deterministic.
- EDA is training-partition-only; the test partition is locked in the split manifest until Stage 2's final evaluation.

## Stage 2 key facts (from actual runs)

- Protocol: StratifiedKFold(5, shuffle=True, random_state=42), five precomputed folds shared by every model and the grid search; preprocessing fitted inside each fold; bounded parallelism (2 workers, single-threaded forests).
- Baseline CV F1 (failure class, mean ± std): Dummy 0.0000 ± 0.0000 (96.61% accuracy, zero failures caught — the accuracy trap), Logistic Regression 0.3131 ± 0.0503, Decision Tree 0.6685 ± 0.0236, Random Forest 0.6441 ± 0.0612.
- Tuned (GridSearchCV, refit=f1, approved docs/03 grids: 6/24/24 candidates = 30/120/120 fits): LR 0.3146 ± 0.0426 (C=10, no weighting); Decision Tree 0.7271 ± 0.0442 (depth 10, min leaf 10, no weighting); Random Forest 0.6504 ± 0.0352 (100 trees, depth 10, leaf 5, balanced).
- Winner by the approved rule (highest tuned CV F1 -> recall tie-break -> simplicity): **Decision Tree**, locked in `artifacts/stage2/model_selection_record.json` BEFORE any test access; runner-up F1 gap 0.0767.
- Final held-out test (exactly once, after the lock): accuracy 0.9860, precision 0.8333, recall 0.7353, F1 0.7813, AP 0.7861, ROC-AUC 0.9057; confusion matrix [[TN 1922, FP 10], [FN 18, TP 50]]; 68 test failures — one missed failure ≈ 1.47 pp of recall.
- Serialized as `v1.0.0-20261127-decision_tree-2adf8c63` (insert-only; checksum in `models/best_model_pointer.json`; byte-identical `models/best_model.joblib` for Stage 3).
- Prediction module: checksum-verified loading, six-field contract validation with typed error codes, out-of-range warnings, heuristic risk bands; class always from `predict()`, never from the band.

## Next stages (not started)

Stage 3 (FastAPI backend + SQLite) will load `models/best_model.joblib` via the pointer file and reuse `ml/predict.py` validation and `ml/pipelines.py` schema definitions. Stage 4 (frontend), Stage 5 (QA/enhancements) and Stage 6 (academic deliverables) follow docs/06 stage gates. **Nothing beyond Stage 2 exists yet.**
