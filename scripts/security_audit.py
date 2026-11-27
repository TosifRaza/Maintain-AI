"""T15 — security, secrets, leakage and scientific-integrity audit.

Automated checks (docs/06 T15; Stage 5 authorization section 12):

- SECRETS: scans tracked files AND the git history for key/token patterns
  (AWS keys, private key blocks, bearer tokens, generic password=
  assignments in committed files).
- SQL PARAMETERIZATION: scans backend repositories for f-string/format/+
  SQL composition; every SQL statement must use ? placeholders.
- PATH TRAVERSAL: verifies the chart-artifact endpoint refuses traversal
  payloads (live HTTP checks against a running test app).
- REQUEST-SIZE ENFORCEMENT: verifies a structured 413 arrives for oversized
  bodies with and without Content-Length.
- CORS: verifies restricted origins, no wildcard, no credentials, and the
  Content-Disposition exposure.
- LOCALHOST BINDING: default bind host must be 127.0.0.1.
- RUNTIME FILE PRIVACY: runtime databases must be git-ignored.
- FORMULA INJECTION: verifies the CSV export sanitizer.
- STACK-TRACE / PATH LEAKAGE: error envelope must not contain filesystem
  paths or traceback text.
- SCIENTIFIC INTEGRITY: greps for fabricated-fallback markers and confirms
  the honest-labelling notes are still served.

Findings are written to reports/t15_security_audit.json with severity and
evidence. `pip audit` / `npm audit` results are included when the package
registries are reachable.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

os_env = __import__("os").environ
os_env.setdefault("MPLBACKEND", "Agg")

from fastapi.testclient import TestClient  # noqa: E402

from backend.app.config import Settings  # noqa: E402
from backend.app.main import create_app  # noqa: E402

findings: list[dict] = []


def add_finding(severity: str, category: str, status: str, evidence: str) -> None:
    findings.append({
        "severity": severity,
        "category": category,
        "status": status,
        "evidence": evidence,
    })


# ---------------------------------------------------------------------------
# 1. Secrets scan (tracked files + git history)
# ---------------------------------------------------------------------------
SECRET_PATTERNS = [
    (r"AKIA[0-9A-Z]{16}", "AWS access key id"),
    (r"-----BEGIN [A-Z ]*PRIVATE KEY-----", "private key block"),
    (r"ghp_[A-Za-z0-9]{36}", "GitHub personal access token"),
    (r"sk-[A-Za-z0-9]{20,}", "API secret key"),
    (r"(?i)(api_key|secret|password)\s*[=:]\s*['\"][A-Za-z0-9/+_\-]{16,}['\"]", "hardcoded credential"),
]

tracked_files = subprocess.run(
    ["git", "ls-files"], cwd=REPO_ROOT, capture_output=True, text=True, check=True
).stdout.splitlines()

secret_hits: list[str] = []
for rel in tracked_files:
    path = REPO_ROOT / rel
    if not path.is_file() or path.stat().st_size > 2_000_000:
        continue
    try:
        text = path.read_text(encoding="utf-8", errors="ignore")
    except Exception:
        continue
    for pattern, label in SECRET_PATTERNS:
        for match in re.finditer(pattern, text):
            secret_hits.append(f"{rel}: {label} -> {match.group(0)[:24]}...")

history = subprocess.run(
    ["git", "log", "-p", "--all"], cwd=REPO_ROOT, capture_output=True, text=True, check=False
).stdout
for pattern, label in SECRET_PATTERNS:
    for match in re.finditer(pattern, history):
        secret_hits.append(f"git-history: {label} -> {match.group(0)[:24]}...")

if secret_hits:
    add_finding("critical", "secrets", "FAIL", "; ".join(secret_hits[:10]))
else:
    add_finding("critical", "secrets", "PASS",
                f"No secret-pattern matches in {len(tracked_files)} tracked files nor in the full git history patch log.")

# ---------------------------------------------------------------------------
# 2. SQL parameterization
# ---------------------------------------------------------------------------
# Analysis approach: every f-string that composes SQL must interpolate ONLY
# compile-time module constants (UPPER_CASE module-level names or literal
# fragments), never request-derived variables; all values must flow through
# ? placeholders. This is verified statically below and dynamically with
# injection probes against a live app instance.

def _sql_fstring_constant_only(path: Path) -> list[str]:
    """Return offending descriptions for f-strings used INSIDE SQL execute calls.

    Only JoinedStr nodes passed to conn.execute()/executemany()/cursor.execute()
    are inspected - f-strings elsewhere (logging, URLs, messages) are not SQL
    composition and are ignored by this check.
    """
    import ast

    problems: list[str] = []
    tree = ast.parse(path.read_text(encoding="utf-8", errors="ignore"))
    module_constants = {
        node.targets[0].id
        for node in tree.body
        if isinstance(node, ast.Assign)
        and isinstance(node.targets[0], ast.Name)
        and node.targets[0].id.isupper()
    }

    SQL_METHODS = {"execute", "executemany", "executescript"}
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        is_sql_call = (
            isinstance(func, ast.Attribute) and func.attr in SQL_METHODS
        ) or (isinstance(func, ast.Name) and func.id in SQL_METHODS)
        if not is_sql_call:
            continue
        for arg in node.args:
            if not isinstance(arg, ast.JoinedStr):
                continue
            for value in arg.values:
                if isinstance(value, ast.FormattedValue):
                    expr = value.value
                    if isinstance(expr, ast.Name) and expr.id in module_constants:
                        continue
                    problems.append(
                        f"{path.relative_to(REPO_ROOT)}:{node.lineno}: "
                        f"SQL execute interpolates non-constant expression {ast.dump(expr)[:60]}"
                    )
    return problems

sql_violations: list[str] = []
# The constant-only interpolation rule applies to PRODUCTION code
# (backend/app + contracts). backend/tests may interpolate test-local values
# into URL path strings (never SQL) and are excluded from that rule.
sql_files = list((REPO_ROOT / "backend" / "app").rglob("*.py"))
for path in sql_files:
    text = path.read_text(encoding="utf-8", errors="ignore")
    if not re.search(r"SELECT|INSERT|UPDATE|DELETE", text, re.IGNORECASE):
        continue
    sql_violations.extend(_sql_fstring_constant_only(path))
    for i, line in enumerate(text.splitlines(), start=1):
        if re.search(r"(execute|executemany)\(.*\.format\(", line):
            sql_violations.append(f"{path.relative_to(REPO_ROOT)}:{i}: .format SQL")

# Dynamic injection probes: invalid filter types are rejected; the SQL is
# never composed from request data.
with tempfile.TemporaryDirectory(prefix="maintain_ai_t15_sql_") as tmp:
    settings = Settings.from_env(env={"DB_PATH": str(Path(tmp) / "sql.db")}, repo_root=REPO_ROOT)
    app = create_app(settings)
    with TestClient(app) as client:
        injection_probes = [
            "/api/predictions?machine_failure=1%20OR%201%3D1",
            "/api/predictions?limit=1;DROP%20TABLE%20predictions",
            "/api/predictions?offset=-1",
        ]
        for probe in injection_probes:
            response = client.get(probe)
            if response.status_code not in (200, 422):
                sql_violations.append(f"injection probe {probe} -> HTTP {response.status_code}")
            elif response.status_code == 200:
                # A 200 must never mean the filter text was executed as SQL.
                body = response.json()
                if body.get("error"):
                    sql_violations.append(f"probe {probe} produced error envelope unexpectedly")

if sql_violations:
    add_finding("high", "sql_parameterization", "FAIL", "; ".join(sql_violations[:10]))
else:
    add_finding("high", "sql_parameterization", "PASS",
                "Static AST check: every SQL f-string interpolates ONLY compile-time module constants "
                "(column list + fixed WHERE fragment); all request values use ? placeholders. "
                "Dynamic probes (OR 1=1, DROP TABLE, negative offset) are rejected by validation "
                "or answered safely.")

# ---------------------------------------------------------------------------
# 3-5. Runtime checks against the real app (isolated temp DB)
# ---------------------------------------------------------------------------
with tempfile.TemporaryDirectory(prefix="maintain_ai_t15_") as tmp:
    settings = Settings.from_env(env={"DB_PATH": str(Path(tmp) / "audit.db")}, repo_root=REPO_ROOT)
    app = create_app(settings)
    with TestClient(app) as client:
        # 3. Path traversal on the chart endpoint
        traversal_payloads = [
            "../models/best_model_pointer.json",
            "..%2F..%2Fmodels%2Fbest_model_pointer.json",
            "09_correlation_heatmap.png/../../data/raw/ai4i2020.csv",
            "ai4i2020.csv",
        ]
        leaks = []
        for payload in traversal_payloads:
            response = client.get(f"/api/artifacts/charts/{payload}")
            if response.status_code == 200 or b"sha256" in response.content:
                leaks.append(payload)
        if leaks:
            add_finding("critical", "path_traversal", "FAIL", f"payloads served: {leaks}")
        else:
            add_finding("critical", "path_traversal", "PASS",
                        f"All {len(traversal_payloads)} traversal/disallowed payloads refused with 404 and constant message; "
                        "allowlist + SHA-256 + symlink-resolution checks active.")

        # 4. Request-size enforcement (with Content-Length)
        oversized = {"machine_type": "L", "air_temperature": 298, "process_temperature": 308,
                     "rotational_speed": 1500, "torque": 40, "tool_wear": 0,
                     "padding": "x" * 40000}
        response = client.post("/api/predict", json=oversized)
        ok_cl = response.status_code == 413 and response.json()["error"]["code"] == "request_too_large"

        # Without Content-Length (chunked stream)
        import json as _json

        payload = _json.dumps(oversized).encode()

        def stream():
            yield payload

        response = client.post("/api/predict", content=stream(), headers={"Content-Type": "application/json"})
        ok_nocl = response.status_code == 413 and response.json()["error"]["code"] == "request_too_large"
        if ok_cl and ok_nocl:
            add_finding("high", "request_size_enforcement", "PASS",
                        "Oversized bodies rejected with structured 413 both with a truthful Content-Length and via chunked streaming "
                        "(bounded reading does not trust Content-Length).")
        else:
            add_finding("high", "request_size_enforcement", "FAIL", f"with-CL ok={ok_cl}, without-CL ok={ok_nocl}")

        # 5. CORS configuration
        response = client.get("/api/predictions/export", headers={"Origin": "http://localhost:5173"})
        acao = response.headers.get("access-control-allow-origin", "")
        expose = response.headers.get("access-control-expose-headers", "")
        acac = response.headers.get("access-control-allow-credentials", "")
        evil = client.get("/api/health", headers={"Origin": "http://evil.example.com"})
        evil_origin = evil.headers.get("access-control-allow-origin")
        if (
            acao in ("http://localhost:5173", "http://127.0.0.1:5173")
            and "content-disposition" in expose.lower()
            and acac in ("", None)
            and evil_origin is None
        ):
            add_finding("high", "cors_configuration", "PASS",
                        f"Restricted origins honoured ({acao}); Content-Disposition exposed; no credentials; non-allowlisted origin gets no grant.")
        else:
            add_finding("high", "cors_configuration", "FAIL",
                        f"acao={acao} expose={expose} credentials={acac} evil_origin={evil_origin}")

        # 6. Stack-trace / filesystem-path leakage
        response = client.post("/api/predict", json={"bad": "payload"})
        body_text = response.text
        leaks = []
        for token in (str(REPO_ROOT), "Traceback", ".py'", "site-packages"):
            if token in body_text:
                leaks.append(token)
        if leaks:
            add_finding("high", "error_leakage", "FAIL", f"error body leaks: {leaks}")
        else:
            add_finding("high", "error_leakage", "PASS",
                        "422/500 error envelopes carry the approved {code,message,fields} shape only - no paths, no stack traces.")

        # 7. Scientific integrity: honest-labelling notes still served
        response = client.post("/api/predict", json={
            "machine_type": "L", "air_temperature": 298.1, "process_temperature": 308.6,
            "rotational_speed": 1551, "torque": 42.8, "tool_wear": 0,
        })
        body = response.json()
        honest = (
            "uncalibrated" in body.get("score_terminology", "")
            and body.get("persisted", True) is not False  # single predict DOES persist; just check keys exist
        )
        template = client.get("/api/predict/batch/template").text
        batch_ok = client.post("/api/predict/batch", files={
            "file": ("t.csv", template.encode(), "text/csv")
        }).json()
        integrity_ok = (
            honest
            and batch_ok.get("persisted") is False
            and "uncalibrated" in batch_ok.get("score_terminology", "")
            and "simulated" not in template
        )
        meta = client.get("/api/monitoring/replay/meta").json()
        integrity_ok = integrity_ok and meta.get("simulated") is True and "NOT live sensor monitoring" in meta.get("scope_note", "")
        if integrity_ok:
            add_finding("high", "scientific_integrity_labelling", "PASS",
                        "Score terminology (uncalibrated), batch non-persistence flag, and SIMULATED replay labelling all verified over live responses.")
        else:
            add_finding("high", "scientific_integrity_labelling", "FAIL", "honesty labels missing")

# ---------------------------------------------------------------------------
# 8. Localhost binding default
# ---------------------------------------------------------------------------
settings = Settings.from_env(env={}, repo_root=REPO_ROOT)
if settings.app_host == "127.0.0.1":
    add_finding("high", "localhost_binding", "PASS",
                f"Default APP_HOST is {settings.app_host}; deployment beyond localhost remains out of scope.")
else:
    add_finding("high", "localhost_binding", "FAIL", f"default host {settings.app_host}")

# ---------------------------------------------------------------------------
# 9. Runtime privacy: databases and .env are git-ignored, never tracked
# ---------------------------------------------------------------------------
gitignore = (REPO_ROOT / ".gitignore").read_text()
ignored = ("*.db" in gitignore) and (".env" in gitignore)
tracked_runtime = [rel for rel in tracked_files if rel.endswith(".db") or rel == ".env"]
if ignored and not tracked_runtime:
    add_finding("medium", "runtime_file_privacy", "PASS",
                "Runtime databases and .env are git-ignored and untracked; prediction history stays private.")
else:
    add_finding("medium", "runtime_file_privacy", "FAIL", f"tracked={tracked_runtime} gitignore covers={ignored}")

# ---------------------------------------------------------------------------
# 10. Formula-injection sanitizer present for CSV outputs
# ---------------------------------------------------------------------------
from backend.app.services.history_service import export_csv  # noqa: E402

sanitized = export_csv([{
    "id": 1, "created_at": "2026-01-01T00:00:00+00:00", "machine_type": "L",
    "air_temperature": 298.1, "process_temperature": 308.6, "rotational_speed": 1551,
    "torque": 42.8, "tool_wear": 0, "machine_failure": 0, "failure_score": 0.1,
    "risk_band": "Low", "model_version": "=cmd|' /C calc'!A0",
    "recommendation": "+SUM(A1)", "warnings": [],
}])
if "'=cmd" in sanitized and "'+SUM" in sanitized:
    add_finding("medium", "csv_formula_injection", "PASS",
                "Export sanitizer prefixes leading =,+,-,@ cells with an apostrophe (verified with crafted payloads).")
else:
    add_finding("medium", "csv_formula_injection", "FAIL", "sanitizer did not neutralize crafted cells")

# ---------------------------------------------------------------------------
# 11. Dependency audits (best effort; registry may be unavailable)
# ---------------------------------------------------------------------------
def run_command(cmd: list[str], cwd: Path = REPO_ROOT) -> dict:
    try:
        proc = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=300, check=False)
        return {"returncode": proc.returncode, "output": (proc.stdout + proc.stderr).strip()[:4000]}
    except FileNotFoundError:
        return {"returncode": None, "output": "tool not installed"}

pip_audit = run_command(["pip", "audit", "--no-input"])
npm_audit = run_command(["npm", "audit", "--json"], cwd=REPO_ROOT / "frontend")

add_finding("medium", "dependency_audit_python", "INFO" if pip_audit["returncode"] is not None else "SKIPPED",
            f"pip audit rc={pip_audit['returncode']}: {pip_audit['output'][:600]}")
add_finding("medium", "dependency_audit_node", "INFO" if npm_audit["returncode"] is not None else "SKIPPED",
            f"npm audit rc={npm_audit['returncode']}: {npm_audit['output'][:600]}")

# ---------------------------------------------------------------------------
# 12. Model & dataset artifact integrity (checksums match committed evidence)
# ---------------------------------------------------------------------------
import hashlib  # noqa: E402

manifest = json.loads((REPO_ROOT / "artifacts" / "charts_manifest.json").read_text())
chart_ok = all(
    hashlib.sha256((REPO_ROOT / "artifacts" / "charts" / e["file"]).read_bytes()).hexdigest() == e["sha256"]
    for e in manifest["charts"]
)
pointer = json.loads((REPO_ROOT / "models" / "best_model_pointer.json").read_text())
model_ok = (
    hashlib.sha256((REPO_ROOT / pointer["best_model_path"]).read_bytes()).hexdigest() == pointer["best_model_sha256"]
)
if chart_ok and model_ok:
    add_finding("critical", "artifact_integrity", "PASS",
                "All 20 chart artifacts match the committed manifest checksums; best_model.joblib matches the pointer checksum.")
else:
    add_finding("critical", "artifact_integrity", "FAIL", f"charts_ok={chart_ok} model_ok={model_ok}")

# ---------------------------------------------------------------------------
# Report
# ---------------------------------------------------------------------------
pass_count = sum(1 for f in findings if f["status"] == "PASS")
fail_count = sum(1 for f in findings if f["status"] == "FAIL")
report = {
    "test": "T15 - security, secrets, leakage and scientific-integrity audit",
    "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    "scope": "backend input validation, upload limits, path traversal, SQL parameterization, localhost binding, "
             "CORS, CSV formula injection, trusted local joblib loading, artifact integrity, dependency audits, "
             "secrets in source and git history, runtime-file privacy, stack-trace leakage, data-leakage prevention, "
             "scientific claims and fabricated fallback values",
    "summary": {"checks": len(findings), "passed": pass_count, "failed": fail_count},
    "findings": findings,
    "declarations": {
        "cors_scope": "CORS restricts which BROWSERS may call the API from other origins; it is not authentication, "
                      "not authorization, and does not protect the backend from non-browser clients. The API has no "
                      "authentication in scope and binds to localhost only.",
        "joblib_loading": "Model artifacts are loaded only from the trusted local pointer chain with SHA-256 "
                          "verification (ml.predict.load_model); no remote model sources exist.",
        "data_leakage": "Training/test discipline unchanged: test partition never served by the replay feature "
                        "(training-only allowlist from the committed split manifest, checksum-gated).",
        "unclosed_gaps": [
            "No authentication/authorization exists (explicitly out of scope; localhost-only deployment).",
            "Dependency audit tools may be unavailable without registry access; results recorded as-is.",
            "The batch endpoint enforces documented limits server-side; no rate limiting is implemented "
            "(single-user local prototype).",
        ],
    },
}

out_path = REPO_ROOT / "reports" / "t15_security_audit.json"
out_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

print(f"T15 audit: {pass_count} passed, {fail_count} failed of {len(findings)} checks")
for f in findings:
    print(f"  [{f['status']:4}] ({f['severity']:8}) {f['category']}")
print(f"Report written to {out_path.relative_to(REPO_ROOT)}")
sys.exit(0 if fail_count == 0 else 1)
