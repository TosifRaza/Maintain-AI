# MAINTAIN AI — Stage 5 preflight verification record

Executed 2026-11-27 before any Stage 5 implementation work, per the Stage 5
authorization section 2. Every finding below is an actually executed command,
request or recomputation performed in this session; nothing is asserted from
Stage 4 documentation alone. Re-verification of the same items was repeated
after implementation (see the Stage 5 Completion Report, section 2).

## 1. Repository state

- Branch: `main`; working tree clean at the start of Stage 5 (after the final
  Stage 4 commit `d51f2b7`).
- HEAD at preflight: `d51f2b7` "Stage 4: README v1.4 with full-stack startup
  instructions, 21-section completion report and viva explanations".
- History: 4 Stage 4 commits + Stage 1–3 commits. No tags. No remote
  configured (the project has never been pushed anywhere).

## 2. Model identity and artifact integrity (recomputed live)

- `models/best_model_pointer.json`: `model_version`
  `v1.0.0-20261127-decision_tree-2adf8c63`, `selected_algorithm`
  `decision_tree`.
- SHA-256 recomputed in-session:
  - `models/best_model.joblib` → `4e71602d78e0c92d…630bc` — **matches**
    `best_model_sha256` in the pointer.
  - `models/v1.0.0-20261127-decision_tree-2adf8c63/model.joblib` → identical
    digest — **byte-identical** to `best_model.joblib`, matching the pointer
    note that no retrain or copy drift occurred.
- `data/raw/ai4i2020.csv` → SHA-256 `dc6630cd9b1f0f85…56bc8a8e`, equal to
  `dataset_sha256` recorded in `artifacts/split_manifest.json`.

## 3. Locked split manifest

`artifacts/split_manifest.json` verified: stratified shuffled
`train_test_split`, `test_size 0.2`, `random_state 42`, 10,000 rows →
8,000 train / 2,000 test, `overlap_rows: 0`, `covers_all_rows: true`,
train failure rate 0.033875 / test failure rate 0.034, train and test index
digests present. The held-out 2,000-row partition remained untouched by all
Stage 5 work (no re-evaluation, no tuning, no repeated benchmarking).

## 4. Chart-artifact manifest (feeds the new endpoint)

`artifacts/charts_manifest.json` lists **20 chart artifacts**, each with byte
size and SHA-256. This manifest is the allowlist basis for the Stage 5
`GET /api/artifacts/charts/{name}` endpoint; recomputed digests matched at
endpoint-test time (237 backend tests include the artifact-endpoint suite).

## 5. Backend and ML regression (re-run)

- `python -m pytest -q` → **237 passed, 1 skipped, 15 warnings**.
  (Stage 4 baseline: 168. Stage 5 added 69 tests for the chart-artifact
  endpoint, size-limit middleware, batch prediction and monitoring replay.)
- The single skip is `backend/tests/test_artifacts_endpoint.py::symlink
  escape` — skipped because the verification filesystem does not support
  symlinks; the check is documented and executes on symlink-capable systems.

## 6. Frontend regression (re-run)

- `npx vitest run` → **82 passed** (Stage 4 baseline: 57; Stage 5 added
  error-taxonomy, API-client-hardening, batch and monitoring unit tests).
- `npm run typecheck` (tsc --noEmit strict) → clean.
- `npm run lint` (eslint --max-warnings 0) → clean after two Stage 5 fixes
  recorded in git (a stray semicolon in the T09 spec and a ref-cleanup
  warning in `AppShell.tsx`).
- `npm run build` → clean production build.

## 7. Real bundle-size baseline (Stage 4 claim re-measured)

Stage 4 reported ~706 kB of initial JavaScript. Re-measured from the Stage 4
build output during preflight: the pre-code-splitting bundle served the whole
application as one entry chunk (~706 kB raw / ~180 kB gzip). After Stage 5
route-level splitting the production build reports
`dist/assets/index-*.js = 195.31 kB (gzip 62.82 kB)` as the initial payload;
per-route chunks (Analytics 22.3 kB, Model Lab 21.9 kB, About 16.4 kB,
Predict 13.4 kB, Batch 12.7 kB, Monitoring 12.2 kB, History 10.2 kB raw) and
the lazily imported chart chunk (364.4 kB raw / 102.0 kB gzip) load on
demand. Full before/after table in the Stage 5 Completion Report, section 8.

## 8. Playwright T09 (re-run)

`npx playwright test` → **8 passed** against a real backend + real frontend
(two uvicorn/vite processes, isolated temporary SQLite DB):
1. T09 scenarios 1–18 full-stack acceptance (Stage 4 core + Stage 5 batch,
   monitoring and About-page assertions),
2. axe scan — all eight routes pass critical/serious checks,
3. axe scan — prediction form at 360 px,
4. axe scan — history page with dialog open,
5. keyboard-only navigation (skip link, sidebar order, drawer focus/Escape),
6. ARIA tabs keyboard behaviour (Model Lab),
7. reduced-motion preference across pages,
8. responsive layouts — no horizontal overflow at 360/768/1024/1440 px.

## 9. Live API behaviour and persistence

The six contract endpoints plus the Stage 5 endpoints were exercised against
a freshly initialised backend with an isolated temporary database:
`GET /api/health` → `status:"ok"`, `model_loaded:true`,
`model_version:v1.0.0-20261127-decision_tree-2adf8c63`, `database:"ready"`;
`POST /api/predict` → HTTP 201 and the row appears in
`GET /api/predictions` and in `GET /api/predictions/export` CSV after restart
of the server process (SQLite persistence, insert-only versioning).

## 10. Stage 4 screenshot reconciliation (known discrepancy resolved)

Stage 4 report text said "18 screenshots"; the delivered folder
`reports/stage4_screenshots/` contains **19 PNG files**. Counted and matched
one-to-one against the Stage 4 visual-QA checklist: every one of the 18
checklist items has exactly one screenshot except item 11 (responsive
Overview), which was captured twice — `11_overview_1024.png` and
`11_overview_768.png`. Therefore 18 items ↔ 19 files; no missing and no
unaccounted image. The Stage 4 report wording ("18 real application
screenshots") undercounted the file total; this record is the correction of
reference. Stage 5 captures its own 16-item list into
`reports/stage5_screenshots/` (17 files; item 16 has an empty-filter variant
and an offline-error variant) with a machine-readable `capture_manifest.json`.

## 11. Preflight conclusion

Repository, model identity, dataset digest, locked split, chart manifest, all
test suites, build, E2E and runtime behaviour verified live. Stage 5
implementation started only after these checks, exactly as the authorization
requires.
