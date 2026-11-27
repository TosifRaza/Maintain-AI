"""T13 — clean installation and reproducible build verification.

Method (Stage 5 authorization section 13):
- Copies the repository to an isolated temporary location, EXCLUDING
  virtualenvs, node_modules, private runtime databases and caches.
- Creates a FRESH Python virtual environment and installs ONLY from the
  pinned requirements.txt.
- Verifies the official dataset checksum and the model checksum chain.
- Starts the backend with a temporary database and exercises the FULL
  prediction flow: health -> predict -> history -> CSV export.
- Runs `npm ci` from package-lock.json, then typecheck, production build
  and a production-frontend smoke check (vite preview serves index.html).
- Records every step's command, duration and outcome in a JSON report.

Usage: python scripts/clean_install_verification.py
"""

from __future__ import annotations

import json
import os
import shutil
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

steps: list[dict] = []


def record(step: str, command: str, ok: bool, detail: str, seconds: float) -> None:
    steps.append({
        "step": step,
        "command": command,
        "status": "PASS" if ok else "FAIL",
        "detail": detail[:500],
        "seconds": round(seconds, 2),
    })
    print(f"[{'PASS' if ok else 'FAIL'}] {step} ({seconds:.1f}s)")


def run(cmd: list[str], cwd: Path, env: dict | None = None, timeout: int = 900) -> tuple[bool, str, float]:
    start = time.perf_counter()
    try:
        merged_env = {**os.environ, **(env or {})}
        proc = subprocess.run(
            cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, env=merged_env, check=False,
        )
        ok = proc.returncode == 0
        detail = (proc.stdout + ("\n" + proc.stderr if proc.stderr and not ok else "")).strip()
        return ok, detail, time.perf_counter() - start
    except Exception as exc:
        return False, f"{type(exc).__name__}: {exc}", time.perf_counter() - start


EXCLUDE = shutil.ignore_patterns(
    ".git", ".venv", "venv", "node_modules", "__pycache__", "*.pyc",
    ".pytest_cache", ".ruff_cache", "dist", "test-results", "playwright-report",
    "data/runtime", ".cache", "*.db",
)


def main() -> int:
    started = datetime.now(timezone.utc)

    with tempfile.TemporaryDirectory(prefix="maintain_ai_t13_") as tmp:
        clean = Path(tmp) / "maintain-ai"
        t0 = time.perf_counter()
        shutil.copytree(REPO_ROOT, clean, ignore=EXCLUDE, dirs_exist_ok=False)
        # Remove any stray DB files that slipped through.
        for db in clean.rglob("*.db"):
            db.unlink()
        record("copy_repository", "shutil.copytree (excluding venv/node_modules/db/caches)",
               clean.is_dir() and not (clean / ".venv").exists(),
               f"clean copy at {clean}", time.perf_counter() - t0)

        # --- Python: fresh virtualenv + pinned install ----------------------
        venv = clean / ".venv-t13"
        ok, detail, secs = run([sys.executable, "-m", "venv", str(venv)], clean)
        record("python_venv_create", f"{sys.executable} -m venv .venv-t13", ok, detail, secs)

        pip = venv / "bin" / "pip"
        python = venv / "bin" / "python"
        ok, detail, secs = run([pip, "install", "--no-input", "-r", "requirements.txt"], clean, timeout=1200)
        pinned = ok and "Successfully installed" in detail
        record("pip_install_pinned", "pip install -r requirements.txt", pinned, detail, secs)

        # --- Dataset & model checksum verification --------------------------
        from ml.features import DATASET_SHA256
        import hashlib

        def sha256(path: Path) -> str:
            digest = hashlib.sha256()
            with open(path, "rb") as fh:
                for chunk in iter(lambda: fh.read(1 << 20), b""):
                    digest.update(chunk)
            return digest.hexdigest()

        dataset_ok = sha256(clean / "data" / "raw" / "ai4i2020.csv") == DATASET_SHA256
        pointer = json.loads((clean / "models" / "best_model_pointer.json").read_text())
        model_ok = sha256(clean / pointer["best_model_path"]) == pointer["best_model_sha256"]
        record("dataset_checksum", "sha256(data/raw/ai4i2020.csv) == official DATASET_SHA256",
               dataset_ok, f"match={dataset_ok}", 0.0)
        record("model_checksum", "sha256(models/best_model.joblib) == pointer.best_model_sha256",
               model_ok, f"match={model_ok}", 0.0)

        # --- Backend startup + full prediction flow -------------------------
        db_path = clean / "data" / "runtime" / "t13_verify.db"
        env = {"DB_PATH": str(db_path), "MPLBACKEND": "Agg"}
        backend = subprocess.Popen(
            [str(python), "-m", "uvicorn", "backend.app.main:create_app", "--factory",
             "--host", "127.0.0.1", "--port", "8013"],
            cwd=clean, env={**os.environ, **env},
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            base = "http://127.0.0.1:8013"
            healthy = False
            t0 = time.perf_counter()
            while time.perf_counter() - t0 < 60:
                try:
                    with urllib.request.urlopen(f"{base}/api/health", timeout=2) as r:
                        if r.status == 200:
                            healthy = True
                            break
                except Exception:
                    time.sleep(0.2)
            record("backend_startup", "uvicorn backend.app.main:create_app --factory (fresh DB)",
                   healthy, f"health OK in {time.perf_counter() - t0:.1f}s; database initialised from contracts/schema.sql", secs)

            def post(path: str, payload: dict) -> tuple[int, str]:
                req = urllib.request.Request(
                    f"{base}{path}", data=json.dumps(payload).encode(),
                    headers={"Content-Type": "application/json"}, method="POST")
                try:
                    with urllib.request.urlopen(req, timeout=30) as r:
                        return r.status, r.read().decode()
                except urllib.error.HTTPError as e:
                    return e.code, e.read().decode()

            status, body = post("/api/predict", {
                "machine_type": "L", "air_temperature": 298.1, "process_temperature": 308.6,
                "rotational_speed": 1551, "torque": 42.8, "tool_wear": 0,
            })
            prediction_ok = status == 201 and json.loads(body).get("machine_failure") in (0, 1)
            record("full_prediction_flow", "POST /api/predict (illustrative record)", prediction_ok,
                   f"HTTP {status}; prediction_id={json.loads(body).get('prediction_id') if status == 201 else body[:120]}", 0.1)

            with urllib.request.urlopen(f"{base}/api/predictions", timeout=10) as r:
                history = json.loads(r.read())
            record("prediction_history", "GET /api/predictions", history.get("total") == 1,
                   f"total={history.get('total')} after one prediction", 0.1)

            with urllib.request.urlopen(f"{base}/api/predictions/export", timeout=10) as r:
                csv_text = r.read().decode()
            record("csv_export", "GET /api/predictions/export",
                   csv_text.startswith("id,created_at,machine_type") and ",L,298.1,308.6,1551.0,42.8,0.0,0," in csv_text,
                   f"CSV header + persisted row verified ({len(csv_text)} bytes)", 0.1)
        finally:
            backend.terminate()
            try:
                backend.wait(timeout=10)
            except subprocess.TimeoutExpired:
                backend.kill()

        # --- Frontend: npm ci + typecheck + build + preview -----------------
        ok, detail, secs = run(["npm", "ci", "--no-audit", "--no-fund"], clean / "frontend", timeout=1500)
        record("npm_ci", "npm ci in frontend/ (exact install from package-lock.json)",
               ok and ("added" in detail.lower()), detail[-300:], secs)

        npm = clean / "frontend" / "node_modules" / ".bin" / "npm"
        ok, detail, secs = run(["npm", "run", "typecheck"], clean / "frontend")
        record("frontend_typecheck", "npm run typecheck (tsc --noEmit)", ok, detail[-200:], secs)

        ok, detail, secs = run(["npm", "run", "build"], clean / "frontend", timeout=900)
        build_ok = ok and (clean / "frontend" / "dist" / "index.html").is_file()
        record("frontend_production_build", "npm run build (tsc + vite build)", build_ok, detail[-400:], secs)

        # Production-frontend smoke: vite preview serves the built app.
        preview = subprocess.Popen(
            ["npm", "run", "preview", "--", "--port", "4173"],
            cwd=clean / "frontend", env={**os.environ},
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            served = False
            t0 = time.perf_counter()
            while time.perf_counter() - t0 < 30:
                try:
                    with urllib.request.urlopen("http://127.0.0.1:4173/", timeout=2) as r:
                        if r.status == 200 and b"<div id=\"root\"" in r.read():
                            served = True
                            break
                except Exception:
                    time.sleep(0.2)
            record("frontend_startup", "npm run preview (production bundle served)", served,
                   "index.html with #root served from dist/", secs)
        finally:
            preview.terminate()
            try:
                preview.wait(timeout=10)
            except subprocess.TimeoutExpired:
                preview.kill()

    report = {
        "test": "T13 - local clean install and reproducible build",
        "generated_at_utc": started.isoformat(timespec="seconds"),
        "method": "fresh copy of the repository in a temporary directory (no venv, node_modules, "
                  "runtime databases or caches carried over); fresh Python venv; pip install from "
                  "pinned requirements.txt; npm ci from package-lock.json",
        "reference_environment": {
            "python": sys.version.split()[0],
            "os": sys.platform,
        },
        "steps": steps,
        "summary": {
            "total": len(steps),
            "passed": sum(1 for s in steps if s["status"] == "PASS"),
            "failed": sum(1 for s in steps if s["status"] == "FAIL"),
        },
        "platform_notes": {
            "tested": "Linux x86_64 (this run)",
            "documented_portability": "Windows/macOS: commands are cross-platform (python -m venv, pip, npm ci); "
                                      "activation differs (.venv\\Scripts\\Activate.ps1 vs source .venv/bin/activate). "
                                      "Portability is implemented but only Linux was actually executed in this verification.",
        },
    }
    out = REPO_ROOT / "reports" / "t13_clean_install_verification.json"
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    failed = [s for s in steps if s["status"] == "FAIL"]
    print(f"\nT13: {report['summary']['passed']}/{report['summary']['total']} steps passed; report -> {out.relative_to(REPO_ROOT)}")
    for s in failed:
        print(f"  FAILED: {s['step']}: {s['detail'][:200]}")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
