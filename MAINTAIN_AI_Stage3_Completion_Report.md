# MAINTAIN AI — Stage 3 Completion Report: Backend and Database Development

**Date:** 2026-11-27 | **Scope:** Stage 3 only (FastAPI backend + SQLite). Stage 4 (frontend) NOT started.
**Verification basis:** every number, response and log line below comes from executed commands, committed artifacts and captured output. Nothing is estimated, hand-written or fabricated.

---

## 1. Executive summary

Stage 3 is **complete and verified**. The approved Stage 2 Decision Tree pipeline `v1.0.0-20261127-decision_tree-2adf8c63` (max_depth 10, min_samples_leaf 10, class_weight None, random_state 42) is now served through a clean, modular FastAPI 0.128.0 backend that loads the checksum-verified artifact **exactly once at startup** via the existing trusted pointer chain (`ml.predict.load_model`, reused unchanged except for one backward-compatible `base_dir` parameter), and never retrains, re-evaluates or silently switches versions. All six mandatory endpoints of the approved docs/04 contract are implemented verbatim — `GET /api/health`, `GET /api/data/summary`, `GET /api/model/metrics`, `POST /api/predict`, `GET /api/predictions`, `GET /api/predictions/export` — with the optional batch endpoint deferred as instructed. SQLite persistence executes the approved `contracts/schema.sql` verbatim and idempotently, enforces `PRAGMA foreign_keys=ON` on every connection, uses parameterized SQL inside explicit `BEGIN IMMEDIATE` transactions, and registers the active model version insert-only (restart-safe, never overwritten). Request validation is strict (exactly six fields, L/M/H enum, strict numbers that reject booleans/strings/NaN/Infinity, contract bounds), and valid out-of-training-range inputs are accepted with explicit reliability warnings instead of being clipped. Analytics endpoints serve the stored Stage 1/2 artifacts under explicit scope labels — nothing is recalculated at request time, and metrics describing a different model version than the active one are refused with 503. The test suite grew from 71 to **168 passing checks** (97 new: T05–T08, T10, risk-band boundaries, automated contract drift), and a live uvicorn smoke test exercised all 18 scenarios with verbatim evidence. The two Stage 2 report inaccuracies identified in the authorization (DummyClassifier accuracy claim; the 1.47 pp sensitivity scope) are corrected in a preserved errata file, and the test-partition integrity of the interrupted earlier run is assessed honestly with documented residual uncertainty. Stage 3 ends here; Stage 4 has not been started.

## 2. Stage 2 preflight verification and corrections

All authorization §2 checks were executed **before** any backend code was written (`scripts/stage3_preflight.py`, all checks PASS; full detail in `reports/stage2_errata_and_verification_notes.md`):

| Check | Result |
|---|---|
| Git branch / latest commit / working tree | `main` @ `1979d27` (Stage 2 completion report), clean |
| T01–T04 regression re-run | **71 passed in 14.10 s** |
| Dataset SHA-256 (recomputed from disk) | `dc6630cd…bc8a8e` — matches manifest, metadata and `ml.features` |
| Split manifest | 8,000/2,000, `random_state` 42, digest `719abfb0…dd522`; identical digest in the selection record |
| Model selection record | `locked: true`, winner `decision_tree`, runner-up `random_forest` (gap 0.076682), `test_partition_accessed_during_training: false`, decision basis training-CV-only |
| Pointer/artifact/metadata integrity chain | every checksum recomputed from file bytes; pointer == metadata == approved version string |
| Active model identity | approved Decision Tree, max_depth 10, min_samples_leaf 10, class_weight None; no-test-access flags all false |
| Prediction CLI demo | runs: 4 illustrative predictions + 5 invalid-input rejections |
| Analytics artifacts for the API | `data_summary.json`, `baseline/tuned/test_metrics.json`, `feature_importance.json`, comparison CSV, OOF CSV — all present and structurally valid |

**Earlier interrupted model version (`…-500a4bd2`), inspected as ordered:**

- Its metadata still holds `final_test_metrics: null` and its file mtime equals its own training timestamp (never modified after write). `ml/evaluate.py` writes `null` at training time, fills it only after a completed test evaluation, and **refuses to overwrite** an already-filled value.
- Filesystem timeline: interrupted-version metadata 08:44:24 → selection record locked 08:46:02 → active-version metadata and `artifacts/stage2/test_metrics.json` both 08:46:26 — one recorded test-evaluation event, strictly after the lock.
- Both artifacts are byte-identical (SHA-256 `4e71602d…30bc`), as expected from the deterministic protocol; the two directories exist because serialization is insert-only by design.

**Honest uncertainty (documented, not "fixed"):** no execution logs exist, so a crash window where `test_metrics.json` was written for the interrupted run but the metadata backfill never happened cannot be excluded from artifacts alone (in that scenario the file would later have been overwritten by the active run). Implications stated plainly: even in that worst case the evaluation would have been of the same locked, byte-identical model, and selection/tuning were locked before the only recorded test contact — so **test-driven selection or tuning is ruled out by the selection-record design regardless**; what the evidence cannot literally prove is the phrase "evaluated exactly once" for the interrupted session. Per the authorization: nothing was retrained, the held-out test partition was **not** re-evaluated during Stage 3, the model was not changed, and no approval-blocking evidence of test-driven selection was found.

**Corrections (authorization §2), preserved in `reports/stage2_errata_and_verification_notes.md` — the original Stage 2 report is untouched:**

1. **DummyClassifier accuracy (erratum 1):** the Stage 2 report claimed the Dummy's 96.61% "beats every real model". That is wrong and contradicts its own table (Dummy 0.9661 < LR 0.9704 < DT 0.9768 < RF 0.9811). The corrected accuracy-trap statement: a zero-value model still achieves 96.61% accuracy at 3.39% positives, and only ~3.39 pp of accuracy separate it from genuinely useful models, while failure-class F1 separates them completely (0.0000 vs 0.3131/0.6685/0.6441).
2. **1.47 pp sensitivity (erratum 2):** it is a **recall** property (1/68 ≈ 1.47 pp per missed failure). F1 has no fixed per-failure change; at the observed counts (TP 50, FP 10, FN 18) one additional missed failure moves F1 by ≈0.96 pp (100/128 → 98/127), computed exactly with `fractions.Fraction`. The report's phrasing "recall/F1 move ≈1.47 pp" was corrected to separate the two.

## 3. Backend architecture

Modular FastAPI layout following the approved docs/04 directory plan; no unnecessary layers, no heavy dependencies beyond the pre-pinned FastAPI/uvicorn/pydantic/httpx (nothing new was installed — all were already verified in the reference environment).

```
backend/app/main.py        application factory create_app(settings); lifespan:
                           1) load model ONCE (trusted pointer+checksums),
                           2) init SQLite idempotently from contracts/schema.sql,
                           3) register active model version (INSERT OR IGNORE);
                           failure never aborts the process - honest 503 states
backend/app/config.py      Settings.from_env(): env vars > .env file > defaults;
                           APP_HOST/APP_PORT/DB_PATH/ARTIFACTS_DIR/MODEL_DIR/
                           ALLOWED_ORIGINS; pathlib everywhere (portable)
backend/app/errors.py      AppError hierarchy + handlers -> {error:{code,message,fields?}};
                           RequestValidationError mapped to the same 422 envelope;
                           unexpected exceptions -> generic 500, traceback logged only
backend/app/routes/        health.py, data.py, model.py, predictions.py (thin routers)
backend/app/schemas/       predict.py (strict PredictionRequest + responses),
                           analytics.py, history.py (history items + error envelope)
backend/app/services/      model_lifecycle.py   load/validate/compat-check, ModelRegistry
                           prediction_service.py  ml.predict reuse, persist, response
                           data_summary_service.py validate+serve data_summary.json
                           metrics_service.py     validate+serve stage2 artifacts
                           history_service.py     pagination + CSV export + sanitizer
backend/app/db/            connection.py  per-connection pragmas, transaction() ctx
                           init_db.py     executes contracts/schema.sql, verifies tables
                           repositories/  model_versions.py, predictions.py (bound params)
```

Separation achieved exactly as the authorization requires: application initialization (main), configuration (config), routers, request/response schemas, prediction service, model lifecycle, dataset analytics, model metrics, database connection management, repositories, error handling and automated tests are each a distinct module. The backend **reuses** `ml.predict.predict_record` and the centralized `ml.features` definitions — zero duplicated preprocessing or prediction logic — and never imports test-partition data.

## 4. Files created and modified

**Created (Stage 3):**

| Path | Purpose |
|---|---|
| `backend/__init__.py`, `backend/app/*` (20 modules incl. `__init__.py` files) | FastAPI application package |
| `backend/tests/` (conftest + 7 test modules) | 97 acceptance/contract checks |
| `.env.example` | documented configuration template |
| `scripts/export_openapi.py` | reproducible OpenAPI export |
| `artifacts/api/openapi.json` | committed OpenAPI 3.1 schema (951 lines) |
| `scripts/stage3_preflight.py` | §2 preflight verification |
| `scripts/run_smoke_test.sh` + `reports/stage3_smoke_test_log.txt` | live-server evidence |
| `reports/stage2_errata_and_verification_notes.md` | corrections + integrity verification |
| `reports/api_usage_examples.md` | curl examples + Swagger instructions |
| `MAINTAIN_AI_Stage3_Completion_Report.md` | this report |

**Modified:**

| Path | Change |
|---|---|
| `ml/predict.py` | one backward-compatible parameter: `load_model(pointer_path, base_dir=None)`; default behavior byte-identical (71-check regression proves it) |
| `requirements.txt` | Stage 3 pins uncommented (fastapi/uvicorn/pydantic/python-multipart/httpx) |
| `pytest.ini` | `testpaths = tests backend/tests` |
| `README.md` | v1.3: Stage 3 status, layout, key facts, run instructions |
| `.gitignore` | unchanged (already covered `*.db`, `.env`, caches) |

**Not touched:** planning docs, contracts, diagrams, `ml/train.py`, `ml/evaluate.py`, notebooks, Stage 1/2 artifacts, model directories, the Stage 2 completion report.

## 5. Implemented API endpoints

All six mandatory endpoints, contract-verbatim (`docs/04_System_Design.md`; the batch endpoint is deferred to the enhancement stage):

| Method & path | Contract response | Status codes | Notes |
|---|---|---|---|
| GET `/api/health` | `{status, model_loaded, model_version}` | 200 always | + `model_error` (sanitized), `database`, `app`, `api_version`; honest ok/degraded/unavailable |
| GET `/api/data/summary` | `{source, rows, columns, class_counts, missing, duplicates, charts}` | 200 / 503 | stored Stage 1 artifact; full-dataset vs training-only scope labels; no fallback fabrication; + split, training_partition, column_names, scope_notes |
| GET `/api/model/metrics` | `{model_version, baseline_cv, tuned_cv, selected_model, heldout, feature_importance}` | 200 / 503 | stored Stage 2 artifacts; + `oof` (pooled OOF kept separate from mean-fold CV), protocol, scientific limitations; never recalculated; version-mismatch fail-closed |
| POST `/api/predict` | `{prediction_id, machine_failure, failure_score, risk_band, model_version, created_at, recommendation, warnings}` | 201 / 422 / 503 | + additive `prediction_label`, `score_terminology`; class from `predict()`, never from the band |
| GET `/api/predictions` | `{items, total, limit, offset}` newest first | 200 / 422 / 503 | limit 1–100 (default 20), offset ≥ 0, optional `machine_failure` 0/1; + `ordering`; consistent empty state |
| GET `/api/predictions/export` | text/csv, same filter | 200 / 503 | RFC 4180, `Content-Disposition` timestamped filename, formula-injection sanitization |

Error contract everywhere: `{"error": {"code": "...", "message": "...", "fields": [...]}}` with codes `validation_error` (422), `model_unavailable` / `model_incompatible` / `persistence_error` / `analytics_artifact_unavailable` / `metrics_model_version_mismatch` (503), `internal_error` (500, no traces).

## 6. Actual request and response examples

Verbatim from the live-server smoke test (full session: `reports/stage3_smoke_test_log.txt`; reproducible scripts: `scripts/run_smoke_test.sh`, `reports/api_usage_examples.md`).

**POST /api/predict, in-range illustrative record → HTTP 201:**

```bash
curl -s -X POST http://127.0.0.1:8000/api/predict -H 'Content-Type: application/json' \
  -d '{"machine_type":"L","air_temperature":298.1,"process_temperature":308.6,"rotational_speed":1551,"torque":42.8,"tool_wear":0}'
```

```json
{"prediction_id":1,"machine_failure":0,"prediction_label":"No Failure","failure_score":0.000389,
 "risk_band":"Low","model_version":"v1.0.0-20261127-decision_tree-2adf8c63",
 "created_at":"2026-11-27T10:25:07.668476+00:00",
 "recommendation":"Model does not flag a failure condition. Recommended action: continue the routine inspection and monitoring schedule. This is not a safety guarantee; the model can miss failures and is trained on synthetic benchmark data.",
 "warnings":[],
 "score_terminology":"estimated failure score = model-estimated probability on the synthetic AI4I 2020 benchmark (uncalibrated); not a guaranteed real-world failure probability"}
```

**Out-of-range torque (95.0 > 76.6) → HTTP 201 with warning, value not modified:**

```json
{"warnings":["torque=95 is outside the training range [3.8, 76.6] - prediction reliability is not guaranteed for out-of-distribution inputs."], "failure_score":1.0, "risk_band":"High", "prediction_label":"Failure", ...}
```

**Invalid category → HTTP 422 (zero records created):**

```json
{"error":{"code":"validation_error","message":"Request validation failed: body.machine_type: Input should be 'L', 'M' or 'H'","fields":["machine_type"]}}
```

**Boolean torque → 422** `"body.torque: Input should be a valid number"`; **extra field → 422** `"body.notes: Extra inputs are not permitted"`; **NaN literal → 422** `"body.torque: Input should be a finite number"`; **limit=0 → 422** `"query.limit: Input should be greater than or equal to 1"`.

**GET /api/health → 200:** `{"status":"ok","model_loaded":true,"model_version":"v1.0.0-20261127-decision_tree-2adf8c63","model_error":null,"database":"ready","app":"MAINTAIN AI Predictive Maintenance API","api_version":"1.0.0"}`

**GET /api/data/summary (excerpt of the live response):** source `AI4I 2020 Predictive Maintenance Dataset`, rows 10000, columns 14, machine types L 6000 / M 2997 / H 1003, missing 0, duplicates 0, 20 charts — plus the training-only exploratory section and explicit scope notes.

**GET /api/model/metrics (excerpt):** `model_version v1.0.0-20261127-decision_tree-2adf8c63`; `tuned_dt_best {max_depth: 10, min_samples_leaf: 10, class_weight: null}`; `selected_winner decision_tree`; `heldout_metrics {accuracy 0.986, precision 0.8333, recall 0.7353, f1 0.78125, AP 0.7861, ROC-AUC 0.9057}`; `heldout_confusion [[1922,10],[18,50]]`; importance features include `Tool wear [min]` (canonical names preserved).

**CSV export headers (live):** `content-type: text/csv; charset=utf-8`, `content-disposition: attachment; filename="predictions_export_20261127_102507Z.csv"`; rows match the stored records exactly (filter applied, warnings as JSON text).

## 7. Database schema and persistence evidence

- **Schema source:** `contracts/schema.sql` executed verbatim by `backend/app/db/init_db.py` (`executescript` + verification that `model_versions` and `predictions` exist). No improvised tables/columns; no schema deficiency requiring escalation was found.
- **Idempotency:** `CREATE TABLE IF NOT EXISTS` throughout; restart tests re-init the same file with all rows preserved.
- **Foreign keys:** `PRAGMA foreign_keys=ON` executed on **every** connection (T10 asserts the pragma is 1 on a plain repository-level connection and that an INSERT with an unregistered `model_version` raises `sqlite3.IntegrityError` both on a raw connection and inside the `transaction()` context).
- **Transactions:** writes run inside `BEGIN IMMEDIATE` … COMMIT/ROLLBACK; the rollback test inserts a valid row then raises — zero rows remain afterwards. Persistence failures (DB path blocked by a file) yield HTTP 503 `persistence_error` with no success response and no history row (T07).
- **Registration:** at startup, after successful model load + DB init, the active version is inserted with `INSERT OR IGNORE`. Evidence (smoke log): `Registered model version v1.0.0-20261127-decision_tree-2adf8c63` / `model_versions rows: 1`. A second startup over the same file leaves exactly one row with identical values (T10); inserting a hypothetical second version leaves the historical row untouched (T10).
- **Row contents:** six inputs, predicted class, score, band, model version (FK), recommendation, warnings JSON text, UTC timestamp. Timestamps are documented fixed-length ISO 8601 UTC with microsecond precision and `+00:00` offset (`2026-11-27T10:25:07.668476+00:00`) so lexicographic ordering equals chronological ordering — asserted by T10 regex checks.
- **Restart survival:** T10 posts two predictions, "restarts" (fresh app instance, same file) and finds both records plus `status: ok`.
- **Concurrency:** one short-lived connection per operation with `busy_timeout=5000`; SQLite file locking serializes writers; no shared connection state across threads.

## 8. Model integration verification

- **Loaded once, trusted chain:** the lifespan calls the existing `ml.predict.load_model` (pointer checksum → `best_model.joblib` bytes → versioned artifact checksum → metadata agreement → `classes_ == [0, 1]`). T05 asserts the SAME registry object serves all requests (no reload), and that the model file's SHA-256 is unchanged after multiple prediction requests (no retraining).
- **Compatibility gate:** schema_version, six `api_keys` vs `ml.features.API_FEATURE_NAMES`, class ordering `[0, 1]`, positive index 1, algorithm present, `predict`/`predict_proba` present. Any mismatch → `model_incompatible` → health `unavailable`, predict 503 (T07).
- **Direct pipeline vs API equivalence (docs/06 T05):** the API response's class, score, band, version and warnings equal a direct `ml.predict.predict_record` call on the same input (T05, two records), and the served score equals `pipeline.predict_proba(X)[0, positive_index]` with the positive column chosen via `classes_` (T05).
- **No silent version switching:** the backend reads only the pointer's identified version; the earlier interrupted version is never loaded anywhere (grep-able: only T04/T05 fixtures reference the version string), and the active identity is asserted against the approved string in T05.
- **Checksum semantics honored:** checksums verify integrity against trusted metadata; the backend still loads only its own local pointer/artifacts — never arbitrary joblib files (corrupted-byte fixture → 503, T07).

## 9. Validation and error handling

- **Request validation (strict Pydantic):** `extra="forbid"` (unexpected fields), `Literal["L","M","H"]` (invalid categories — lowercase `l` also rejected, per the contract enum), `Field(strict=True)` numbers (booleans and numeric strings rejected), `allow_inf_nan=False` (NaN/Infinity rejected, including raw NaN JSON literals), bounds `gt=0` (temperatures, RPM) and `ge=0` (torque, tool wear) mirroring `contracts/predict_request.schema.json`. 30 T06 cases cover missing fields, unexpected fields, wrong types, booleans per-field, non-finite values, out-of-domain values, nulls, lists/objects, empty and malformed bodies — all 422 with the structured envelope, and **zero** prediction records created.
- **Domain validity vs training range:** invalid physical values are 422 errors; valid values outside the *training* ranges (e.g. torque 95) are accepted with explicit warnings naming the field, the training range and the "reliability is not guaranteed" caveat; the stored value equals the submitted one (T08). Boundary values exactly at the training min/max produce no warning (T08).
- **Honest model states:** missing pointer, corrupted checksum and incompatible metadata each put the app into `unavailable` (health 200, model_loaded false, sanitized `model_error`, predict 503) while health/data/summary/predictions stay functional (T07). A failed DB yields `degraded` and 503 on all persistence-touching paths (T07).
- **Persistence coupling:** HTTP 201 is only produced after the record is committed; if persistence fails after inference, the client gets 503 `persistence_error` and no row exists — a failed request never creates history.
- **No information leakage:** 500s return a generic message (traceback logged server-side only); validation errors carry no paths; T06 asserts no "Traceback"/source paths in bodies; health exposes no filesystem paths; analytics expose chart file names only.

## 10. Security and configuration decisions

- **Configuration** (`.env.example`, `backend/app/config.py`): `APP_HOST=127.0.0.1`, `APP_PORT=8000` (localhost binding by default; deployment is out of scope), `DB_PATH=data/runtime/maintain_ai.db` (git-ignored), `ARTIFACTS_DIR=artifacts`, `MODEL_DIR=models` (added; compatible with the pointer layout — default layout keeps repo-root-relative pointer semantics, external dirs resolve within themselves), `ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173`. Precedence: environment > `.env` > defaults; a minimal `.env` parser avoids a new dependency; invalid port and wildcard origins fail at startup with clear messages (fail closed).
- **CORS:** restricted to explicitly configured origins; `allow_credentials=False` (no cookies/credentials anywhere); wildcard `*` rejected at startup (authorization §11); live evidence: configured origin receives `access-control-allow-origin: http://localhost:5173`, a disallowed origin receives no CORS grant (smoke log items 15–16).
- **Only trusted local artifacts:** no arbitrary joblib loading; checksum mismatch → refuse to load (verified by test and by the loader's own guard).
- **No secrets/runtime data committed:** `.env` and `*.db` are git-ignored; the smoke-test database lives under `data/runtime/` and is excluded from the snapshot ZIP; logs contain no credentials (none exist).
- **Exports:** CSV contains only defined, stored columns — no secrets, no internal filesystem paths; text cells sanitized against spreadsheet formula injection (`=`, `+`, `-`, `@`, TAB, CR → apostrophe prefix), with unit + integration tests including a crafted malicious row inserted directly into the DB.
- **DoS surface (bounded):** pagination capped at 100; no file uploads in this stage (batch endpoint deferred); request size inherently bounded by the six-field JSON contract.

## 11. Actual test commands and results

| Command | Result (actual output) |
|---|---|
| `python scripts/stage3_preflight.py` | `PREFLIGHT PASSED: all checks green.` |
| `python -m pytest -q` (full suite: T01–T04 regression + Stage 3) | **168 passed, 14 warnings in 15.95 s** (warnings are the pre-existing matplotlib/pyparsing deprecation notices) |
| `python -m pytest backend/tests -q` (Stage 3 alone) | **97 passed in 2.30 s** |
| `python -m pytest tests -q` (Stage 1/2 regression alone) | 71 passed (unchanged) |
| `python scripts/export_openapi.py` | OpenAPI written; 6 paths; 9 schemas |
| `bash scripts/run_smoke_test.sh` | 18 scenarios captured (see §12) |

Stage 3 coverage by module: T05 model integration/startup/equivalence — 9 checks; T06 strict validation — 30; T07 model/analytics availability & failure states — 10; T08 out-of-range warnings — 8; T10 database/pagination/CSV — 21; risk-band boundaries — 10; contract drift — 9. Test-isolation discipline: every backend test uses a function-scoped temporary SQLite database; prediction fixtures are dedicated illustrative records (in-range/risky/out-of-range/boundary) with no expected class hardcoded; the held-out test partition's features are never loaded; benchmark metrics are read from committed artifacts only. Isolated temporary DBs are used everywhere (`tmp_path`), matching authorization §13.

## 12. Server smoke-test evidence

A real uvicorn server (`uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8000`) was started with a temporary smoke database and exercised with curl; the verbatim session (requests, status lines, bodies, startup/shutdown logs) is committed at `reports/stage3_smoke_test_log.txt`. Highlights:

1. Startup log shows the checksum-verified model load and `Registered model version v1.0.0-20261127-decision_tree-2adf8c63` / `model_versions rows: 1`.
2. `/api/health` → 200 `ok` with model version and `database: ready`.
3. Three POST /api/predict calls → 201 with the actual bodies quoted in §6 (in-range No Failure 0.000389; risky Failure 1.0 High; out-of-range with warning).
4. Four invalid POSTs (category X, boolean torque, extra field, NaN literal) → 422 with the exact envelope messages.
5. `/api/data/summary` and `/api/model/metrics` → 200 with the real stored statistics (machine-type counts, tuned DT best params, held-out metrics and confusion matrix).
6. `/api/predictions` (default page, newest first), filtered page (`limit=2&machine_failure=1`), and `limit=0` → 422 — as documented.
7. `/api/predictions/export` → 200 with correct content-type/attachment filename and the three stored rows.
8. CORS preflight from `http://localhost:5173` → `access-control-allow-origin` granted; from `http://evil.example` → no CORS grant.
9. Unknown route → 404; `/docs` (Swagger UI) → 200; `/openapi.json` → OpenAPI 3.1 with the six paths.

## 13. Problems encountered and solutions

1. **Pydantic v2 lax mode accepts booleans and numeric strings for float fields** (verified before writing schemas) — contrary to the required strict contract. Solution: `Field(strict=True, allow_inf_nan=False, gt/ge=...)`, which accepts JSON numbers (int or float), rejects bool/str, enforces finiteness and bounds; T06 locks this in with per-field boolean cases and NaN/Infinity sent as raw JSON text literals.
2. **`base_dir` semantics bug in the loader extension:** my first cut resolved the pointer's repository-relative artifact paths against `models/`, producing `models/models/...` and an `unavailable` state in the very first test run. Solution: default repository layout (`MODEL_DIR == <repo>/models`) keeps Stage 2's repo-root-relative resolution; external model directories resolve pointer paths within themselves; documented in the loader docstring and caught by the T05 suite immediately.
3. **FastAPI documents its native `HTTPValidationError` for 422s even though a custom handler returns the approved envelope** — a silent contract drift between documented and actual error shape. Solution: every 422/503 response now declares `"model": ErrorResponse` in its OpenAPI metadata, and the contract-drift test asserts the documented error schema matches `{error:{code,message}}`.
4. **Test-client JSON encoder rejects NaN/Infinity** (`httpx` uses strict `json.dumps`), so the T06 non-finite cases failed with `ValueError` before reaching the API. Solution: those two cases POST raw JSON text with `allow_nan=True`, which is also the more honest threat model (permissive JSON extensions the API must still reject).
5. **Metrics-version-mismatch test initially triggered the wrong guard:** desynchronizing only `test_metrics.json` made the two artifacts "disagree" (generic invalid-artifact 503) instead of hitting the active-version mismatch branch. Solution: the fixture desynchronizes both version-bearing artifacts consistently, then the fail-closed active-version check fires with `metrics_model_version_mismatch` (T07).
6. **CSV injection nuance:** the warnings cell is a JSON array and therefore always starts with `[` — not a formula trigger — so the crafted `+cmd|...` element inside the JSON is safe at the cell level. The test now asserts the warnings cell is preserved byte-faithfully, while the sanitizer is unit-tested for genuinely formula-leading text cells and integration-tested by inserting a crafted recommendation directly into the DB.

## 14. Remaining limitations

1. **Synthetic benchmark, uncalibrated score:** the API's terminology stays honest everywhere (estimated failure score, heuristic bands, conservative inspection-only recommendations); no real-plant reliability claim is made or implied, and "No Failure" never implies safe operation.
2. **Single evaluation evidence:** served metrics are from one held-out evaluation of one random stratified split; the interrupted-run uncertainty documented in §2/errata remains a historical caveat (no logs existed).
3. **Single-process concurrency:** SQLite + per-operation connections handle local concurrent requests via busy_timeout, but this is a single-user local deployment design; heavy multi-client write load is out of scope (docs/04: deployment beyond localhost is separate scope).
4. **No authentication/authorization:** by design (approved scope: no login); the API must therefore remain localhost-bound until an access-control stage is approved.
5. **Metrics payload is artifact-shaped:** `baseline_cv`/`oof`/`tuned_cv` sections are faithful passthrough of stored structures (typed envelopes around dict payloads); a Stage 4/5 UI refinement may trim fields, but reshaping stored evidence was deliberately avoided in Stage 3.
6. **Deferred endpoints/features:** optional batch prediction (docs/04 row 16), simulated dataset replay, model comparison UI features, probability calibration — all explicitly deferred per authorization §1/§5.
7. **No latency benchmarking:** measured p95 latency (docs/06 T14) belongs to Stage 5's T11–T15 scope and was not run in Stage 3.
8. **Portability:** tested on Linux x86_64 only; code uses pathlib and relative paths with cross-platform wheels pinned, but Windows/macOS execution remains unverified in this environment.

## 15. Git commit information

Repository: `maintain-ai` (local only, not pushed — per authorization). Branch `main`; working tree clean at report time.

| Commit | Subject |
|---|---|
| `c39c94e` | Stage 3: preflight verification script and Stage 2 errata/verification notes |
| `f3285d9` | Stage 3: FastAPI backend, SQLite layer, schemas, services, acceptance tests and OpenAPI export |
| `6a08806` | Stage 3: README v1.3, API usage examples and live server smoke-test evidence |
| *(this commit)* | Stage 3: completion report + downloadable project snapshot ZIP |

Diff scale for the four Stage 3 commits: 47 files changed, ≈5,946 insertions (backend 20 modules, 8 test files, OpenAPI export, docs, scripts, errata).

## 16. Stage 4 frontend readiness assessment

**Ready.** The frontend can integrate without waiting for backend changes:

- **Stable contract:** all six endpoints implemented and locked by the contract-drift test against `contracts/predict_request.schema.json`; OpenAPI 3.1 export committed at `artifacts/api/openapi.json` (regenerable via `python scripts/export_openapi.py`) — TypeScript types can be generated from it.
- **CORS pre-configured:** `ALLOWED_ORIGINS` defaults include `http://localhost:5173` and `http://127.0.0.1:5173` (the planned Vite dev server); changing ports only requires `.env` edits. Preflight requests verified live.
- **Everything the planned six pages need (docs/05):** health/status (ready/degraded/unavailable), dataset summary (full-dataset vs training-only scope labels), model metrics (CV/OOF/held-out sections for the charts), single prediction (201 response with label/score/band/warnings), history (pagination/filter), CSV export (download link), plus consistent error envelopes for every failure mode the UI must render.
- **Honest-state handling for free:** the UI can render loading/error/empty states directly from documented codes (`model_unavailable`, `persistence_error`, `analytics_artifact_unavailable`, `validation_error` with `fields`) and the health `status` field.
- **Docs for the implementer:** `reports/api_usage_examples.md` (curl + Swagger UI), `reports/stage3_smoke_test_log.txt` (verbatim behaviors), README quickstart.

**Not part of Stage 4 without approval:** login/roles, batch upload UI, simulated monitoring, any UI-side prediction fallback (forbidden by AGENTS.md — the UI uses the API only).

---

## 17. Academic explanation for the viva (beginner-friendly)

- **What an API is.** An Application Programming Interface is a published menu of requests a program agrees to answer. Our backend exposes exactly six operations; anything not on the menu (e.g. an unknown route or an extra field) is refused. The frontend never touches the database or the model files directly — it only asks the API.
- **Why FastAPI.** FastAPI is a modern Python web framework that (a) validates every request against typed Python models before our code runs, (b) auto-generates interactive documentation (Swagger UI at `/docs`) from the same code, and (c) is fast enough for local tools while staying simple. It let us express the approved contract once and get validation, documentation and routing from it.
- **Frontend versus backend.** The frontend is what the user sees (React pages, charts, forms); the backend is where truth lives (validation, the model, the database). Splitting them means the prediction logic cannot be tampered with from the browser, and the same API could later serve a mobile app or CLI unchanged.
- **REST architecture.** REST models capabilities as URL-addressable resources manipulated with HTTP verbs: `GET /api/predictions` reads a collection, `POST /api/predict` creates one prediction, filters/limits are query parameters, and responses carry meaning through status codes. It is stateless: each request contains everything needed to process it.
- **HTTP methods and status codes.** Methods are intents: GET = read (no side effects), POST = create. Codes are outcomes: 200 OK (read succeeded), 201 Created (record persisted), 422 Unprocessable Entity (the request itself is invalid — our validation envelope), 503 Service Unavailable (the server honestly cannot serve right now: model or database down), 500 (unexpected bug, details hidden). Our API never returns 200 for something it did not actually do — 201 is only sent after persistence.
- **Pydantic validation.** Pydantic models are typed descriptions of acceptable data. Ours says: exactly six fields, machine_type must be L/M/H, numbers must be true JSON numbers (so booleans and quoted strings bounce), NaN/Infinity is not a number, and physical bounds must hold (temperatures/RPM > 0, torque/wear ≥ 0). Invalid data never reaches the model or the database — the client gets a 422 naming the offending fields.
- **Model serialization and inference.** Training produced a scikit-learn Pipeline object; joblib saved its exact bytes to disk with a SHA-256 checksum. Inference is the reverse: at startup we verify the checksum, load the frozen bytes into memory, and call `predict()`/`predict_proba()` on them. Nothing is learned during serving — the file is the model.
- **How the ML pipeline is integrated into an API.** The preprocessing (imputation, one-hot encoding, scaling rules) lives inside the saved pipeline, so the API cannot preprocess differently from training — it maps the six JSON fields to the six canonical CSV columns (via the shared `ml.features` constants), hands them to the pipeline, and returns the outputs. One code path serves CLI and API, so both always agree (verified by the equivalence test).
- **SQLite relational database.** SQLite is a small, file-based SQL database — perfect for a local, single-machine project: no server process to install, real SQL with types and constraints, and a file that can be backed up. Our predictions survive restarts because they live in that file, not in memory.
- **Primary and foreign keys.** `predictions.id` is a primary key: a unique, database-assigned row number. `predictions.model_version` is a foreign key referencing `model_versions.version`: the database itself rejects a prediction recorded against an unregistered model (we prove this with an IntegrityError test on every connection, since we enable `PRAGMA foreign_keys=ON` each time we connect).
- **SQL transactions.** A transaction groups database steps into all-or-nothing units. Our prediction insert runs in one transaction: either the complete row is stored, or (on any failure) everything is rolled back — no half-written records. `BEGIN IMMEDIATE` also prevents two simultaneous writes from interleaving.
- **Model versioning.** Every trained artifact gets an immutable name `vX.Y.Z-YYYYMMDD-<algorithm>-<run-id>` and is stored insert-only with its checksum and metadata. The API records which version it serves and stamps every prediction with it, so any historical prediction can be traced to the exact artifact that produced it — and new versions never overwrite old ones.
- **CORS.** Browsers let a page served from origin A call origin B only if B's responses explicitly allow it. Our backend allows only the origins listed in `ALLOWED_ORIGINS` (the future frontend dev server), refuses the wildcard, and sends no credential flags — so other websites cannot make your browser quietly query this API.
- **API testing.** We test three layers: (1) FastAPI's in-process TestClient drives the real app against temporary databases (168 checks including 26 invalid-request cases and failure injection); (2) a live uvicorn server is exercised with real curl requests and the whole session is logged; (3) a contract-drift test compares the generated OpenAPI schema with the approved JSON Schema so the frontend can trust the documented shapes.
- **Why the model is not retrained for every prediction.** Retraining would be slow, energy-wasteful, and scientifically wrong: it would let the model drift after deployment and would erase the single-locked-evaluation guarantee that makes our reported metrics meaningful. Serving is deliberately a pure, frozen function: same input → same output, verified byte-identical artifacts before and after requests.
