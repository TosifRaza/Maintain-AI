# Technical system design
## Components and boundaries
Offline ML workflow consumes official dataset and produces versioned artifacts. Runtime React/TypeScript/Vite + Tailwind + Recharts frontend calls FastAPI through JSON. API validates inputs, maps names to six canonical CSV columns, loads trusted joblib once at startup and calls predict/predict_proba. SQLite records results atomically; UI never computes a substitute prediction. Static data and evaluation artifacts feed analytics. Missing/incompatible model prevents prediction; no automatic retraining. Diagrams in ../diagrams supersede earlier illustrative login and real-sensor concepts.

## Interface contract (proposed)
Base URL local configurable, e.g. http://127.0.0.1:8000. JSON UTC timestamps ISO 8601, integer IDs, numeric scores 0–1. All fields required for prediction. Schema in contracts/predict_request.schema.json; server enforces finite values and rejects additional properties. Temperatures and RPM positive; torque and tool wear nonnegative. Outside observed training ranges warn rather than fabricate certainty. UI and API must match exact units.

| Method/path | Request | Response / status |
|---|---|---|
| GET /api/health | none | 200 {status, model_loaded, model_version} |
| GET /api/data/summary | none | 200 {source, rows, columns, class_counts, missing, duplicates, charts}; 503 if missing |
| GET /api/model/metrics | none | 200 {model_version, baseline_cv, tuned_cv, selected_model, heldout, feature_importance}; 503 if missing |
| POST /api/predict | six fields | 201 result, 422 invalid, 503 model unavailable (503 code distinguishes model_unavailable vs model_incompatible, Stage 5) |
| GET /api/predictions | limit 1–100 default 20, offset >=0, optional machine_failure 0/1 | 200 {items,total,limit,offset}, newest first |
| GET /api/predictions/export | optional machine_failure | 200 text/csv, same filter; Content-Disposition exposed to allowed origins via CORS (Stage 5 B) |
| POST /api/predict/batch | multipart CSV file part `file`, max 1 MB / 1000 data rows | 200 row-wise outcomes/errors, 413 oversized (request_too_large / file_too_large), 422 invalid headers/encoding/rows, 503 model unavailable; non-persisting by design (Stage 5) |
| GET /api/predict/batch/template | none | 200 text/csv sample template with six documented headers + four labelled illustrative rows (Stage 5) |
| GET /api/monitoring/replay/meta | none | 200 {simulated:true, total_records:8000, sequence, fields, dataset, scope_note}; explicitly SIMULATED training-partition replay metadata (Stage 5) |
| GET /api/monitoring/replay/{index} | index 0..7999 | 200 {source(UDI/provenance), inputs, recorded label, inference}; 422 index out of range; never persists; test partition never served (Stage 5) |
| GET /api/artifacts/charts/{name} | approved chart name | 200 image/png, strict allowlist from artifacts/charts_manifest.json + SHA-256 integrity verification; 404 constant envelope for any other name (traversal/unknown/tampered); 503 artifacts unavailable (Stage 5 A) |

Stage 5 request-size enforcement: the API applies a documented bounded-reading body limit at the ASGI layer — POST /api/predict accepts at most 32 KiB and POST /api/predict/batch at most 1 MiB + 64 KiB of multipart framing; oversized bodies receive a structured 413 {error:{code:"request_too_large"}} regardless of whether Content-Length is present or truthful. The CSV file part itself is limited to exactly 1 MiB by the batch endpoint (code file_too_large).

Request example (not a prediction): {"machine_type":"M","air_temperature":300,"process_temperature":310,"rotational_speed":1500,"torque":40,"tool_wear":100}. Response fields: prediction_id:int, machine_failure:0|1, failure_score:float|null, risk_band:Low|Moderate|High|null, model_version:string, created_at:string, recommendation:string, warnings:string[]. If score unsupported use null. Recommendation is generic inspection support, not diagnosis. Error shape: {error:{code,message,fields?}}; FastAPI validation mapped consistently or documented native 422. Persist only successful predictions; database failure returns 503 and no success claim. Duplicate submissions prevented in UI while pending.

## Storage model
`model_versions` stores identifier, algorithm, dataset hash, training timestamp and artifact metadata path (not user-controlled). `predictions` stores ID, UTC time, six inputs, binary class, nullable score/band, version FK, recommendation and warnings JSON text. Foreign keys enabled; insert model version at artifact registration. Index on timestamp and failure class. Use explicit migrations/init SQL in contracts/schema.sql; do not deploy yet. Source CSV remains a file; no user accounts needed. Avoid exposing internal artifact paths to clients. Export only defined columns; sanitize spreadsheet formula-leading text where applicable.

## Directory plan
```
maintain-ai/
  AGENTS.md
  docs/ diagrams/ contracts/
  data/raw/ai4i2020.csv
  ml/data.py ml/train.py ml/evaluate.py
  notebooks/analysis.ipynb
  artifacts/ reports/
  backend/app/main.py routes/ schemas/ services/ db/
  backend/tests/
  frontend/src/pages/ components/ services/ types/
  frontend/tests/
  tests/ requirements.txt .env.example .gitignore README.md
```
Use Python virtualenv and Node LTS compatible with the chosen frontend tooling; verify actual installed versions and pin only tested dependencies. Bind localhost by default, allow only frontend origin, avoid credentials in Git and unsafe SQL, cap upload and request sizes. No Internet required for inference once dependencies/model obtained. Deployment beyond localhost is separate scope.
