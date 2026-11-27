# MAINTAIN AI — Stage 5 Completion Report

Date: 27 November 2026 · Project: MAINTAIN AI — AI-based industrial machine
failure prediction (MCA final-year project) · Repository:
`maintain-ai` (single repo since Stage 1, never pushed to any remote).

Model under service (unchanged from Stage 2, re-verified by checksum in this
stage): `v1.0.0-20261127-decision_tree-2adf8c63` (Decision Tree).

---

## 1. Executive summary

Stage 5 executed the approved authorization in full: mandatory defect fixes,
the three approved API enhancements (A/B/C), the two authorized new features
(Batch Assessment, Simulated Monitoring), the UX/navigation expansion to eight
pages, an accessibility audit with real fixes, frontend performance work, and
the T13/T14/T15 verification exercises, closing with a full re-verification
and a 16-item visual-QA pass.

Final verified state: **237 Python tests passing** (1 environment-dependent
skip, honestly recorded), **82 frontend unit tests passing**, **8 Playwright
tests passing** (18 T09 full-stack scenarios plus accessibility, keyboard,
tabs, reduced-motion and responsive checks), typecheck/lint/production build
green, initial JavaScript payload reduced **706 kB → 195.31 kB (gzip
62.82 kB)** by restructuring, single-prediction end-to-end **p95 7.8 ms
against the 1 s target (met)**, clean-install rehearsal **13/13 PASS**,
security audit **11 PASS / 2 INFO / 0 FAILED**, and 17 real-browser
screenshots covering the 16-item checklist. All requirements in the
authorization are complete; none were deferred or failed. The only honest
residuals are documented: dev-only npm advisories that cannot be fixed within
the no-major-upgrade rule, and one symlink test skipped on a filesystem
without symlink support. The scientific-integrity labels are preserved
everywhere, and Stage 6 has not been started.

## 2. Preflight results (authorization §2)

Recorded verbatim in `reports/stage5_preflight_verification.md` before any
implementation: branch/HEAD state; recomputed SHA-256 of the dataset
(`dc6630cd…56bc8a8e`) and model (`4e71602d…630bc`, byte-identical versioned
artifact); locked split manifest verified (8,000/2,000, seed 42, stratified,
zero overlap); 20-entry checksummed chart manifest; the 168 Python + 57
frontend baselines re-run green; typecheck/lint/build green; Playwright T09
green; live API exercised (201 → history → CSV export → persistence across
restart); real bundle size re-measured instead of trusting prose; and the
Stage 4 screenshot discrepancy resolved: **18 checklist items ↔ 19 files**
(item 11 exists at both 1024 px and 768 px). A post-implementation
re-verification repeated the same checks on the finished code (sections 14–16
below).

## 3. Mandatory defect corrections (authorization §3)

**Prediction error taxonomy** (`frontend/src/utils/predictFailure.ts`, unit
suite `predictFailure.test.ts`): backend-unavailable, timeout, HTTP 422 / 503
envelopes (distinguishing `model_unavailable` / `model_incompatible` /
`persistence_error`), malformed-response and unexpected-server-error cases
each produce a distinct, accurate message. After a POST timeout the UI states
the outcome is **unknown** — it does not claim "not saved" — and directs the
user to check/refresh Prediction History before deciding whether to
re-submit. No automatic retry of any prediction POST exists (asserted by
tests). Stale results are cleared/marked when a new assessment starts.

**API client hardening** (`frontend/src/services/apiClient.ts`): an
already-aborted or caller-cancelled `AbortController` signal is treated
correctly (no phantom request, no misleading error); CSV download timeouts
cover response-body consumption, not just headers; response structural
validation rejects malformed payloads; multipart support added for batch
uploads.

**Cross-platform Playwright**: the backend-for-tests launcher
(`e2e_backend_server.mjs`) uses portable Node APIs instead of Bash-only
commands and runs against an isolated temporary SQLite database
(`data/runtime/e2e_t09.db`); the executing OS is recorded in the T13/T14 JSON
reports (Linux x86_64 in this environment).

**T09 About-page coverage**: the acceptance test now performs real browser
navigation assertions across **all** routes (Stage 4 core pages plus Batch
Assessment, Simulated Monitoring and About Project) — 18 scenarios, not
test-name-only checks.

**Regression tests** were added for every fix; no meaningful test was deleted
anywhere in Stage 5 (`git diff` shows only additions to test files).

Two lint defects found during preflight re-verification were fixed and
committed: a stray semicolon in the T09 spec and a stale-ref cleanup pattern
in `AppShell.tsx`.

## 4. Approved API enhancements (authorization §4)

**(A) `GET /api/artifacts/charts/{name}`** (`backend/app/routes/artifacts.py`
+ `artifacts/charts_manifest.json`): strictly read-only; the name must match
one of the 20 checksummed manifest entries; SHA-256 verified per request;
path-traversal, percent-encoded-traversal and symlink-escape attempts are
refused with a constant 404 envelope; only `image/png` is served with fixed
MIME; 503 when artifacts are unavailable. 211-line test suite covers the
allowlist, traversal payloads, tampered-checksum refusal and MIME. The
endpoint is documented in `docs/04_System_Design.md`, exposed in the
re-exported OpenAPI 3.1 schema (`artifacts/api/openapi.json`), and covered by
contract-drift tests.

**(B) CORS `Content-Disposition` exposure**: the header is now exposed to the
same restricted origin list; wildcard is still rejected at startup and no
credentials are involved. Dedicated test file
(`test_cors_expose_headers.py`) asserts the header reaches allow-listed
origins and that non-listed origins get no grant. Documentation keeps the
honest framing: CORS is a browser sharing policy, not authentication, and
does not protect the backend from non-browser clients.

**(C) Server-side request-size enforcement**
(`backend/app/middleware/request_size.py`): bounded reading at the ASGI layer
that never trusts `Content-Length`; POST `/api/predict` bodies are limited to
32 KiB and `POST /api/predict/batch` to 1 MiB + 64 KiB of multipart framing;
oversized requests receive a structured
`413 {error:{code:"request_too_large"}}`. Tests probe both truthful
Content-Length and chunked streaming without it. The batch CSV file part
itself is limited to 1 MiB (`file_too_large`).

## 5. New feature 1 — Batch Assessment (authorization §6)

Backend (`routes/batch.py`, `services/batch_service.py`): `POST
/api/predict/batch` accepts multipart CSV up to **1 MiB / 1,000 data rows**
with exactly the six approved headers — missing, extra or duplicate headers
are rejected with actionable 422s. Processing is row-wise: valid rows are
predicted through the same checksum-verified pipeline as single predictions
(equivalence is explicitly tested) and return row number, echoed inputs,
predicted class, failure score, risk band, model version and out-of-range
warnings; invalid rows return per-field errors; a mixed upload yields both
and nothing is ever persisted (a DB row-count test proves it).
`GET /api/predict/batch/template` serves a labelled sample template that is
itself a valid upload. Test coverage includes the authorization's named
cases: empty file, malformed CSV, invalid header, over-limit file and row
count, mixed rows, model-unavailable, and prediction equivalence.

Frontend (`frontend/src/pages/BatchPage.tsx`, 241-line unit suite): the
design language is retained; a drag-and-drop zone is paired with an
accessible file input; upload states are explicit; the results table supports
filtering; the CSV results download re-uses the backend's
formula-injection sanitization; a "Non-persisting by design" notice states
that batch uploads cannot silently populate the saved history. Limits remain
exactly as authorized.

## 6. New feature 2 — Simulated Monitoring (authorization §7)

Backend (`routes/monitoring.py`, `services/replay_service.py`): read-only
replay endpoints (`GET /api/monitoring/replay/meta`,
`GET /api/monitoring/replay/{index}`) walk **actual TRAINING-partition
records** of the official AI4I 2020 dataset in original file order; held-out
rows are never served (tested); no sensor values are invented; each step
returns the record's provenance (UDI, source row), inputs, the recorded label
(clearly separated from the model output) and live inference computed by the
same loaded pipeline; nothing is persisted (tested).

Frontend (`frontend/src/pages/MonitoringPage.tsx`, 197-line unit suite): a
permanent **SIMULATED DATA** badge in the page header and a warning banner
state that this is not live industrial monitoring, not a chronological
history of one physical machine and not a forecast of future failures. The
page provides Start / Pause / Resume / Reset, adjustable replay speed, the
current record number, the four measurement groups, the live prediction card
(score gauge, class, risk band), recent measurements and warning events.
Requests stop on page unmount; overlapping requests are prevented; no
runaway polling. The scientific disclaimers (no real failure-time prediction,
no sensor connectivity, no automated control) are stated verbatim.

## 7. Navigation & UX (authorization §8)

Navigation (desktop sidebar and mobile drawer) now lists **eight** pages —
Overview, Failure Prediction, Batch Assessment, Simulated Monitoring, Dataset
Analytics, Model Lab, Prediction History, About Project — every one
individually covered by T09 navigation assertions and axe scans. The navy
sidebar + teal accent language is unchanged. The prediction form was
compressed with grouped measurement sections (thermal process, mechanical
load) and reduced repeated explanations. Every navigation item and control is
functional (T09 drives them for real).

## 8. Frontend performance optimization (authorization §10)

| Metric | Before (Stage 4) | After (Stage 5) |
|---|---|---|
| Initial JS entry chunk | ~706 kB (single chunk, whole app) | **195.31 kB** |
| Initial JS gzip | ~180 kB | **62.82 kB** |
| Route chunks | — | Analytics 22.3 / Model Lab 21.9 / About 16.4 / Predict 13.4 / Batch 12.7 / Monitoring 12.2 / History 10.2 kB (raw) |
| Chart code (lazy) | inside the entry chunk | 364.40 kB raw / 102.00 kB gzip, loaded on demand |

Mechanism: route-level code splitting with `React.lazy` + `Suspense` and a
lazily imported chart bundle (`lazyCharts.tsx`); loading fallbacks keep UX
stable. `chunkSizeWarningLimit` was **not** raised; the build emits no
oversized-chunk warning because the big dependency is now lazy. No feature
was removed; all suites still exercise the full functionality. All numbers
are from the committed production build output in this repository.

## 9. Backend latency measurement T14 (authorization §11)

`reports/t14_performance_benchmark.json` (method and environment recorded
in-file): real uvicorn server on 127.0.0.1, isolated temporary SQLite DB,
200 single-prediction samples after 20 warm-ups (sequential, no retries),
50 samples each for summary/health, 5 batch uploads of 251 valid rows, 10
startup runs; hardware/OS/Python/model version recorded.

| Measurement | median | p95 | max | notes |
|---|---|---|---|---|
| Model-only inference | 5.504 ms | 5.763 ms | 6.171 ms | n=200 |
| **API end-to-end predict** | **7.392 ms** | **7.801 ms** | 52.372 ms | 200/201 successes, 0 errors |
| Data summary | 1.447 ms | 2.435 ms | 16.015 ms | n=50, 0 errors |
| Health | 1.174 ms | 1.274 ms | 21.396 ms | n=50, 0 errors |
| Batch (251 rows/upload) | 1,382.1 ms | 1,397.6 ms | 1,397.6 ms | 5 uploads, 0 errors |
| Application startup | 1,092.3 ms | 1,138.8 ms | 1,138.8 ms | n=10 |

Target: single-prediction end-to-end p95 ≤ 1,000 ms → **measured 7.801 ms,
target MET**. Honest caveats: localhost, no concurrent load, dedicated
illustrative records (the held-out benchmark was never re-evaluated for
benchmarking).

## 10. Security & dependency audit T15 (authorization §12)

`reports/t15_security_audit.json` + `scripts/security_audit.py`: 13 checks —
**11 PASS, 2 INFO, 0 FAILED**. Passed: no secret patterns in 263 tracked
files or full git history; parameterized SQL (AST-verified; dynamic probes
rejected); path-traversal payloads refused with constant 404s; bounded
request-size enforcement verified with untruthful/chunked lengths; restricted
CORS with no wildcard/credentials and honest framing; error envelopes leak no
paths or stack traces; scientific-integrity labelling intact; formula
injection sanitized; localhost binding; joblib loading through the trusted
checksum chain; runtime DBs kept out of the deliverable.

INFO findings (honest residuals):

1. **Python dependencies**: pip-audit re-run live on the pinned
   requirements → "No known vulnerabilities found" (the T15 JSON itself
   recorded the older `pip audit` command-name miss; the current
   authoritative result is clean).
2. **Node dependencies**: after compatible pin fixes (fastapi 0.165.0,
   python-multipart 0.0.31, vite 5.4.21, react-router-dom 6.30.6, postcss
   8.5.34, pytest 9.0.3 — all full suites re-run green afterwards), `npm
   audit` still reports 14 advisories confined to dev-only tooling
   (vitest/@vitest/mocker/tinypool, the vite dev server's esbuild,
   minimatch via @typescript-eslint) plus one moderate in react-router 6
   (open-redirect via backslash links; SSR-only `deserializeErrors` issue —
   this app is a plain Vite SPA with no SSR and no user-controlled external
   redirects). Fixing them requires the breaking major upgrades vitest 5 /
   vite 8 / react-router-dom 7, which the authorization forbids
   (`npm audit fix --force` and uncontrolled major upgrades are prohibited).
   None of the vulnerable dev packages ship in `dist/`. This is documented
   rather than hidden.

## 11. Clean installation T13 (authorization §13)

`reports/t13_clean_install_verification.json` + `scripts/
clean_install_verification.py`: fresh repository copy into a temporary
directory (no venv, node_modules, runtime DBs or caches carried over) →
fresh Python venv → pinned `pip install` → dataset checksum verified → model
checksum verified → backend started with a fresh DB (`contracts/schema.sql`
initialised) → full prediction flow (HTTP 201) → history contains the
prediction → CSV export verified → `npm ci` (399 packages) → typecheck →
production build → preview server serves the app. **13/13 steps PASS**, per-
step commands and durations recorded. No blockers were encountered, so no
T13 flag is raised. Install instructions distinguish the tested platform
(Linux x86_64, Python 3.12.16, Node 24) from documented portability
(Windows/macOS activation differences noted in the README).

## 12. T01–T15 acceptance-test status

| Test | Description | Status |
|---|---|---|
| T01 | Dataset integrity | PASS (inside 237-test run) |
| T02 | Split & leakage | PASS (split manifest re-verified) |
| T03 | Baselines + CV | PASS (regression suite) |
| T04 | Grids / selection / serialization / prediction | PASS (regression suite) |
| T05–T08 | Backend endpoints, validation, history, CSV | PASS |
| T09 | Full-stack browser acceptance | PASS — 18 scenarios, real backend+frontend, temp DB |
| T10 | Risk bands & contract drift | PASS |
| T11 | Global importance + risk bands | PASS |
| T12 | Bounded batch + simulated replay | PASS (new Stage 5 suites) |
| T13 | Clean installation | PASS — 13/13 |
| T14 | Performance/latency | PASS — p95 7.801 ms vs 1,000 ms target |
| T15 | Security & dependency audit | PASS — 11 PASS / 2 INFO / 0 FAILED |

## 13. Automated tests after Stage 5

- **Backend: 237 passed, 1 skipped** (was 168). Added: 69 checks across five
  new suites — artifacts endpoint (211 lines), batch prediction (314),
  monitoring replay (190), request size (161), CORS expose-headers (84) —
  plus contract-drift updates. The single skip is the symlink-escape artefact
  check on a filesystem without symlink support (documented, not deleted).
- **Frontend unit: 82 passed** (was 57): new suites for BatchPage (241
  lines), MonitoringPage (197), predictFailure taxonomy (192-line module),
  apiClient hardening, plus updates across existing suites.
- **Typecheck** (tsc strict), **lint** (eslint, zero warnings) and
  **production build**: green at the final commit.
- No meaningful test was deleted to make anything pass; suite sizes only
  grew.

## 14. Browser (end-to-end) tests

`npx playwright test` → **8 passed** (42.9 s) against a real backend with an
isolated temporary SQLite DB and the real Vite server:

1. T09 scenarios 1–18: full-stack acceptance (Stage 4 core flows + Stage 5
   batch, monitoring and About navigation);
2. axe scan — all eight routes pass critical/serious WCAG A/AA checks;
3. axe scan — prediction form at 360 px;
4. axe scan — history page with dialog open;
5. keyboard-only navigation: skip link, sidebar order, drawer focus/Escape;
6. ARIA tabs keyboard controls (Model Lab);
7. reduced-motion preference across pages;
8. responsive layouts — no horizontal overflow at 360/768/1024/1440 px.

## 15. Visual QA and screenshots (authorization §15)

`reports/stage5_screenshots/` contains 17 real-browser captures (16-item
checklist; item 16 has an empty-filter variant and an offline variant) plus a
machine-readable `capture_manifest.json`. They were captured from the live
application: real backend, real dev server, real POSTed predictions, a real
batch upload with mixed rows, a real monitoring replay, and real filtering —
the only simulated aspect is the offline-abort shot, which aborts network
requests to display the honest error state (no app data is faked).

Checklist → files: 01 overview; 02 predict input; 03 predict result; 04
out-of-distribution warning; 05 analytics with charts; 06 model-lab
comparison; 07 ROC/PR; 08 history; 09 batch upload; 10 batch results (3
predicted / 1 rejected / 0 persisted); 11 monitoring replay; 12 about; 13–15
mobile 360 px dashboard/predict/monitoring; 16 empty filter state + error
state.

One real defect was found during visual QA and fixed: the "empty filter
state" capture originally showed matching rows (a Failure record existed, so
neither class filter was empty). The capture script now photographs the
Failure-only filter **before** any Failure record exists in the isolated
capture DB, so the genuine EmptyState ("No records match this filter — No
Failure records exist yet") renders honestly. The full set was reviewed at
reduced resolution plus targeted crops; no other visual defects (overlap,
overflow, duplicated sections, broken tables) remain.

## 16. Final re-verification (authorization §14)

After all implementation: 237 Python tests, 82 frontend unit tests, 8
Playwright tests, typecheck/lint/build, OpenAPI export freshness (re-export
matches the committed schema), checksum re-verification, T09, T11 (inside the
suite), T12 suites, T13 13/13, T14 JSON, T15 JSON — all green in one final
session, from a clean tree. Every fix has a regression test; nothing was
removed to achieve the green state.

## 17. Scientific integrity and limitations (authorization §16)

Preserved and re-asserted everywhere: the dataset is the **synthetic AI4I
2020 benchmark** (no real telemetry); **failure scores are not calibrated
probabilities**; **risk bands are heuristic buckets**, not calibrated risk;
**"No Failure" is not a safety guarantee**; **global permutation importance
is not causal and not an individual explanation**; the Stage 2 interrupted-
run uncertainty is recorded verbatim in the About page; the held-out test
metrics (accuracy 0.9860, precision 0.8333, recall 0.7353, F1 0.7813) are
unchanged and were evaluated exactly once in Stage 2. Batch Assessment and
Simulated Monitoring explicitly do not persist data and do not claim
production savings, downtime reduction or industrial reliability anywhere.
Monitoring replays the training partition and is labelled SIMULATED DATA;
it is not a time-series forecast for any physical machine.

## 18. Risks and residuals (honest)

1. **Dev-only npm advisories** (14; see §10): cannot be fixed without
   forbidden major upgrades; none ship in the production bundle; revisit if
   the authorization ever allows a controlled major-version upgrade.
2. **react-router 6 moderate advisory**: SPA without SSR; mitigations
   documented; upgrade to v7 would be breaking.
3. **Symlink test skip** on this filesystem: executes on symlink-capable
   systems; traversal logic independently tested.
4. **Localhost scope**: the T14 numbers are for a local single-user context;
   no concurrent-load claims are made.
5. **Stage 6**: not started; requires explicit user approval per §18 of the
   authorization.

## 19. File inventory (authorization §17)

Stage 5 diff: **85 files changed, +8,810 / −377 lines**. Highlights:

- Backend: `routes/artifacts.py`, `routes/batch.py`,
  `routes/monitoring.py`, `middleware/request_size.py`,
  `services/batch_service.py`, `services/replay_service.py`, SQL statement
  constants refactor; 5 new test suites + contract-drift updates.
- Frontend: `pages/BatchPage.tsx`, `pages/MonitoringPage.tsx`,
  `components/charts/ChartArtifact.tsx`, `components/charts/lazyCharts.tsx`,
  `components/charts/useChartAccessibility.ts`,
  `utils/predictFailure.ts`, hardened `apiClient.ts`/`api.ts`, lazy-routed
  `App.tsx`, contrast/a11y fixes across the design system; new unit suites
  + portable Playwright config + `capture_stage5_screenshots.mjs`.
- Scripts: `build_charts_manifest.py`, `benchmark_performance.py` (T14),
  `security_audit.py` (T15), `clean_install_verification.py` (T13).
- Docs/reports: `docs/04_System_Design.md` endpoint table, README v1.5,
  `reports/api_usage_examples.md`, `reports/stage5_preflight_verification.md`,
  `reports/stage5_accessibility_audit.md`,
  `reports/requirements_traceability_matrix.md`, this report,
  `reports/t13/t14/t15 JSONs`, `artifacts/charts_manifest.json`,
  re-exported `artifacts/api/openapi.json`, `reports/stage5_screenshots/`.

## 20. Git commits (authorization §17.19)

Logical phased commits on `main` (no remote; never pushed):

| Commit | Content |
|---|---|
| `3889230` | API enhancements A/B/C + batch + replay endpoints; 69 new backend tests (237 total); OpenAPI re-export; docs/04 |
| `972e0a0` | Frontend: error taxonomy, API-client hardening, Batch + Monitoring pages, chart galleries, lazy routes/charts (706→195 kB), axe fixes, portable Playwright config, T09 1–18 + a11y suite; 82 unit / 8 E2E green |
| `83c2259` | T14 benchmark (p95 7.8 ms, target MET), T15 audit (11 PASS/2 INFO/0 FAILED), SQL constants refactor, compatible dependency pin fixes |
| `519c384` | T13 clean-install verification 13/13 PASS with JSON report |
| `861227e` | Final visual QA: genuine empty-filter capture, lint fixes, 17 screenshots, API usage examples |
| *(this commit)* | Preflight record, accessibility audit, traceability matrix, this report, README v1.5, delivery ZIP |

## 21. Stage 6 readiness

Stage 5 is complete against every authorization requirement; all suites,
audits and visual checks are green and their evidence is committed. The
project is ready for Stage 6 (academic report, presentation and viva
package) **on explicit user approval only** — nothing of Stage 6 has been
started, per the authorization's STOP gate. Inputs Stage 6 can build on:
this report, the traceability matrix, the 16-item screenshot evidence, the
T13/T14/T15 JSONs, and the preserved scientific-limitation statements.
