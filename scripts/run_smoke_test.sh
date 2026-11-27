#!/usr/bin/env bash
# Stage 3 backend smoke test — runs the real uvicorn server on localhost and
# exercises every mandatory endpoint with curl, including error and CORS cases.
# All evidence is captured verbatim in reports/stage3_smoke_test_log.txt.
set -uo pipefail
cd "$(dirname "$0")/.."

PY=/home/z/.venv/bin/python
PORT=8000
HOST=127.0.0.1
BASE="http://${HOST}:${PORT}"
LOG=reports/stage3_smoke_test_log.txt

export DB_PATH=data/runtime/smoke_test.db
rm -f "$DB_PATH"

{
  echo "MAINTAIN AI Stage 3 backend smoke test"
  echo "date (UTC): $($PY -c 'from datetime import datetime,timezone; print(datetime.now(timezone.utc).isoformat())')"
  echo "server: uvicorn backend.app.main:create_app --factory --host ${HOST} --port ${PORT}"
  echo "database: $DB_PATH (temporary smoke-test runtime database, git-ignored)"
  echo
} > "$LOG"

$PY -m uvicorn backend.app.main:create_app --factory --host "$HOST" --port "$PORT" >> "$LOG" 2>&1 &
SERVER_PID=$!
trap 'kill $SERVER_PID 2>/dev/null; wait $SERVER_PID 2>/dev/null' EXIT

# wait for startup
for i in $(seq 1 50); do
  if curl -s -o /dev/null "$BASE/api/health"; then break; fi
  sleep 0.2
done

run() {
  echo "\$ $1" >> "$LOG"
  eval "$1" >> "$LOG" 2>&1
  echo >> "$LOG"
}

{
  echo "=================================================================="
  echo "1. GET /api/health"
  echo "=================================================================="
} >> "$LOG"
run "curl -s $BASE/api/health"

echo "=== 2. POST /api/predict (illustrative in-range record) ===" >> "$LOG"
run "curl -s -X POST $BASE/api/predict -H 'Content-Type: application/json' -d '{\"machine_type\":\"L\",\"air_temperature\":298.1,\"process_temperature\":308.6,\"rotational_speed\":1551,\"torque\":42.8,\"tool_wear\":0}'"

echo "=== 3. POST /api/predict (risky in-range record) ===" >> "$LOG"
run "curl -s -X POST $BASE/api/predict -H 'Content-Type: application/json' -d '{\"machine_type\":\"L\",\"air_temperature\":299.4,\"process_temperature\":309.8,\"rotational_speed\":1380,\"torque\":62.5,\"tool_wear\":230}'"

echo "=== 4. POST /api/predict (out-of-range torque 95.0 -> warning) ===" >> "$LOG"
run "curl -s -X POST $BASE/api/predict -H 'Content-Type: application/json' -d '{\"machine_type\":\"M\",\"air_temperature\":298.0,\"process_temperature\":308.0,\"rotational_speed\":1500,\"torque\":95.0,\"tool_wear\":80}'"

echo "=== 5. POST /api/predict (invalid: unknown machine_type) ===" >> "$LOG"
run "curl -s -o /dev/null -w '%{http_code}\\n' -X POST $BASE/api/predict -H 'Content-Type: application/json' -d '{\"machine_type\":\"X\",\"air_temperature\":298,\"process_temperature\":308,\"rotational_speed\":1500,\"torque\":40,\"tool_wear\":10}'"
run "curl -s -X POST $BASE/api/predict -H 'Content-Type: application/json' -d '{\"machine_type\":\"X\",\"air_temperature\":298,\"process_temperature\":308,\"rotational_speed\":1500,\"torque\":40,\"tool_wear\":10}'"

echo "=== 6. POST /api/predict (invalid: boolean torque) ===" >> "$LOG"
run "curl -s -o /dev/null -w '%{http_code}\\n' -X POST $BASE/api/predict -H 'Content-Type: application/json' -d '{\"machine_type\":\"L\",\"air_temperature\":298,\"process_temperature\":308,\"rotational_speed\":1500,\"torque\":true,\"tool_wear\":10}'"
run "curl -s -X POST $BASE/api/predict -H 'Content-Type: application/json' -d '{\"machine_type\":\"L\",\"air_temperature\":298,\"process_temperature\":308,\"rotational_speed\":1500,\"torque\":true,\"tool_wear\":10}'"

echo "=== 7. POST /api/predict (invalid: unexpected extra field) ===" >> "$LOG"
run "curl -s -o /dev/null -w '%{http_code}\\n' -X POST $BASE/api/predict -H 'Content-Type: application/json' -d '{\"machine_type\":\"L\",\"air_temperature\":298,\"process_temperature\":308,\"rotational_speed\":1500,\"torque\":40,\"tool_wear\":10,\"notes\":\"extra\"}'"
run "curl -s -X POST $BASE/api/predict -H 'Content-Type: application/json' -d '{\"machine_type\":\"L\",\"air_temperature\":298,\"process_temperature\":308,\"rotational_speed\":1500,\"torque\":40,\"tool_wear\":10,\"notes\":\"extra\"}'"

echo "=== 8. POST /api/predict (invalid: non-finite torque NaN literal) ===" >> "$LOG"
run "curl -s -o /dev/null -w '%{http_code}\\n' -X POST $BASE/api/predict -H 'Content-Type: application/json' --data-raw '{\"machine_type\":\"L\",\"air_temperature\":298,\"process_temperature\":308,\"rotational_speed\":1500,\"torque\":NaN,\"tool_wear\":10}'"
run "curl -s -X POST $BASE/api/predict -H 'Content-Type: application/json' --data-raw '{\"machine_type\":\"L\",\"air_temperature\":298,\"process_temperature\":308,\"rotational_speed\":1500,\"torque\":NaN,\"tool_wear\":10}'"

echo "=== 9. GET /api/data/summary (stored Stage 1 artifact) ===" >> "$LOG"
run "curl -s $BASE/api/data/summary | $PY -c 'import json,sys; d=json.load(sys.stdin); print(json.dumps({\"source_name\": d[\"source\"][\"name\"], \"rows\": d[\"rows\"], \"columns\": d[\"columns\"], \"class_counts_keys\": sorted(d[\"class_counts\"].keys()), \"machine_type_counts\": d[\"class_counts\"][\"machine_type_counts_full_dataset\"], \"missing\": d[\"missing\"], \"duplicates\": d[\"duplicates\"], \"n_charts\": len(d[\"charts\"])}, indent=1))'"

echo "=== 10. GET /api/model/metrics (stored Stage 2 artifacts) ===" >> "$LOG"
run "curl -s $BASE/api/model/metrics | $PY -c 'import json,sys; d=json.load(sys.stdin); print(json.dumps({\"model_version\": d[\"model_version\"], \"generated_from\": d[\"generated_from\"][:80], \"baseline_models\": sorted(d[\"baseline_cv\"].keys()), \"tuned_dt_best\": d[\"tuned_cv\"][\"decision_tree\"][\"best_params\"], \"selected_winner\": d[\"selected_model\"][\"winner\"], \"heldout_metrics\": d[\"heldout\"][\"metrics\"], \"heldout_confusion\": d[\"heldout\"][\"confusion_matrix\"], \"importance_features\": sorted(d[\"feature_importance\"][\"features\"].keys())}, indent=1))'"

echo "=== 11. GET /api/predictions (default page) ===" >> "$LOG"
run "curl -s $BASE/api/predictions"

echo "=== 12. GET /api/predictions?limit=2&machine_failure=1 (filter) ===" >> "$LOG"
run "curl -s '$BASE/api/predictions?limit=2&machine_failure=1'"

echo "=== 13. GET /api/predictions?limit=0 (invalid -> 422) ===" >> "$LOG"
run "curl -s -o /dev/null -w '%{http_code}\\n' '$BASE/api/predictions?limit=0'"
run "curl -s '$BASE/api/predictions?limit=0'"

echo "=== 14. GET /api/predictions/export (CSV with headers) ===" >> "$LOG"
run "curl -s -D - $BASE/api/predictions/export"

echo "=== 15. CORS: preflight from configured origin (http://localhost:5173) ===" >> "$LOG"
run "curl -s -D - -o /dev/null -X OPTIONS $BASE/api/predict -H 'Origin: http://localhost:5173' -H 'Access-Control-Request-Method: POST' -H 'Access-Control-Request-Headers: content-type'"

echo "=== 16. CORS: request from DISALLOWED origin (http://evil.example) ===" >> "$LOG"
run "curl -s -D - -o /dev/null $BASE/api/health -H 'Origin: http://evil.example'"

echo "=== 17. Unknown route (404 shape) ===" >> "$LOG"
run "curl -s -o /dev/null -w '%{http_code}\\n' $BASE/api/nope"

echo "=== 18. Swagger UI reachable ===" >> "$LOG"
run "curl -s -o /dev/null -w '%{http_code}\\n' $BASE/docs"
run "curl -s $BASE/openapi.json | $PY -c 'import json,sys; d=json.load(sys.stdin); print(\"openapi:\", d[\"openapiversion\"] if \"openapiversion\" in d else d[\"openapi\"], \"| paths:\", sorted(d[\"paths\"].keys()))'"

kill $SERVER_PID 2>/dev/null
wait $SERVER_PID 2>/dev/null
echo "=== server stopped ===" >> "$LOG"
echo "smoke test complete; log written to $LOG"
