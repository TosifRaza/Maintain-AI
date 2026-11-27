# MAINTAIN AI — Stage 4 Completion Report
## Professional Frontend UI/UX Development and Full-Stack Integration

Date: 27 November 2026 · Status: all Stage 4 acceptance criteria implemented and executed; T09 full-stack acceptance green; no held-out benchmark was re-evaluated and no model artifact was touched.

---

## 1. Executive summary

Stage 4 delivers the professional React + TypeScript frontend for MAINTAIN AI and integrates it with the verified Stage 3 FastAPI backend. The result is a coherent six-page industrial-analytics product — Operations Overview, Failure Prediction, Dataset Analytics, Model Lab, Prediction History and About Project — that consumes only the approved six-endpoint API contract, never computes substitute predictions in the browser, and never fabricates data in any state.

Verified evidence (all commands actually executed in this stage):

| Gate | Result |
|---|---|
| Stage 3 preflight (authorization §2) | All checks executed and recorded (`reports/stage4_preflight_verification.md`) |
| Backend regression before work | `python -m pytest -q` → **168 passed** (15.58 s) |
| Backend regression after work | **168 passed** (15.61 s) — no backend file changed |
| TypeScript strict typecheck | `tsc --noEmit` → clean |
| ESLint (zero-warning policy) | `eslint . --ext .ts,.tsx --max-warnings 0` → clean |
| Unit/component tests | `vitest run` → **57 passed** (6 suites) |
| Browser end-to-end (T09) | `playwright test` → **1 passed** — all 15 authorized full-stack scenarios |
| Production build | `npm run build` → success (706.06 kB JS / 199.61 kB gzip, 25.36 kB CSS) |
| Visual QA | 18 real application screenshots captured, reviewed, no defects left |
| Live prediction demonstration | Real UI submissions persisted by the real backend (IDs 2–3 recorded in runtime DB during visual QA; T09 record in the dedicated E2E database) |

Deliverables include the complete frontend source, a reusable design system, typed API integration, responsive navigation, working prediction form and history with CSV export, unit + E2E test suites, T09 evidence, real screenshots, updated README with full-stack startup instructions, and the complete project ZIP.

## 2. Stage 3 preflight verification

Full findings are recorded verbatim in `reports/stage4_preflight_verification.md` (committed as the first Stage 4 commit). Summary of the executed checks:

1. **Git state**: branch `main`, clean tree, HEAD `5804fed` ("Stage 3: completion report").
2. **Test regression**: `python -m pytest -q` → 168 passed before any frontend code was written.
3. **Live server**: uvicorn started; startup log confirms `Active model loaded: v1.0.0-20261127-decision_tree-2adf8c63 (Decision Tree), checksum-verified at startup`; `GET /api/health` → `status:"ok"`.
4. **All six endpoints** exercised with real requests; verbatim responses captured to `frontend/tests/fixtures/*.live.json`.
5. **OpenAPI**: `/openapi.json` serves OpenAPI 3.1.0 with exactly the six contract paths; Swagger UI `/docs` returns HTTP 200.
6. **Model identity**: recomputed SHA-256 of the versioned artifact and `best_model.joblib` — both match `models/best_model_pointer.json`; metadata confirms the approved hyperparameters. The active model is the approved Decision Tree; nothing was retrained, re-evaluated or switched.
7. **Persistence across restart**: prediction `id: 1` survived a full server stop and restart (`total: 1, ids: [1]`).
8. **Chart artifacts**: the API returns 20 chart *file names only* (`charts_note: "PNG file names under artifacts/charts (file names only)"`). Verified — the backend does not serve chart images over HTTP, and the Vite dev server cannot read repository files outside `frontend/public/`.
9. **Integration blockers**: none blocking. Two constraints handled without backend changes — (a) all frontend charts are built from the structured numerical fields served by the API (table in the preflight record); chart types whose source data is not served (pixel histograms, individual-record scatter, ROC/PR curve points) are documented as unavailable in the UI rather than approximated; (b) the Vite default port 5173 already matches the backend's default `ALLOWED_ORIGINS`.
10. **Required clarifications, preserved everywhere relevant**:
    - **CORS** is a *browser-enforced cross-origin sharing policy* — not authentication, not authorization, not comprehensive access control. Stated on the About page and in this report.
    - A **six-field JSON schema does not impose an HTTP body size limit** — it constrains shape only; documented as a limitation on the About page.
    - **Interrupted-run uncertainty preserved**: the Stage 2 selection record locks the winner on training-CV evidence, but version-directory counts alone do not conclusively prove the interrupted run's interaction with the held-out partition. This uncertainty is restated on the About page and below; Stage 4 adds no claim that resolves it and performed no retraining or re-evaluation.
11. **Environment capability checks**: npm registry reachable; Node 24.22.3/npm 11.19.1; no local Inter font (→ system sans-serif fallback per authorization); Playwright chromium browsers cached; live fixtures copied for isolated tests.

## 3. Frontend architecture

```
frontend/
  src/
    types/api.ts            TypeScript contract interfaces (from OpenAPI + live responses)
    services/apiClient.ts   fetch wrapper: timeout, typed error hierarchy, no retries
    services/api.ts         six endpoint functions + runtime structural validation
    hooks/useApiQuery.ts    generic GET hook: loading/error/data, AbortController,
                            latest-request-wins (no stale updates), manual refetch
    hooks/useHealth.ts      readiness indicator query (no polling)
    hooks/useDocumentTitle.ts
    utils/                  validation (contract mirror), formatting, risk-band tone, cn
    components/
      layout/               AppShell (desktop sidebar + mobile drawer), nav, readiness
      ui/                   Button, Card, Input/SelectField, Badge/Alert/FailureBadge,
                            Table primitives, Tabs (ARIA), Skeletons, Empty/Error
                            states, Dialog (focus trap), InfoHint, ScoreGauge, StatTile
      charts/               DonutChart, GroupedBarChart, HorizontalBarChart (+ErrorBar),
                            CorrelationHeatmap, FiveNumberSummary/ClassMeanBars,
                            ConfusionMatrix, ChartCard (sr-only summaries), theme
      feedback/             ScopeTag (full-dataset / training / held-out labels)
    pages/                  OverviewPage, PredictPage, AnalyticsPage, ModelLabPage,
                            HistoryPage, AboutPage, NotFoundPage
    styles/index.css        Tailwind layers, focus-visible rings, reduced-motion
    App.tsx / main.tsx      BrowserRouter routes for the six pages + honest 404
  tests/
    fixtures/               recorded LIVE backend responses (isolated tests only)
    helpers/mockApi.ts      deterministic fetch stubbing (tests only)
    unit/                   57 Vitest + RTL tests (6 suites)
    e2e/t09_full_stack.spec.ts   T09 scenarios 1–15 (real backend + real frontend)
  scripts/                  visual_qa.mjs (screenshot capture), smoke_screens.mjs
  playwright.config.ts      two webServers: backend (temp DB) + Vite dev server
```

Design decisions:

- **Data flow is one-directional and contract-first**: pages call typed endpoint functions; responses are runtime-validated before use; pages render only validated data and explicit loading/error/empty states.
- **No global state library** is needed: navigation remounts pages, so each page fetches fresh data on mount (this also implements "after a successful assessment the history reflects the new record" without cache invalidation complexity — documented behaviour).
- **Honesty enforced structurally**: the predicted class is read from the API's `machine_failure` field only; the risk band is a display attribute; the score gauge is labelled as an uncalibrated display bucket; there is no code path that can produce a prediction without the backend.

## 4. Technology and dependency decisions

All versions are pinned in `frontend/package.json`; `package-lock.json` is committed. Selected as mutually compatible stable releases verified against the environment (Node 24.22.3):

| Dependency | Version | Rationale |
|---|---|---|
| react / react-dom | 18.3.1 | Stable line with the widest library compatibility (Recharts 2, RTL 16) |
| react-router-dom | 6.30.1 | Stable v6 line for client-side routing |
| recharts | 2.15.4 | Mature SVG charting, React 18 compatible |
| lucide-react | 0.525.0 | Consistent icon set, small tree-shaken usage |
| vite / @vitejs/plugin-react | 5.4.20 / 4.7.0 | Stable build tool; Node 24 compatible |
| typescript | 5.8.3 | Strict mode (`strict`, `noUnusedLocals`, `noUnusedParameters`, `noFallthroughCasesInSwitch`) |
| tailwindcss / postcss / autoprefixer | 3.4.17 / 8.4.49 / 10.4.20 | v3 stable line for token-based theming |
| vitest / jsdom | 2.1.9 / 25.0.1 | Vite-native test runner |
| @testing-library/react (+ dom, jest-dom, user-event) | 16.3.0 / 10.4.0 / 6.6.3 / 14.5.2 | Behaviour-focused component testing |
| @playwright/test | 1.57.0 | Matches the cached chromium-1200 exactly (verified via `playwright install --dry-run`) |
| eslint + @typescript-eslint + react-hooks + react-refresh | 8.57.1 / 7.18.0 / 4.6.2 / 0.4.19 | Zero-warning lint gate |

Deliberate exclusions per the authorization: no UI component framework, no state library, no MSW (a ~100-line test stub suffices), no paid services, no external AI APIs, no bundled external fonts (Inter renders when locally available; otherwise the system sans-serif stack). The application runs fully offline after dependencies and artifacts are installed.

Portability note: setup commands for Windows/Linux/macOS are documented in the README (activation and path differences called out). The platform **actually tested** in this stage is Linux x86_64 (Python 3.12.16, Node 24.22.3); nothing platform-specific exists in the code (relative paths, `fileURLToPath` for configs), but Windows/macOS runs remain documented portability, not tested claims.

## 5. Design system

Implemented exactly per the authorized visual direction, as Tailwind tokens in `tailwind.config.ts`:

- **Palette**: sidebar Midnight Navy `#0F172A`; accent Industrial Teal `#0D9488`; secondary text Slate `#64748B`; workspace `#F8FAFC`; cards `#FFFFFF`; borders `#E2E8F0`; success `#16A34A`; warning `#D97706`; critical `#DC2626`.
- **Typography**: system sans-serif stack (Inter first when locally available — it is not, so the fallback renders); a six-step type scale with tight tracking on headings.
- **Spacing/radius/shadow**: 8px-friendly rhythm via Tailwind's spacing scale; 12px card radius (`rounded-card`), 8px controls (`rounded-control`); two subtle shadows (cards, popovers) — no glassmorphism, no decorative gradients, no oversized cards, no emoji.
- **Reusable components** covering the required inventory: Buttons (4 variants × 2 sizes with loading/disabled states), Inputs and Selects with labels/units/hints/aria-wired errors, Cards, status Badges (band tone always paired with text), Alerts (info/warning/error/success with icons), Tables (scrollable wrapper, `scope`d headers, sr-only captions), accessible Tabs, Skeleton loading (tiles/tables/text), Empty and Error states with per-error-kind explanations, accessible Dialog, tooltips (InfoHint), ScoreGauge, StatTile, ChartCard.
- **Status never by colour alone**: every prediction label, risk band and readiness state carries explicit text; icons accompany alert tones; charts pair values with colour scales and legends.

## 6. Implemented pages

1. **Operations Overview** (`/`): purpose statement; KPI tiles — dataset records 10,000, failure records 339 (3.39%), selected model Decision Tree with the locked-at timestamp, held-out accuracy 0.9860, failure recall 0.7353 (F1 0.7813, precision 0.8333) — each labelled with its scope ("Full dataset integrity statistics" vs "Held-out partition bookkeeping" vs "Model selection lock"); an explicit "Historical benchmark metrics — stored Stage 1/2 artifacts, not live measurements" section header separates benchmark evidence from the user's own "Recent saved assessments"; four evidence blocks (class composition donut, tuned CV F1 comparison, failure frequency by type, recent assessments table) with empty state linking to the prediction page; readiness indicator via `GET /api/health`.
2. **Failure Prediction** (`/predict`): two-column desktop layout (form left, results right), stacked on mobile; the exact approved six fields with units (Type L/M/H, temperatures K, speed rpm, torque Nm, wear minutes); frontend validation mirroring the contract (required, strict numeric parse, finite, `>0` for temperatures/speed, `>=0` for torque/wear, enum type) with accessible field-level errors; empty input is never coerced to zero; training-range guidance rendered from the live `GET /api/data/summary` descriptive stats with the explicit note that out-of-range values are accepted and warned (never rejected/clipped); labelled illustrative sample inputs; Analyse Machine button with loading spinner + disabled state (duplicate-submit prevention) and Reset; result panel showing the server's `machine_failure` verdict, estimated failure score, heuristic band (Low <0.30 / Moderate 0.30–<0.70 / High ≥0.70), model version, UTC timestamp, prediction ID, server-generated recommendation, out-of-distribution warnings, score terminology, and the standing "No Failure does not guarantee safe operation" explanation; honest 422 (field mapping + "invalid requests are never stored") and 503 ("no prediction was produced and nothing was saved… this interface never fabricates a substitute result") states; no automatic retry of `POST /api/predict` anywhere.
3. **Dataset Analytics** (`/analytics`): dataset overview tiles (records, missing, duplicates, deterministic split with seed and zero overlap); source and citation card (UCI AI4I 2020, DOI, CC BY 4.0, SHA-256); class and machine-type distributions; failure frequency by type; partition bookkeeping with the test-partition note; five-number summary range bars + full descriptive statistics table (honest summaries — no invented histogram bins, with an explicit note); feature-by-class mean comparison; Pearson correlation heatmap (6×6, colour scale + numeric cells + legend); torque–speed relationship shown as the verified Pearson r with the reason a scatter is not fabricated; temperature-difference analysis (overall + by class); key EDA findings without causal claims; "About chart artifacts" note documenting what the API does not serve.
4. **Model Lab** (`/models`): locked-selection banner (winner, rule, runner-up gap 0.0767, decision basis, hyperparameters); scientific-limitations alert including the 1.47 pp recall-sensitivity note; five ARIA tabs:
   - *Model Comparison*: four-row table (Dummy majority as a clearly distinguished reference baseline showing the accuracy trap; LR/DT/RF) with baseline CV F1 mean±std and tuned CV metrics at the best grid point; two grouped bar charts (baseline vs tuned F1; tuned accuracy/precision/recall/F1). Held-out numbers deliberately absent here — the page states the losing models were never tested on the held-out partition.
   - *Cross-Validation*: protocol alert (StratifiedKFold(5, shuffle, seed 42), shared folds, in-fold preprocessing, OOF AP label); per-fold score tables (5 folds × 6 metrics + mean ± std) for all four models; pooled OOF metrics + confusion matrices.
   - *Hyperparameter Tuning*: approved grids, candidate/fit counts, best points, elapsed seconds; "tuned CV metrics are model-selection estimates" framing.
   - *Final Evaluation*: the selected model's single held-out evaluation — six metric tiles, confusion matrix with correct actual/predicted axes and beginner-friendly FP/FN explanations, classification report, recall-sensitivity note; ROC/PR curves documented as unavailable (scalar AP/ROC-AUC shown; repository PNGs referenced for offline review) instead of invented.
   - *Feature Importance*: global permutation importance (mean F1 drop with ± std error bars) with the interpretation note and a "Global, not local" warning against per-prediction readings.
5. **Prediction History** (`/history`): backend pagination (limit 1–100 via page-size selector, offset paging, First/Previous/Next/Last) with the ordering note rendered from the API response; `machine_failure` filter; Refresh; CSV export calling the real endpoint with only the supported filter (pagination params deliberately not sent); details dialog with full inputs, warnings, recommendation and disclaimers (Escape/overlay/focus-trap accessible); loading skeleton, empty state (global and per-filter), error state with retry; client-side search clearly labelled "Filters the currently loaded page only — not the full history"; honest export success/failure messages.
6. **About Project** (`/about`): title/subtitle/tagline; objective, problem statement, motivation; dataset + citation; ML methodology (7-step protocol); model development workflow with stage gates; approved architecture diagram (`public/diagrams/01_architecture.svg`, copied from `diagrams/`, plus ML-workflow and data-flow diagrams in collapsible sections) with an explanation of how React, FastAPI, SQLite and the trained pipeline relate; technology stack; academic research contribution; scientific and technical limitations including the preserved interrupted-run uncertainty, the CORS-is-not-authentication clarification and the schema-does-not-limit-body-size clarification; references; future enhancements marked not implemented. Student/institution details are omitted rather than invented.

Every navigation item works; every page sets a meaningful document title; a 404 route shows an honest "This page does not exist" with a way back.

## 7. API integration

- **Authoritative contract**: the committed `artifacts/api/openapi.json` + captured live responses were used to hand-maintain verified TypeScript interfaces (`src/types/api.ts`).
- **Centralized client** (`src/services/apiClient.ts`): base URL from `VITE_API_BASE_URL` (documented in `frontend/.env.example`, default `http://127.0.0.1:8000`); per-request AbortController timeout (15 s default, configurable via `VITE_API_TIMEOUT_MS`); typed errors — `BackendUnavailableError` (fetch TypeError), `ApiTimeoutError` (abort), `HttpApiError` (status + envelope `code/message/fields`), `InvalidResponseError` (structure mismatch); credentials omitted; **no retries anywhere**.
- **Runtime validation**: health, data summary, model metrics (including heldout sub-structure), predict response and predictions page are structurally checked before rendering; mismatches render an honest "response is not in the documented format" error instead of broken UI.
- **Endpoint coverage**: all six contract endpoints integrated; the export call passes only the supported `machine_failure` filter and downloads the backend's CSV as a Blob.
- **Error states handled**: backend unavailable, network failure, timeout, 422 validation (field mapping on the predict form), 503 service errors (honest message, no fallback prediction), malformed responses, unexpected errors — each with loading and empty states across pages.
- **Environment variables**: `VITE_API_BASE_URL`, `VITE_API_TIMEOUT_MS` — no secrets in Vite env (the client holds no credentials at all; CORS is a browser policy, as clarified on the About page).

## 8. Actual prediction demonstration

Executed through the real UI against the real backend (no hardcoded results):

1. **No-failure example** (visual QA capture `03_predict_result_1440.png`): Example A (L, 298.1 K, 308.6 K, 1551 rpm, 42.8 Nm, 0 min) submitted → HTTP 201 from the real API → UI rendered `No Failure predicted`, score 0.000389, Low band, model `v1.0.0-20261127-decision_tree-2adf8c63`, prediction ID, timestamp, server recommendation, and the not-a-safety-guarantee explanation. The same request pattern is asserted in the T09 suite (scenario 5) and in unit tests against the recorded live response.
2. **Failure example** (`04_predict_result_failure_1440.png`): Example B (H, 303.8 K, 312.9 K, 1361 rpm, 68.3 Nm, 214 min) → real API response `Failure predicted`, score 1.000000, High band — demonstrating that the UI faithfully renders the model's adverse verdicts.
3. **Out-of-distribution demonstration** (T09 scenario 12): torque 95 Nm (> training max 76.6) and tool wear 80 min submitted → 201 with the server's reliability warning rendered verbatim under "Reliability warnings (out-of-training-range inputs)"; the value was **not** blocked, clipped or altered by the frontend.
4. **Persistence demonstration** (T09 scenarios 6–8): the assessment appears in Prediction History, survives navigation, is filterable, and is present in the exported CSV (content verified byte-level in the test).

## 9. Data visualization implementation

All visualizations are built **strictly from structured numerical data served by the API**:

| Visualization | Source field | Component |
|---|---|---|
| Class composition donut | `data_summary.class_counts.full_dataset` | DonutChart |
| Machine type distribution | `class_counts.machine_type_counts_full_dataset` | HorizontalBarChart |
| Failure rate by type | `training_partition.failure_rate_by_type` | HorizontalBarChart |
| Tuned CV F1 comparison | `tuned_cv.*.best_mean_cv_f1` | GroupedBarChart |
| Baseline vs tuned F1 | `baseline_cv.*.fold_mean.f1` vs tuned | GroupedBarChart |
| Six-metric model comparison | `tuned_cv.*.mean_cv_*_at_best` | GroupedBarChart |
| Per-fold scores | `baseline_cv.*.fold_scores` | Tables |
| Pooled OOF matrices | `oof.*.oof_confusion_matrix` | Tables |
| Held-out confusion matrix | `heldout.confusion_matrix` + `confusion_counts` | ConfusionMatrix |
| Feature importance | `feature_importance.features` (mean ± std) | HorizontalBarChart + ErrorBar |
| Correlation heatmap | `training_partition.correlation_pearson` | CorrelationHeatmap (HTML grid) |
| Feature distributions | `training_partition.descriptive_stats` | FiveNumberSummary (range bars, explicitly *not* histograms) |
| Feature-by-class means | `feature_stats_by_class` / `temperature_difference.by_class` | ClassMeanBars |
| Torque–speed | `torque_vs_speed_pearson_r` | Statistic callout + explanation |

Charts carry scope captions, legends, units, axis labels and sr-only summaries; every chart card explains its data scope. Scope labels ("Full dataset integrity statistics" / "Training partition exploratory analysis" / "Held-out partition bookkeeping") appear wherever statistics are shown. Chart types whose required source data is unavailable through the approved contract are documented as such in the UI (see §18) — none are reconstructed from summary statistics.

## 10. Responsive design verification

Verified with real browser captures at the four required widths plus the E2E overflow check:

- **360 px** (`12_mobile_dashboard_360.png`, `13_mobile_predict_360.png`, `14_mobile_drawer_360.png`): collapsible drawer navigation with readiness indicator; KPI tiles, forms and result panels stack single-column; no horizontal page overflow — asserted programmatically in T09 scenario 15 (`scrollWidth - clientWidth ≤ 2 px` on the prediction page); tables scroll within their cards rather than the page.
- **768 px** (`11_overview_768.png`): tablet layout — sidebar collapsed to the top-bar menu, grids collapse to two/one columns.
- **1024 px** (`11_overview_1024.png`): desktop sidebar appears (Tailwind `lg` breakpoint), content grid adapts.
- **1440 px** (`01…10_*.png`): full desktop layout, max-width content workspace.
- The E2E suite additionally navigates the drawer and reaches Model Lab at 360 px.

## 11. Accessibility verification

- **Semantic HTML first**: `<nav>`, `<main>`, `<header>`, `<h1>` per page, `<table>` with `<th scope>`, `<figure>/<figcaption>`, `<ol>/<ul>` — asserted in unit tests (landmarks test).
- **Keyboard support**: skip-to-content link (focus asserted in T09 scenario 14); sidebar links with active-route indicators; ARIA tabs with Arrow Left/Right/Home/End roving tabindex; prediction-history rows are focusable and Enter/Space-openable; details dialog implements focus trap, Escape close, overlay close and focus return (exercised in T09 scenario 6); visible `:focus-visible` rings globally.
- **Forms**: every field has a programmatic label; errors use `role="alert"` + `aria-invalid` + `aria-describedby`; hints are referenced; the form region announces results via `aria-live="polite"`.
- **Status never colour-only**: prediction labels, risk bands, readiness dot states and alerts always include text (and icons for alerts).
- **Reduced motion**: `prefers-reduced-motion` disables animations/transitions globally (CSS layer + `motion-reduce:` variants).
- **Charts**: every ChartCard embeds an sr-only figure caption summarizing the actual numbers; the correlation heatmap is an accessible table with row/column headers and a sr-only caption; the ScoreGauge exposes a descriptive `role="img"` label; confusion-matrix cells carry full text labels.
- **Known remaining gaps** (honest): no full automated axe-core audit was run (not authorized as a dependency); contrast was verified by design-token choices (navy-on-white, white-on-teal/navy) rather than a scanned report; the tables rely on `min-width` scroll on very small screens.

## 12. Actual frontend test results

`npm test` (Vitest + jsdom + React Testing Library) — final run: **6 files, 57 tests, all passing** (≈8 s):

| Suite | Tests | Coverage |
|---|---|---|
| `validation.test.ts` | 9 | Contract-mirror validation: valid conversion to JSON numbers, empty ≠ zero, non-numeric/special values, domain constraints, out-of-distribution acceptance, labelled samples, range-hint builder |
| `apiClient.test.ts` | 9 | Live-response parsing, 422/503 envelope errors with fields, backend-unavailable, timeout (fake timers), malformed-response rejection, query-string building, CSV export filters (no pagination params), structural validation |
| `PredictPage.test.tsx` | 9 | Empty-submit rejection with zero POSTs; valid submission → single POST with exact JSON body + real result rendering; duplicate-submit prevention (gated in-flight request); OOV warning rendering; 422 field mapping + "never stored" message; 503 honest state with no fabricated result; loading state with disabled button; sample loading; reset; disclaimers |
| `HistoryPage.test.tsx` | 10 | Empty state; live-fixture rendering; backend pagination (limit/offset asserted); filter parameter wiring; CSV export success + failure; accessible details dialog (open, content, Escape); page-only search labelling; offline error state; fixture contract check |
| `ModelLabPage.test.tsx` | 9 | Selection banner evidence; four-model comparison with recorded values; limitations text; CV tab fold tables + protocol; tuning grids/best params; final-evaluation metrics + confusion-matrix axes + FP/FN explanations + ROC/PR-unavailable note; global-vs-local importance; 503 error state |
| `Pages.test.tsx` | 11 | Overview KPIs from fixtures with scope labels + empty state link + chart captions; Analytics overview/heatmap/unavailable-chart notes; routing (six routes + honest 404); document titles; skip link + sr-only chart summaries + landmarks |

Mocked fixtures are recorded *actual* backend responses used only inside these isolated tests — they are never wired into production code (the production path has no fallback data; tests assert the absence of fabricated results).

`npm run typecheck` → clean. `npm run lint --max-warnings 0` → clean.

## 13. Backend regression test results

`python -m pytest -q` re-run after all frontend work and integration: **168 passed, 14 warnings in 15.61 s** (identical count to the preflight run — 71 Stage 1/2 checks + 97 Stage 3 checks). No backend file was modified in Stage 4 (verified by `git log` — backend commits unchanged); the only cross-cutting change is documentation.

The final held-out benchmark was **not** re-evaluated; no model artifact, checksum, metric or dataset split was touched.

## 14. End-to-end browser test results

`npx playwright test` — final run: **1 passed** (chromium, workers 1, ≈12 s) executing the fifteen authorized scenarios in order against the real stack (backend auto-started on port 8000 with the dedicated temporary database `data/runtime/e2e_t09.db`, cleared before the run; Vite dev server auto-started on 5173):

1. Open the dashboard — title + heading asserted.
2. Confirm actual backend readiness — in-page `fetch` of `/api/health` asserted (`status ok`, checksum-style model version, `database ready`) plus the sidebar readiness indicator.
3. Navigate to Failure Prediction via the sidebar.
4. Submit a valid illustrative input (sample pre-fill + explicit field fills).
5. Verify the real API result (verdict, score, band, version, ID, recommendation).
6. Confirm the assessment appears in Prediction History (cell-level assertion) and the details dialog opens/Escape-closes.
7. Filter the history (failure filter → filtered empty state; reset to all).
8. Export CSV — download filename asserted; CSV content verified (header row, the persisted record's values `L,298.1,308.6,1551.0,42.8,0.0,0`, score 0.000389, model version).
9. Model Lab metrics verified **against the API response fetched in the test** (selected model name, per-model tuned CV F1 values, held-out accuracy, confusion-matrix axes and counts).
10. Dataset Analytics verified against the API response (row count, heatmap, recorded torque mean).
11. Invalid input rejected client-side (empty type + negative torque; `NaN` torque) with visible field errors.
12. Out-of-range valid inputs accepted with the server's reliability warnings rendered.
13. Backend-unavailable state (network-level failure via route interception — the UI experiences genuine failed fetches) → honest offline states on History and the readiness indicator.
14. Keyboard navigation — skip link focus, sidebar focus traversal, Enter activation.
15. Mobile responsiveness at 360 px — no horizontal overflow, drawer navigation works.

**T09 acceptance criteria from docs/06** ("Navigate six pages, responsive, keyboard, loading/error states") are covered: all six pages are visited across the suite; responsiveness is asserted; keyboard interactions are exercised; loading, error and empty states are rendered and asserted (unit suites cover loading skeletons and every error kind explicitly).

No E2E claim is made beyond what ran: the suite is chromium-only in this environment; the interrupted-run uncertainty and the browser-level limitation notes are unchanged.

## 15. Visual QA and actual screenshots

18 real screenshots of the running application are committed under `reports/stage4_screenshots/` (captured with `frontend/scripts/visual_qa.mjs`, chromium headless):

| File | View |
|---|---|
| `01_overview_dashboard_1440.png` | Overview dashboard, live data |
| `02_predict_input_1440.png` | Prediction form input state |
| `03_predict_result_1440.png` | Real No-Failure result (score 0.000389) |
| `04_predict_result_failure_1440.png` | Real Failure result (score 1.000000, High band) |
| `05_analytics_1440.png` | Dataset Analytics |
| `06_model_lab_comparison_1440.png` | Model Lab — comparison tab |
| `07_model_lab_final_evaluation_1440.png` | Model Lab — final evaluation tab |
| `08_history_1440.png` | Prediction History with real records |
| `09_history_details_dialog_1440.png` | Accessible details dialog |
| `10_about_1440.png` | About Project |
| `11_overview_768.png` / `11_overview_1024.png` | Responsive layouts |
| `12_mobile_dashboard_360.png` / `13_mobile_predict_360.png` / `14_mobile_drawer_360.png` | Mobile views + drawer |
| `15_error_history_offline_1440.png` / `16_error_predict_offline_1440.png` | Honest error states (backend actually stopped) |
| `17_empty_history_1440.png` / `18_empty_overview_recent_1440.png` | Empty states (real backend on a fresh empty database) |

Each screenshot was inspected for alignment, spacing, typography, colour consistency, chart readability, clipping/overflow, hierarchy and button consistency. Two findings during review: (a) a horizontal band appearing mid-page in full-page captures is the well-known sticky-header fullPage-screenshot artifact (the app is correct at every scroll position); (b) a small red edge sliver in one contact sheet traced back to the montage compositing, not the app (verified by pixel-scanning the source PNGs). No application defects remained; nothing needed re-coding after review.

## 16. Production build verification

`npm run build` (`tsc --noEmit && vite build`) — **successful**:

```
dist/index.html                   0.72 kB │ gzip:   0.42 kB
dist/assets/index-BP9BauJg.css   25.36 kB │ gzip:   5.54 kB
dist/assets/index-43DMehw1.js   706.06 kB │ gzip: 199.61 kB
✓ built in 3.80s
```

Vite reports the JS bundle exceeds the 500 kB chunk warning (Recharts is the largest contributor). This is disclosed as a known optimization opportunity (route-level code splitting via dynamic `import()`), not a defect; the application is a local, offline analytics tool where initial-load size is not a functional constraint.

## 17. Problems encountered and solutions

1. **tsconfig project references rejected `noEmit`** (TS6310) → replaced the Vite-template references layout with a single strict `tsconfig.json` (`tsc --noEmit`) covering app, tests and configs; build/typecheck scripts updated.
2. **npm 11 blocked esbuild's postinstall script** (`allowScripts` warning) → verified the platform binary package (`@esbuild/linux-x64`) was installed and `esbuild.transform` + production build work; no workaround code needed.
3. **Playwright chromium revision** — `playwright install --dry-run` confirmed @playwright/test 1.57.0 expects exactly the cached chromium-1200; no download required.
4. **Default-vs-named import mismatch in tests** caused "Element type is invalid" failures → all pages export named components; test imports corrected; verified via a temporary module-export probe (removed afterwards).
5. **TestingLibrary strict-mode collisions** (sr-only captions, ancestors, multiple equal texts) → assertions scoped with `within()`, `.first()`, or `getAllByText(...).length` as appropriate; E2E locators moved to role-based queries (`getByRole('cell')`) where hidden `<option>` text collided.
6. **Typing into a `<select>` silently does nothing** in user-event tests → the form-fill helper uses `selectOptions` for machine type (matching real user behaviour).
7. **Timeout-path test** would have waited the real 15 s → rewritten with `vi.useFakeTimers` + `advanceTimersByTimeAsync`.
8. **`Content-Disposition` is not a CORS-safelisted response header** — discovered live during T09 scenario 8: the browser hides it on the cross-origin default setup, so the attachment filename could not be read. Per the authorization (no API-contract change without approval) the backend was NOT modified; the client now generates the timestamped filename following the backend's convention and uses the header when readable (same-origin deployments). Documented here and as a proposed future backend enhancement (`Access-Control-Expose-Headers: Content-Disposition`) requiring approval.
9. **Recharts in jsdom** warns about zero-sized containers (no layout engine) → benign; `ResizeObserver` stub added to the test setup; unit tests assert surrounding data rather than SVG geometry.
10. **Port collisions between QA runs and the Playwright-managed servers** → dev servers stopped before E2E runs; the config uses `reuseExistingServer: false` for determinism.

## 18. Remaining limitations

- **Chart artifacts not rendered in the UI**: ROC/PR curves (no curve points served), pixel histograms (no bin counts served — five-number summaries shown instead, clearly labelled), torque-vs-speed scatter (no individual records served — verified coefficient and class means shown instead). Serving them would require a narrowly scoped read-only chart/curve endpoint, i.e. an API-contract change that the authorization reserves for explicit approval; the proposal is recorded for Stage 5 review.
- **CSV export filename** in the default cross-origin setup is client-generated (header hidden by the browser); contents are unchanged and sanitized by the backend. Proposed `Access-Control-Expose-Headers` addition pending approval.
- **CORS is not authentication** and the six-field schema does **not** enforce a body-size limit — both clarified in the product UI and documentation; no claim otherwise is made anywhere.
- **The interrupted Stage 2 run uncertainty** remains preserved verbatim (About page + Stage 2 errata + preflight record); nothing in Stage 4 claims to resolve it.
- **Single-chunk production bundle** (706 kB / 200 kB gzip) — route-level code splitting deferred; disclosed above.
- **Platform coverage**: automated tests executed on Linux x86_64 only; Windows/macOS instructions are documented but untested here.
- **E2E browser coverage**: chromium only (the one cached browser); the offline scenario is simulated at the network layer with real failed fetches (documented in the spec).
- **Client-side search** filters the loaded page only — clearly labelled in the UI; a full-history search endpoint is not part of the approved contract.
- **Bundle analytics/axe-core audits** were not run (extra tooling beyond the authorized stack).

## 19. Files created or modified

Created (54 TypeScript/CSS source+test files, ≈6,729 lines, plus configs):

- `frontend/package.json`, `package-lock.json`, `vite.config.ts`, `tsconfig.json`, `tailwind.config.ts`, `postcss.config.js`, `.eslintrc.cjs`, `.gitignore`, `.env.example`, `index.html`, `playwright.config.ts`
- `frontend/public/`: `favicon.svg`, `diagrams/01_architecture.svg`, `diagrams/02_ml_workflow.svg`, `diagrams/04_data_flow.svg` (copied approved artifacts)
- `frontend/src/`: `main.tsx`, `App.tsx`, `vite-env.d.ts`, `styles/index.css`; `types/api.ts`; `services/apiClient.ts`, `services/api.ts`; `hooks/useApiQuery.ts`, `useHealth.ts`, `useDocumentTitle.ts`; `utils/validation.ts`, `format.ts`, `riskBand.ts`, `cn.ts`; 16 components under `components/{layout,ui,charts,feedback}`; 7 pages under `pages/`
- `frontend/tests/`: `setup.ts`, `helpers/mockApi.ts`, 5 fixtures (`*.live.json/csv` — recorded responses), 6 unit suites, `e2e/t09_full_stack.spec.ts`
- `frontend/scripts/`: `visual_qa.mjs`, `smoke_screens.mjs`
- `reports/stage4_preflight_verification.md`, `reports/stage4_screenshots/` (18 PNGs)
- `MAINTAIN_AI_Stage4_Completion_Report.md` (this file)

Modified: `README.md` (v1.4 — Stage 4 status, layout, frontend setup and quality-gate commands, Stage 4 key facts). **No backend, ML, contract or planning file was modified.**

## 20. Git commit information

Logical, staged commits on `main` (no remote push, per the authorization):

| Commit | Content |
|---|---|
| `e5ad0d0` | Stage 4: preflight verification record and live API response fixtures |
| `ab4e36d` | Stage 4: frontend scaffold, design system, typed API client and six pages (tsc + eslint + production build green) |
| `2a584d6` | Stage 4: Vitest + RTL unit suites (57 tests) |
| `d68e64d` | Stage 4: Playwright T09 full-stack E2E suite (15 scenarios) + CSV filename handling |
| `8362125` | Stage 4: visual QA capture script and 18 real application screenshots |
| (this commit) | Stage 4: README v1.4 + completion report |

## 21. Stage 5 readiness assessment

**Ready.** The full-stack system is stable: 168 backend checks and 57 frontend unit tests pass in one run each; T09 passes against the real stack; production build is green; all six pages are wired to the six contract endpoints with honest states everywhere.

Recommended Stage 5 candidates (all requiring explicit approval, none started):

1. **Chart/curve serving decision** — approve (or reject) the narrowly scoped read-only endpoint proposal (`Access-Control-Expose-Headers: Content-Disposition` and/or `/api/artifacts/charts/{name}`) to close the ROC/PR, histogram and scatter gaps; until then the UI's documented-unavailable states are the honest ceiling.
2. **T11–T15 applicable tests** (docs/06): global importance/band-boundary checks exist from Stage 2/3; T13 clean-install/build rehearsal can now include `npm ci` + `npm run build`; T14 latency measurement; T15 secret/leakage audit across the enlarged tree.
3. Optional enhancements from the original plan (dataset replay, simulated monitoring, bounded batch prediction) remain gated behind the same explicit-approval rule; the frontend has no stubs pretending they exist.

**STOP — Stage 4 complete. Stage 5 will not begin without explicit authorization.**
