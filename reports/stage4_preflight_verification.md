# MAINTAIN AI — Stage 4 preflight verification record

Executed 2026-11-27 before any frontend implementation, per Stage 4
authorization section 2. Every finding below is an actually executed command
or request; nothing is assumed from Stage 3 documentation alone.

## 1. Repository state

- Branch: `main`; working tree clean at the start of Stage 4.
- HEAD: `5804fed` "Stage 3: completion report (16 sections + viva explanations)".
- History: 3 Stage 3 commits (preflight+errata, backend, report) on top of
  Stage 2 and Stage 1 commits. No tags. No remote configured (never pushed).

## 2. Backend and ML regression

- `python -m pytest -q` → **168 passed, 14 warnings in 15.58 s**
  (T01–T04 dataset/ML regression 71 checks + Stage 3 T05–T08, T10, risk
  bands, contract drift 97 checks). Re-run before implementation began.

## 3. Live server verification

- `python -m uvicorn backend.app.main:create_app --factory --host 127.0.0.1
  --port 8000` started cleanly. Startup log (verbatim):
  `Active model loaded: v1.0.0-20261127-decision_tree-2adf8c63 (Decision
  Tree), checksum-verified at startup`, `model_versions rows: 1`,
  `database=ready`.
- `GET /api/health` → `status:"ok"`, `model_loaded:true`,
  `model_version:v1.0.0-20261127-decision_tree-2adf8c63`, `database:"ready"`.
- All six contract endpoints exercised with real requests; responses captured
  verbatim and copied to `frontend/tests/fixtures/*.live.json`
  (data summary, model metrics, predict 201, predictions list, CSV export).
  `POST /api/predict` returned HTTP 201 with `prediction_id: 1` and the
  honest terminology/warning fields; `GET /api/predictions/export` returned
  `text/csv; charset=utf-8` with `content-disposition: attachment`.
- OpenAPI 3.1.0 schema served at `/openapi.json` listing exactly the six
  contract paths; Swagger UI `/docs` returns HTTP 200.

## 4. Model identity and artifact integrity

- `models/best_model_pointer.json`: version
  `v1.0.0-20261127-decision_tree-2adf8c63`, algorithm `decision_tree`.
- Recomputed SHA-256 of `models/v1.0.0-...-2adf8c63/model.joblib` and of
  `models/best_model.joblib` — **both match** the pointer's recorded digests
  (`4e71602d78e0…8630bc`); `best_model.joblib` is byte-identical to the
  versioned artifact. Metadata identifies the same version with the approved
  hyperparameters (max_depth 10, min_samples_leaf 10, no class weighting).
- The active model is therefore the approved Stage 2 Decision Tree. No
  retraining, re-evaluation or model switch is performed in Stage 4.

## 5. Persistence across backend restart

- Prediction `id: 1` created above survived a full server stop
  (`pkill uvicorn`) and restart: `GET /api/predictions` →
  `total: 1, ids: [1]`. SQLite persistence is confirmed by observation.

## 6. Chart artifacts and numerical data availability

`GET /api/data/summary` returns 20 chart **file names only**; the API response
states explicitly: `charts_note: "PNG file names under artifacts/charts (file
names only)."`. **The backend does not serve chart images over HTTP**, and a
Vite dev server cannot read files outside `frontend/public/`. Local PNG paths
are therefore not directly accessible to the browser — verified, not assumed.

Structured numerical data that IS available through the approved API contract
and that the frontend charts are built from:

| Frontend visualization | API source (verified fields) |
|---|---|
| Class composition donut | `data_summary.class_counts.full_dataset` (9661/339) |
| Machine type distribution | `data_summary.training_partition.type_counts` (L/M/H) |
| Failure frequency by type | `training_partition.failure_rate_by_type` (rates + counts) |
| Tuned CV F1 comparison | `model_metrics.tuned_cv.*.best_mean_cv_f1` (+ baseline CV) |
| Metric comparison grouped bars | `tuned_cv.*.mean_cv_*_at_best` (6 metrics × 3 models) |
| Per-fold CV detail | `baseline_cv.*.fold_scores` (5 folds × 6 metrics) |
| Final held-out metrics + confusion matrix | `heldout.metrics`, `heldout.confusion_matrix`, `confusion_counts` |
| Per-model pooled OOF metrics/matrices | `oof.*.oof_metrics`, `oof_confusion_matrix` |
| Feature importance bars | `feature_importance.features` (mean/std F1 drop) |
| Correlation heatmap | `training_partition.correlation_pearson` (6×6 Pearson matrix) |
| Five-number feature summaries | `training_partition.descriptive_stats` (min/q1/median/q3/max) |
| Feature-by-class comparison | `training_partition.feature_stats_by_class` |
| Temperature-difference analysis | `training_partition.temperature_difference` (+ by_class) |
| Torque–speed relationship | `training_partition.torque_vs_speed_pearson_r` (r = −0.8741) |
| Split information | `data_summary.split` (8000/2000, seed 42, overlap 0) |
| Source/citation | `data_summary.source` (UCI AI4I 2020, DOI, CC BY 4.0, SHA-256) |

Chart types whose required source data is **not** available through the
approved API contract (documented in the UI as such, never fabricated):

- Pixel histograms of feature distributions (no bin counts served; only
  five-number summaries → the UI renders honest five-number summary bars,
  clearly labelled, not histograms).
- Torque-vs-rotational-speed scatter (no individual records served; the UI
  shows the verified Pearson r and grouped class means instead).
- ROC / precision-recall curves (only scalar ROC-AUC / AP are served; no
  curve point arrays exist in the Stage 2 artifacts or API). The UI displays
  the scalar metrics and links to the repository PNG artifacts for offline
  review.

Per the authorization, adding a narrowly scoped read-only chart-serving
endpoint would require approval before changing the API contract; Stage 4
therefore makes **no backend change** and documents this as the proposed
future enhancement (see Stage 4 report, limitations).

## 7. Explicit clarifications recorded (as required)

- **CORS**: the backend's `ALLOWED_ORIGINS` enforcement (default
  `http://localhost:5173,http://127.0.0.1:5173`) is a *browser-enforced
  cross-origin sharing policy*. It is not authentication, not authorization
  and not comprehensive access control; non-browser clients can still call
  the API. Documented on the About page and in the Stage 4 report.
- **Request body size**: the six-field strict JSON schema constrains the
  *shape* of the body; it does not itself impose an HTTP request body size
  limit. Uvicorn's default limits (no built-in max body size beyond header
  limits) apply; the schema's `extra=forbid` rejects *additional fields*, not
  oversized payloads. Documented as a limitation; no claim that the schema
  enforces a size cap.
- **Interrupted training run / single-evaluation evidence**: the Stage 2
  selection record locks the winner on training-CV evidence, but the number
  of model version directories alone does not conclusively prove how the
  interrupted earlier run interacted with the held-out partition. This
  uncertainty is preserved verbatim in
  `reports/stage2_errata_and_verification_notes.md` and is restated on the
  About page and in the Stage 4 report; Stage 4 adds no claim that resolves
  it and performs no retraining/re-evaluation that could.

## 8. Integration blockers

None blocking. Two constraints are handled without backend changes:
(a) chart images are not HTTP-served → all visualizations are built from the
structured numerical fields listed above, with unavailable chart types
explicitly documented in the UI; (b) Vite default port 5173 already matches
the backend's default `ALLOWED_ORIGINS`, so no configuration change is
required for local full-stack operation.

## 9. Environment capability checks (executed)

- Node.js 24.22.3 / npm 11.19.1 present; npm registry reachable
  (`npm ping` OK).
- No local Inter font (`fc-list` count 0) → system sans-serif fallback stack
  used, no external fonts bundled (per authorization).
- Playwright chromium browsers present in the local cache → browser E2E
  automation is feasible in this environment.
- Live API responses for all six endpoints copied unchanged into
  `frontend/tests/fixtures/` for isolated unit tests. Fixtures are recorded
  *actual* responses used only by tests — never wired as production fallback
  data.
