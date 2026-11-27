# MAINTAIN AI — API usage examples (Stage 3)

Reproducible requests against the local backend. All values in the examples
are **illustrative** — they are not real machine measurements and no expected
prediction outcome is asserted by hand (responses below are actual recorded
outputs; see `reports/stage3_smoke_test_log.txt` for the verbatim session).

## 1. Start the backend

```bash
# from the repository root, inside the virtual environment
python -m uvicorn backend.app.main:create_app --factory --host 127.0.0.1 --port 8000
```

The server loads the checksum-verified model ONCE at startup, initializes the
SQLite database from `contracts/schema.sql`, registers the active model
version (insert-only) and then serves:

| Endpoint | Method | Purpose |
|---|---|---|
| `/api/health` | GET | application / model / database readiness |
| `/api/data/summary` | GET | Stage 1 dataset statistics (stored artifact) |
| `/api/model/metrics` | GET | Stage 2 evaluation evidence (stored artifacts) |
| `/api/predict` | POST | one prediction, persisted, HTTP 201 |
| `/api/predictions` | GET | paginated history, filterable |
| `/api/predictions/export` | GET | CSV export of the same records |

Interactive documentation: open <http://127.0.0.1:8000/docs> (Swagger UI) or
`/redoc`. The raw OpenAPI 3.1 schema is at `/openapi.json` and is exported to
`artifacts/api/openapi.json` via `python scripts/export_openapi.py`.

## 2. Health

```bash
curl http://127.0.0.1:8000/api/health
```

Actual response (ready state):

```json
{"status":"ok","model_loaded":true,
 "model_version":"v1.0.0-20261127-decision_tree-2adf8c63",
 "model_error":null,"database":"ready",
 "app":"MAINTAIN AI Predictive Maintenance API","api_version":"1.0.0"}
```

`status` is honest: `ok` (model + DB), `degraded` (model only; predictions
will answer 503 persistence_error), `unavailable` (no model; predict 503).

## 3. Predict

```bash
curl -s -X POST http://127.0.0.1:8000/api/predict \
  -H 'Content-Type: application/json' \
  -d '{"machine_type":"L","air_temperature":298.1,"process_temperature":308.6,
       "rotational_speed":1551,"torque":42.8,"tool_wear":0}'
```

Actual recorded response (HTTP 201):

```json
{"prediction_id":1,"machine_failure":0,"prediction_label":"No Failure",
 "failure_score":0.000389,"risk_band":"Low",
 "model_version":"v1.0.0-20261127-decision_tree-2adf8c63",
 "created_at":"2026-11-27T10:25:07.668476+00:00",
 "recommendation":"Model does not flag a failure condition. Recommended action: continue the routine inspection and monitoring schedule. This is not a safety guarantee; the model can miss failures and is trained on synthetic benchmark data.",
 "warnings":[],
 "score_terminology":"estimated failure score = model-estimated probability on the synthetic AI4I 2020 benchmark (uncalibrated); not a guaranteed real-world failure probability"}
```

Field units: `air_temperature`/`process_temperature` in kelvin [K],
`rotational_speed` in rpm, `torque` in Nm, `tool_wear` in minutes.
Constraints: temperatures/RPM > 0, torque/tool_wear >= 0, machine_type in
{L, M, H}, exactly six fields (no extras), numbers only (booleans/strings
rejected), no NaN/Infinity.

### Out-of-training-range inputs (valid, warned — never clipped)

```bash
curl -s -X POST http://127.0.0.1:8000/api/predict \
  -H 'Content-Type: application/json' \
  -d '{"machine_type":"M","air_temperature":298.0,"process_temperature":308.0,
       "rotational_speed":1500,"torque":95.0,"tool_wear":80}'
```

HTTP 201 with a warning (torque 95 > training max 76.6):

```json
{"warnings":["torque=95 is outside the training range [3.8, 76.6] - prediction reliability is not guaranteed for out-of-distribution inputs."], ...}
```

### Invalid requests (HTTP 422, zero history records)

```bash
# unknown machine type
curl -s -X POST http://127.0.0.1:8000/api/predict -H 'Content-Type: application/json' \
  -d '{"machine_type":"X","air_temperature":298,"process_temperature":308,"rotational_speed":1500,"torque":40,"tool_wear":10}'
# -> {"error":{"code":"validation_error","message":"Request validation failed: body.machine_type: Input should be 'L', 'M' or 'H'","fields":["machine_type"]}}

# boolean in a numeric field
... -d '{..., "torque":true, ...}'  -> 422 "Input should be a valid number"
# unexpected extra field
... -d '{..., "notes":"extra"}'     -> 422 "Extra inputs are not permitted"
# NaN literal
... --data-raw '{..., "torque":NaN, ...}' -> 422 "Input should be a finite number"
```

## 4. Dataset summary

```bash
curl -s http://127.0.0.1:8000/api/data/summary | python -m json.tool
```

Returns the stored Stage 1 statistics: full-dataset integrity counts
(10,000 rows, L/M/H = 6000/2997/1003, 0 missing, 0 duplicates, 20 charts)
and the training-only exploratory section, each with explicit scope labels.
503 (no fabricated data) when the artifact is missing or malformed.

## 5. Model metrics

```bash
curl -s http://127.0.0.1:8000/api/model/metrics | python -m json.tool
```

Serves the stored Stage 2 evidence under clearly separated sections:
`baseline_cv` (5-fold training CV), `oof` (pooled out-of-fold), `tuned_cv`
(GridSearchCV results), `selected_model` (locked selection record),
`heldout` (the single final test evaluation: accuracy 0.986, precision
0.8333, recall 0.7353, F1 0.7813, AP 0.7861, ROC-AUC 0.9057, confusion
matrix [[1922,10],[18,50]]) and `feature_importance`. Nothing is
recalculated at request time; metrics describing a different model version
than the active one are refused with 503.

## 6. Prediction history

```bash
curl -s 'http://127.0.0.1:8000/api/predictions?limit=2&machine_failure=1'
```

```json
{"items":[...], "total":2, "limit":2, "offset":0,
 "ordering":"created_at DESC, id DESC (newest first, id tie-breaker)"}
```

Parameters: `limit` 1–100 (default 20), `offset` ≥ 0, optional
`machine_failure` 0 or 1. Empty history returns `{"items":[],"total":0,...}`
with HTTP 200. Records persist across backend restarts.

## 7. CSV export

```bash
curl -s -D - 'http://127.0.0.1:8000/api/predictions/export?machine_failure=1' -o predictions.csv
```

Headers include `content-type: text/csv; charset=utf-8` and
`content-disposition: attachment; filename="predictions_export_YYYYMMDD_HHMMSSZ.csv"`.
The CSV contains the actual stored columns (id, created_at, six inputs,
machine_failure, failure_score, risk_band, model_version, recommendation,
warnings as JSON text). Text cells are protected against spreadsheet formula
injection (leading `=`, `+`, `-`, `@`, TAB, CR get a `'` prefix).

## 8. CORS

Only origins listed in `ALLOWED_ORIGINS` (`.env`, default
`http://localhost:5173,http://127.0.0.1:5173`) receive
`access-control-allow-origin`. Requests from any other origin get no CORS
grant (browsers block the response); wildcard `*` is rejected at startup.
No credentials/cookies are involved.
