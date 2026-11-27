# MAINTAIN AI | Implementation repository

Version 1.5 — 27 November 2026 | MCA Section C

Status: Stage 1 (dataset validation, data engineering, EDA), Stage 2 (ML core: baselines, five-fold CV, grid search, model selection lock, single held-out test evaluation, serialization, prediction module), Stage 3 (FastAPI backend + SQLite persistence), Stage 4 (React + TypeScript frontend, full-stack integration) and **Stage 5 (approved API enhancements, Batch Assessment, Simulated Monitoring, error-taxonomy and accessibility fixes, performance work, T13/T14/T15) implemented and verified**. Corrections to the Stage 2 report are documented in `reports/stage2_errata_and_verification_notes.md`; the original report is preserved unchanged as a historical record.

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
| pytest / nbformat / nbclient / ipykernel | 9.0.3 / 5.10.4 / 0.10.4 / 7.2.0 (pinned) |
| fastapi / uvicorn / pydantic / python-multipart / httpx (Stages 3/5) | 0.165.0 / 0.44.0 / 2.12.5 / 0.0.31 / 0.28.1 (pinned; Stage 5 security update, see requirements.txt comment) |
| Node.js / npm (Stages 4/5) | 24.22.3 / 11.19.1 |
| Git | 2.47.3 |

## Repository layout (after Stage 5)

```
maintain-ai/
  frontend/         Stage 4/5 React + TypeScript application (Vite, Tailwind,
                    React Router, Recharts, Lucide; Vitest + RTL unit tests,
                    Playwright T09 + axe a11y suite; lazy-loaded routes and
                    charts; Stage 4 screenshots in reports/stage4_screenshots/,
                    Stage 5 screenshots in reports/stage5_screenshots/)
  ml/features.py    canonical six-feature allowlist, raw->API mapping, exclusions
  ml/data.py        BOM-safe loader, schema-drift rejection, integrity validation,
                    deterministic stratified split, manifest writers, CLI
  ml/eda.py         training-partition-only EDA, 12 charts, data summary, CLI
  ml/pipelines.py   Pipeline/ColumnTransformer per algorithm; approved grids; scoring set
  ml/train.py       baselines (shared folds) -> GridSearchCV -> selection LOCK ->
                    refit winner -> versioned serialization; training rows only
  ml/evaluate.py    the SINGLE locked-model test evaluation + permutation importance
  ml/predict.py     checksum-verified model loading (optional base_dir for MODEL_DIR
                    overrides), six-field input validation, risk bands, CLI demo/predict
  ml/charts.py      Stage 2 charts 13-20 (scope-labelled, computed values only)
  backend/app/      Stage 3/5 FastAPI backend:
    main.py           application factory + lifespan (model load, DB init, version registration)
    config.py         documented settings (env / .env; localhost default; no wildcard CORS)
    errors.py         approved {error:{code,message,fields?}} envelope + handlers
    routes/           health, data, model, predictions, artifacts (charts),
                      predict-batch, monitoring-replay routers
    schemas/          strict Pydantic request/response models
    services/         model lifecycle, prediction, batch prediction, replay,
                      data summary, metrics, history/CSV, chart artifacts
    middleware/       bounded-reading request-size enforcement (structured 413)
    db/               per-connection FK pragma, transactions, repositories, schema init
  backend/tests/    Stage 3 acceptance tests T05-T08 + T10, risk bands, contract
                    drift, Stage 5 artifact/batch/replay/size-limit suites (237 total)
  notebooks/analysis.ipynb            executed EDA notebook (Stage 1, 0 errors)
  notebooks/model_development.ipynb   executed Stage 2 notebook (clean kernel, 0 errors)
  artifacts/        dataset_manifest.json, split_manifest.json, data_summary.json,
                    charts_manifest.json (checksum allowlist for the charts API),
                    charts/ (01-20), stage2/ metrics, api/openapi.json export
  models/           best_model.joblib + best_model_pointer.json + immutable
                    vX.Y.Z-YYYYMMDD-<algorithm>-<run-id>/ version directories
  scripts/          execute_notebook.py, build_stage2_notebook.py,
                    export_openapi.py, stage3_preflight.py, run_smoke_test.sh,
                    build_charts_manifest.py, benchmark_performance.py (T14),
                    security_audit.py (T15), clean_install_verification.py (T13)
  reports/          stage reports, errata, preflight records, API usage examples,
                    smoke-test log, T13/T14/T15 JSON reports, stage4+stage5 screenshots
  tests/            T01 dataset integrity, T02 split/leakage, T03 baselines+CV,
                    T04 grids/selection/serialization/prediction (71 checks total)
  contracts/        approved predict_request.schema.json + schema.sql (implemented verbatim)
  data/raw/         official ai4i2020.csv (NOT committed; SHA-256 verified)
  data/runtime/     SQLite runtime databases (git-ignored, created on first start)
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

# 5. Acceptance tests (237 checks: T01-T04 regression + Stage 3 T05-T08, T10,
#    risk bands, contract drift + Stage 5 artifact/batch/replay/size suites)
python -m pytest -v

# 6. Notebooks (clean-kernel re-execution any time)
python scripts/execute_notebook.py notebooks/analysis.ipynb
python scripts/execute_notebook.py notebooks/model_development.ipynb
jupyter lab notebooks/model_development.ipynb   # interactive viewing

# 7. Stage 3 backend
python scripts/export_openapi.py                 # regenerate artifacts/api/openapi.json
python -m uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8000
#   then open http://127.0.0.1:8000/docs (Swagger UI); usage examples in
#   reports/api_usage_examples.md; verbatim smoke-test session in
#   reports/stage3_smoke_test_log.txt; re-run via bash scripts/run_smoke_test.sh

# 8. Stage 4 frontend (separate terminal; keep the backend running)
cd frontend
npm ci                          # or: npm install  (installs pinned deps)
npm run dev                     # http://localhost:5173 (CORS default origin)
#   the app talks to http://127.0.0.1:8000 (override with frontend/.env:
#   VITE_API_BASE_URL, documented in frontend/.env.example)

# 9. Stage 4/5 quality gates (from frontend/)
npm run typecheck               # tsc --noEmit (strict)
npm run lint                    # eslint, zero warnings
npm test                        # 82 Vitest + RTL unit/component tests
npx playwright install chromium # once, if browsers are not cached
npm run test:e2e                # T09 (18 full-stack scenarios) + axe a11y scans
#                                + keyboard/tabs/reduced-motion/responsive checks
#                                (auto-starts backend on a dedicated temp DB
#                                data/runtime/e2e_t09.db and the Vite dev
#                                server; stop dev servers on ports 8000/5173
#                                first)
npm run build                   # production build (dist/, type-checked,
#                                route-level code splitting: 195 kB initial JS)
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

## Stage 3 key facts (from actual runs)

- Backend: FastAPI 0.128.0 application factory with lifespan management; the approved Decision Tree pipeline `v1.0.0-20261127-decision_tree-2adf8c63` is loaded ONCE at startup through the trusted pointer/checksum chain (via `ml.predict.load_model`) — never retrained, never switched to another version; missing/corrupt/incompatible artifacts put the API into an honest `unavailable` state (predict 503) instead of failing the process.
- Endpoints (docs/04 contract, verbatim): GET /api/health, GET /api/data/summary, GET /api/model/metrics, POST /api/predict (201 only after persistence; 422 envelope; 503 model/persistence), GET /api/predictions (limit 1-100 default 20, offset >= 0, machine_failure filter, newest first with id tie-breaker), GET /api/predictions/export (RFC 4180 CSV, attachment filename, formula-injection-sanitized). Batch endpoint deferred per authorization.
- Strict request validation: exactly six fields (`extra=forbid`), L/M/H enum, `strict=True` numbers (booleans and numeric strings rejected), `allow_inf_nan=False`, contract bounds; out-of-training-range values are accepted with explicit reliability warnings and are never clipped.
- SQLite: `contracts/schema.sql` executed verbatim and idempotently; `PRAGMA foreign_keys=ON` on every connection; parameterized SQL; explicit `BEGIN IMMEDIATE` transactions; insert-only `model_versions` registration (restart-safe, never overwritten); prediction history survives restarts; timestamps are fixed-length ISO 8601 UTC with +00:00 offset.
- Analytics endpoints serve the stored Stage 1/2 artifacts with explicit scope labels (full-dataset integrity vs training-only exploratory; CV vs OOF vs held-out test); nothing is recalculated per request; metrics describing a different model version than the active one are refused (503).
- Security/config: `.env.example` documents APP_HOST/APP_PORT/DB_PATH/ARTIFACTS_DIR/MODEL_DIR/ALLOWED_ORIGINS; localhost binding by default; CORS restricted to explicitly configured origins (wildcard rejected at startup, no credentials); no stack traces in responses (structured error envelope only); CSV export sanitized against spreadsheet formula injection.
- Tests: 97 Stage 3 checks (T05-T08, T10, risk-band boundaries, contract drift) + 71 Stage 1/2 regression checks = 168 passing in one run (15.78 s). Live uvicorn smoke test of all 18 scenarios (health, predictions, validation errors, analytics, history, CSV, CORS allow/deny, 404, Swagger UI) recorded verbatim in `reports/stage3_smoke_test_log.txt`.

## Stage 4 key facts (from actual runs)

- Frontend: React 18 + TypeScript (strict) + Vite 5 + Tailwind CSS 3 + React Router 6 + Recharts 2 + Lucide icons; pinned versions, committed `package-lock.json`; runs fully locally (no external fonts, no paid services; Inter is used when locally available with a system sans-serif fallback).
- Typed API client built on the committed OpenAPI schema: one function per contract endpoint, runtime structural validation of responses, per-request AbortController timeout, and a typed error hierarchy (backend-unavailable / timeout / HTTP 422·503 envelope / malformed response). NO retries and NO fabricated fallback data anywhere — POST /api/predict is never double-fired (duplicate-submit prevention).
- Six pages: Overview (KPI tiles + four charts, all numbers from live API artifacts), Failure Prediction (six-field form mirroring the backend contract, score gauge with Low/Moderate/High bands, server warnings, honest 503/422 states), Dataset Analytics (scope-labelled statistics; five-number summaries instead of fabricated histograms), Model Lab (comparison/CV/tuning/final-evaluation/importance tabs; confusion matrix with correct axes; ROC/PR curves documented as unavailable instead of invented), Prediction History (backend pagination, filter, CSV export, details dialog, page-only search clearly labelled), About Project (academic page incl. CORS-not-authentication and body-size clarifications and the preserved interrupted-run uncertainty).
- Accessibility: semantic HTML, skip link, visible focus rings, aria-wired form errors, keyboard-operable tabs/dialog/rows, reduced-motion support, status text always paired with colour, screen-reader chart summaries.
- Tests: 57 Vitest + RTL unit/component tests (fixtures are recorded live responses, used only in isolated tests) + Playwright T09 suite executing all 15 authorized full-stack scenarios against the real backend (temporary SQLite `data/runtime/e2e_t09.db`) and the real Vite server; typecheck, lint (zero warnings) and production build all green; 18 real screenshots in `reports/stage4_screenshots/`; preflight findings in `reports/stage4_preflight_verification.md`.
- Honest-UI rules: predicted class always from the backend's `machine_failure`; No Failure carries a not-a-safety-guarantee disclaimer; out-of-distribution values are accepted and shown with the server's reliability warnings; error/empty/loading states never fabricate data; CSV export preserves the backend's sanitizer and passes only the supported `machine_failure` filter.

## Stage 5 key facts (from actual runs)

- Preflight first (reports/stage5_preflight_verification.md): git state, recomputed model/dataset SHA-256 digests, locked split manifest, chart-artifact manifest, 168 Python + 57 frontend baseline tests, typecheck/lint/build, Playwright T09, live API behaviour and the Stage 4 screenshot reconciliation (18 checklist items ↔ 19 files; item 11 exists at two widths) — all before any implementation.
- Approved API enhancements: (A) read-only `GET /api/artifacts/charts/{name}` serving only the 20 checksummed manifest entries (traversal/encoding/symlink-safe, fixed MIME, structured 404s); (B) CORS now exposes `Content-Disposition` to the same restricted origin list (no wildcard, no credentials — CORS is a sharing policy, not authentication); (C) server-side request-size enforcement via bounded reading that does NOT trust Content-Length — POST /api/predict bodies > 32 KiB and batch uploads > 1 MiB + 64 KiB framing get a structured HTTP 413 `request_too_large` envelope.
- New endpoint — Batch Assessment: `POST /api/predict/batch` (multipart CSV, ≤ 1 MiB, ≤ 1,000 data rows, exactly the six approved headers — missing/extra/duplicate headers rejected) returns row-wise results (row number, inputs, predicted class, failure score, risk band, model version, out-of-range warnings) plus row-level validation errors for invalid rows in the same upload; valid rows are predicted, nothing is persisted; `GET /api/predict/batch/template` serves a labelled sample template that is itself a valid upload.
- New endpoint — Simulated Monitoring: read-only replay (`GET /api/monitoring/replay/meta`, `GET /api/monitoring/replay/{index}`) walks actual TRAINING-partition records in original file order and runs the same pipeline per step; nothing is persisted; the UI carries a permanent SIMULATED DATA label and states that it is not live monitoring, not a chronological history of one machine and not a failure forecast.
- Frontend error taxonomy: unavailable backend, timeout, HTTP 422/503 envelope (model_unavailable / model_incompatible / persistence_error / validation), malformed response and unexpected server errors each surface a distinct, accurate message; after a POST timeout the UI says the outcome is UNKNOWN and directs the user to check History before re-submitting; no automatic retry of any prediction POST; stale results are cleared/marked when a new assessment starts; the API client handles pre-aborted AbortController signals, covers body consumption on CSV download timeouts and validates response shape.
- Dataset Analytics and Model Lab now render the approved chart artifacts through the new endpoint (class/type distributions, torque-vs-speed scatter, temperature-difference analysis) and the ROC/PR/confusion-matrix/permutation-importance evidence from Stage 2 — every chart keeps its recorded scope label (training-only, CV, OOF or held-out); no curve points, bins or records are invented.
- Eight pages: the six Stage 4 pages plus Batch Assessment (drag-and-drop + accessible file input, upload status, results table with filtering, CSV results download re-sanitized against spreadsheet formula injection, template download) and Simulated Monitoring (Start/Pause/Resume/Reset, adjustable speed, current record, measurements, live inference, recent measurements and warning events; requests stop on page unload; no overlapping polls).
- Accessibility: @axe-core/playwright scans of all eight routes plus 360 px and dialog states pass critical/serious WCAG AA checks; contrast tokens adjusted, charts given text alternatives, mobile drawer implements the dialog pattern (focus trap, Escape, focus return), skip link targets a real focus target; keyboard-only navigation, ARIA tabs and reduced-motion covered by dedicated E2E tests. Reported honestly as tested-against-WCAG-AA checks, not a WCAG certification.
- Performance: route-level code splitting + lazy charts reduced the initial JavaScript payload from ~706 kB to 195.31 kB (gzip 62.82 kB) with per-route chunks; achieved by restructuring, not by raising `chunkSizeWarningLimit`; no functionality was removed. T14 measured single-prediction end-to-end p95 latency 7.8 ms against the 1 s target (isolated temp DB, real server, 200 samples after 20 warm-ups) — details in `reports/t14_performance_benchmark.json`.
- T13 clean install (13/13 PASS, `reports/t13_clean_install_verification.json`): fresh copy + fresh venv + pinned pip install + checksum verification + backend startup/prediction/history/CSV export + `npm ci` + typecheck + production build + preview serve, all from scratch. T15 security audit (11 PASS + 2 INFO, zero failed; `reports/t15_security_audit.json`): no secrets in source or git history, parameterized SQL, traversal-proof artifact serving, bounded uploads, restricted CORS, formula-injection sanitization, no stack/path leakage; dependency advisories fixed by compatible pin updates (fastapi 0.165.0, python-multipart 0.0.31, vite 5.4.21, react-router-dom 6.30.6, postcss 8.5.34) with the full suite re-run green.
- Tests after Stage 5: 237 Python (69 new), 82 frontend unit (25 new), 8 Playwright tests covering 18 T09 scenarios + a11y/keyboard/tabs/reduced-motion/responsive; 16-item visual QA checklist captured from the live app into `reports/stage5_screenshots/` (17 files + machine-readable manifest). The scientific-integrity labels (AI4I 2020 synthetic, uncalibrated scores, heuristic risk bands, global importance ≠ individual explanation, interrupted-run uncertainty) are preserved verbatim everywhere.

## Next stages (not started)

Stage 6 (academic report, presentation, viva package) follows the docs/06 stage gate and requires explicit approval. **Nothing beyond Stage 5 exists yet.**
