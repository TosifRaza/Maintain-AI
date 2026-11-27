"""T14 — local latency and performance measurement (docs/06; Stage 5 §11).

Method (documented, reproducible):
- Runs against an ACTUAL running uvicorn backend on 127.0.0.1:8000 with an
  ISOLATED temporary SQLite database (never the developer's runtime DB).
- Uses dedicated illustrative records (training-derived value ranges, no
  held-out test data, no expected class hardcoded).
- Documented warm-up phase (20 sequential single predictions) before timing.
- Sample sizes: 200 single predictions (sequential), 5 batch uploads of
  250 rows each, 10 full app startups.
- Reported metrics: model-only inference latency (direct pipeline call),
  end-to-end POST /api/predict latency, GET /api/data/summary latency,
  batch processing latency per upload, application startup time.
- For each latency set: median, p95, max, min, mean; success/error counts.
- Hardware/OS/Python/model version are recorded in the report.
- Compares the single-prediction p95 against the approved 1 s target.
- Never evaluates the held-out benchmark and never retrains.

Usage:
    python scripts/benchmark_performance.py [--out reports/t14_performance_benchmark.json]
"""

from __future__ import annotations

import argparse
import json
import platform
import statistics
import subprocess
import sys
import tempfile
import time
import urllib.request
import urllib.error
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

import joblib  # noqa: E402
import pandas as pd  # noqa: E402

BACKEND_URL = "http://127.0.0.1:8000"
WARMUP_SINGLE = 20
SAMPLES_SINGLE = 200
SAMPLES_SUMMARY = 50
BATCH_UPLOADS = 5
BATCH_ROWS = 250
STARTUP_RUNS = 10

ILLUSTRATIVE_RECORDS = [
    {"machine_type": "L", "air_temperature": 298.1, "process_temperature": 308.6,
     "rotational_speed": 1551, "torque": 42.8, "tool_wear": 0},
    {"machine_type": "M", "air_temperature": 298.7, "process_temperature": 308.9,
     "rotational_speed": 1420, "torque": 51.2, "tool_wear": 118},
    {"machine_type": "H", "air_temperature": 297.2, "process_temperature": 307.8,
     "rotational_speed": 1650, "torque": 36.4, "tool_wear": 52},
]

BATCH_CSV_TEMPLATE = (
    "machine_type,air_temperature,process_temperature,rotational_speed,torque,tool_wear\n"
    "L,298.1,308.6,1551,42.8,0\n"
)


def percentile(values: list[float], pct: float) -> float:
    """Nearest-rank percentile (simple, dependency-free)."""
    ordered = sorted(values)
    if not ordered:
        return 0.0
    index = min(len(ordered) - 1, max(0, round((pct / 100) * len(ordered) + 0.5) - 1))
    return ordered[index]


def stats_block(values_ms: list[float]) -> dict:
    return {
        "n": len(values_ms),
        "median_ms": round(statistics.median(values_ms), 3),
        "mean_ms": round(statistics.fmean(values_ms), 3),
        "p95_ms": round(percentile(values_ms, 95), 3),
        "max_ms": round(max(values_ms), 3),
        "min_ms": round(min(values_ms), 3),
    }


def http_post_json(path: str, payload: dict) -> tuple[int, float]:
    """POST JSON, return (status, elapsed_ms). No retries."""
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        f"{BACKEND_URL}{path}",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            response.read()
            return response.status, (time.perf_counter() - start) * 1000
    except urllib.error.HTTPError as exc:
        exc.read()
        return exc.code, (time.perf_counter() - start) * 1000


def http_get(path: str) -> tuple[int, float]:
    start = time.perf_counter()
    with urllib.request.urlopen(f"{BACKEND_URL}{path}", timeout=30) as response:
        response.read()
        return response.status, (time.perf_counter() - start) * 1000


def http_post_multipart(path: str, filename: str, content: bytes) -> tuple[int, float]:
    boundary = "maintainai-benchmark-boundary"
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{filename}"\r\n'
        f"Content-Type: text/csv\r\n\r\n"
    ).encode() + content + f"\r\n--{boundary}--\r\n".encode()
    request = urllib.request.Request(
        f"{BACKEND_URL}{path}",
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            response.read()
            return response.status, (time.perf_counter() - start) * 1000
    except urllib.error.HTTPError as exc:
        exc.read()
        return exc.code, (time.perf_counter() - start) * 1000


def start_backend(db_path: Path) -> subprocess.Popen:
    """Start uvicorn with an isolated temporary database (localhost only)."""
    process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.app.main:create_app", "--factory",
         "--host", "127.0.0.1", "--port", "8000"],
        cwd=REPO_ROOT,
        env={
            "DB_PATH": str(db_path),
            "APP_HOST": "127.0.0.1",
            "APP_PORT": "8000",
            "MPLBACKEND": "Agg",
            "PATH": "/usr/bin:/bin:/usr/local/bin",
        },
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return process


def wait_until_healthy(timeout_s: float = 60) -> bool:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(f"{BACKEND_URL}/api/health", timeout=2) as response:
                if response.status == 200:
                    return True
        except Exception:
            time.sleep(0.05)
    return False


def measure_startup_times(db_path: Path, runs: int) -> tuple[list[float], subprocess.Popen]:
    """Restart the backend `runs` times and record cold-start-to-healthy."""
    startup_ms: list[float] = []
    process: subprocess.Popen | None = None
    for _ in range(runs):
        if process is not None:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
        start = time.perf_counter()
        process = start_backend(db_path)
        if not wait_until_healthy(60):
            raise RuntimeError("backend failed to become healthy during startup measurement")
        startup_ms.append((time.perf_counter() - start) * 1000)
    return startup_ms, process  # type: ignore[return-value]


def main() -> int:
    parser = argparse.ArgumentParser(description="T14 performance benchmark.")
    parser.add_argument("--out", default="reports/t14_performance_benchmark.json")
    args = parser.parse_args()

    environment = {
        "platform": platform.platform(),
        "os": platform.system(),
        "machine": platform.machine(),
        "python": platform.python_version(),
        "processor": platform.processor() or platform.machine(),
        "cpu_count": __import__("os").cpu_count(),
    }

    with tempfile.TemporaryDirectory(prefix="maintain_ai_t14_") as tmp:
        db_path = Path(tmp) / "benchmark.db"

        # --- model-only inference latency (direct pipeline, no HTTP) --------
        from ml.predict import load_model, predict_record

        pipeline, metadata, _pointer = load_model()
        model_version = metadata["model_version"]
        inference_ms: list[float] = []
        for i in range(SAMPLES_SINGLE + WARMUP_SINGLE):
            record = ILLUSTRATIVE_RECORDS[i % len(ILLUSTRATIVE_RECORDS)]
            start = time.perf_counter()
            predict_record(pipeline, metadata, record)
            if i >= WARMUP_SINGLE:
                inference_ms.append((time.perf_counter() - start) * 1000)

        # --- HTTP measurement against the real running backend -------------
        process = start_backend(db_path)
        if not wait_until_healthy(60):
            print("backend did not become healthy", file=sys.stderr)
            return 1

        try:
            # Documented warm-up (sequential single predictions).
            for i in range(WARMUP_SINGLE):
                status, _ = http_post_json("/api/predict", ILLUSTRATIVE_RECORDS[i % len(ILLUSTRATIVE_RECORDS)])
                if status != 201:
                    print(f"warm-up prediction returned HTTP {status}", file=sys.stderr)
                    return 1

            predict_status: dict[int, int] = {}
            predict_ms: list[float] = []
            for i in range(SAMPLES_SINGLE):
                record = ILLUSTRATIVE_RECORDS[i % len(ILLUSTRATIVE_RECORDS)]
                status, elapsed = http_post_json("/api/predict", record)
                predict_status[status] = predict_status.get(status, 0) + 1
                predict_ms.append(elapsed)

            summary_status: dict[int, int] = {}
            summary_ms: list[float] = []
            for _ in range(SAMPLES_SUMMARY):
                status, elapsed = http_get("/api/data/summary")
                summary_status[status] = summary_status.get(status, 0) + 1
                summary_ms.append(elapsed)

            health_status: dict[int, int] = {}
            health_ms: list[float] = []
            for _ in range(SAMPLES_SUMMARY):
                status, elapsed = http_get("/api/health")
                health_status[status] = health_status.get(status, 0) + 1
                health_ms.append(elapsed)

            # --- batch latency (5 uploads x 250 rows; non-persisting) ------
            csv_rows = BATCH_CSV_TEMPLATE + "".join(
                f"{r['machine_type']},{r['air_temperature']},{r['process_temperature']},"
                f"{r['rotational_speed']},{r['torque']},{r['tool_wear']}\n"
                for r in (ILLUSTRATIVE_RECORDS * 84)[:BATCH_ROWS]
            )
            batch_status: dict[int, int] = {}
            batch_ms: list[float] = []
            batch_rows_processed: list[int] = []
            for _ in range(BATCH_UPLOADS):
                status, elapsed = http_post_multipart(
                    "/api/predict/batch", "benchmark_batch.csv", csv_rows.encode()
                )
                batch_status[status] = batch_status.get(status, 0) + 1
                batch_ms.append(elapsed)
                if status == 200:
                    # Read valid_rows from the response body one more time.
                    request = urllib.request.Request(
                        f"{BACKEND_URL}/api/predict/batch",
                        data=(
                            "--b\r\n"
                            'Content-Disposition: form-data; name="file"; filename="r.csv"\r\n'
                            "Content-Type: text/csv\r\n\r\n"
                        ).encode() + csv_rows.encode() + b"\r\n--b--\r\n",
                        headers={"Content-Type": "multipart/form-data; boundary=b"},
                        method="POST",
                    )
                    with urllib.request.urlopen(request, timeout=120) as response:
                        body = json.loads(response.read())
                        batch_rows_processed.append(body["valid_rows"])
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()

        # --- application startup time (cold start, `runs` restarts) --------
        startup_ms, process = measure_startup_times(db_path, STARTUP_RUNS)
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()

    target_ms = 1000.0
    p95_predict = percentile(predict_ms, 95)
    report = {
        "test": "T14 - local latency and performance measurement",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "method": {
            "backend": "real uvicorn server on 127.0.0.1:8000 (localhost only)",
            "database": "isolated temporary SQLite file (deleted after run)",
            "records": "dedicated illustrative records (no held-out test data)",
            "warmup_single_predictions": WARMUP_SINGLE,
            "samples_single_predictions": SAMPLES_SINGLE,
            "samples_data_summary": SAMPLES_SUMMARY,
            "batch_uploads": BATCH_UPLOADS,
            "batch_rows_per_upload": BATCH_ROWS,
            "startup_runs": STARTUP_RUNS,
            "timer": "time.perf_counter (monotonic)",
            "client": "python urllib (sequential, no concurrency, no retries)",
        },
        "environment": environment,
        "model_version": model_version,
        "results": {
            "model_only_inference": stats_block(inference_ms),
            "api_end_to_end_predict": {
                **stats_block(predict_ms),
                "status_counts": predict_status,
            },
            "api_data_summary": {"stats": stats_block(summary_ms), "status_counts": summary_status},
            "api_health": {"stats": stats_block(health_ms), "status_counts": health_status},
            "batch_processing_per_upload": {
                "stats": stats_block(batch_ms),
                "status_counts": batch_status,
                "rows_per_upload_valid": batch_rows_processed,
            },
            "application_startup": stats_block(startup_ms),
        },
        "target": {
            "metric": "single-prediction end-to-end p95 latency",
            "target_ms": target_ms,
            "measured_p95_ms": round(p95_predict, 3),
            "target_met": bool(p95_predict < target_ms),
        },
        "notes": [
            "The estimated failure score is an uncalibrated model output on the synthetic "
            "AI4I 2020 benchmark; latency numbers say nothing about real-plant reliability.",
            "The held-out test partition was not used: this benchmark never re-evaluates "
            "benchmark metrics, it only measures request latency.",
            "Batch uploads are non-persisting by design; the single predictions persisted to "
            "the temporary database which is deleted after the run.",
        ],
    }

    out_path = REPO_ROOT / args.out
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(f"Model-only inference  : median {report['results']['model_only_inference']['median_ms']:.2f} ms, p95 {report['results']['model_only_inference']['p95_ms']:.2f} ms")
    print(f"API predict (e2e)     : median {report['results']['api_end_to_end_predict']['median_ms']:.2f} ms, p95 {report['results']['api_end_to_end_predict']['p95_ms']:.2f} ms (target < 1000 ms: {'MET' if report['target']['target_met'] else 'NOT MET'})")
    print(f"API data summary      : median {report['results']['api_data_summary']['stats']['median_ms']:.2f} ms")
    print(f"Batch ({BATCH_ROWS} rows)     : median {report['results']['batch_processing_per_upload']['stats']['median_ms']:.2f} ms per upload")
    print(f"App startup           : median {report['results']['application_startup']['median_ms']:.2f} ms over {STARTUP_RUNS} runs")
    print(f"Report written to {out_path.relative_to(REPO_ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
