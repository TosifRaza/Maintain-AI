# MAINTAIN AI | Implementation repository

Version 1.1 — 27 November 2026 | MCA Section C

Status: Stage 1 (dataset validation, data engineering, EDA) implemented and verified. The planning baseline below is preserved unchanged. No model training has been performed; no test results exist yet.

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

## Stage 1 layout

```
maintain-ai/
  ml/features.py    canonical six-feature allowlist, raw->API mapping, exclusions
  ml/data.py        BOM-safe loader, schema-drift rejection, integrity validation,
                    deterministic stratified split, manifest writers, CLI
  ml/eda.py         training-partition-only EDA, 12 charts, data summary, CLI
  notebooks/analysis.ipynb   executed EDA notebook (clean-kernel run, 0 errors)
  artifacts/        dataset_manifest.json, split_manifest.json, data_summary.json, charts/
  reports/          stage reports and data-quality decisions
  tests/            acceptance tests T01 (dataset integrity), T02 (split/leakage)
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

# 4. Acceptance tests (30 checks: T01 + T02)
python -m pytest tests/ -v

# 5. Notebook
jupyter lab notebooks/analysis.ipynb
```

Everything is deterministic: the split seed is 42, the dataset checksum is asserted at load, and `make_stratified_split` re-run twice produces identical indices (verified by tests). Relative paths only; no machine-specific configuration is required.

## Stage 1 key facts (from actual runs)

- Official file: 10,000 rows x 14 columns; SHA-256 verified against the UCI archive file.
- 0 missing values, 0 exact duplicate rows, 0 duplicate six-feature vectors.
- Target: 9,661 no-failure / 339 failure (3.39%); types L 6,000 / M 2,997 / H 1,003.
- 27 documented label anomalies (18 RNF-with-no-failure, 9 failure-without-flag) preserved verbatim.
- Stratified 80/20 split, seed 42: train 8,000 (271 failures) / test 2,000 (68 failures); zero overlap; deterministic.
- EDA is training-partition-only; the test partition is locked in the split manifest until Stage 2's final evaluation.

## Next stages (not started)

Stage 2 (ML core) will use `ml/train.py` and `ml/evaluate.py` per docs/03; the test partition stays untouched until the winner is locked. Stage 3 (backend), Stage 4 (frontend), Stage 5 (QA/enhancements) and Stage 6 (academic deliverables) follow docs/06 stage gates.
