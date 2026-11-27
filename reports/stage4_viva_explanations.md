# MAINTAIN AI — Stage 4 viva explanations (beginner-friendly)

Prepared for the Stage 4 defence. Each explanation describes what was actually
implemented in this repository, with concrete file references.

## 1. What React is

React is a JavaScript library for building user interfaces out of small,
reusable pieces called **components**. Instead of manually updating the page
when data changes, you describe what the screen should look like for a given
state, and React updates only the parts of the page that changed (its
"reconciliation"). In MAINTAIN AI, the whole frontend — the sidebar, the six
pages, every table, form and chart — is a tree of React components written in
JSX (HTML-like syntax inside TypeScript), starting from `src/main.tsx` which
mounts `App` into the single `<div id="root">` of `index.html`.

## 2. Why TypeScript is used

TypeScript adds **compile-time types** to JavaScript. Three concrete reasons
this project uses it:

1. The API contract (`types/api.ts`) mirrors the backend's OpenAPI schema, so
   calling `postPredict(body)` with a wrong field is a compile error, not a
   runtime surprise.
2. Strict mode (`strict`, `noUnusedLocals`, …) catches whole bug classes early —
   during Stage 4 it caught unused imports and a wrong return type before any
   test ran.
3. Types are documentation: a new reader can see the exact shape of
   `PredictResponse` (including `machine_failure: 0 | 1`) without reading the
   backend.

JavaScript remains the runtime language; TypeScript is erased at build time
(`tsc --noEmit` is a gate, Vite emits plain JS).

## 3. Component-based architecture

The UI is composed from components in three layers:

- **Layout components** (`components/layout/`): `AppShell` renders the navy
  sidebar, mobile drawer, top bar (breadcrumb + title) and the readiness
  indicator; every page wraps itself in it, so navigation is written once.
- **Design-system components** (`components/ui/`, `components/charts/`,
  `components/feedback/`): `Button`, `Card`, `TextField`, `Badge`, `Dialog`,
  `ScoreGauge`, `ConfusionMatrix`… Each is small, tested and reused — e.g. the
  same `Badge` shows risk bands on Overview, History and the prediction result.
- **Page components** (`pages/`): each page composes the above and owns only
  its own state and data fetching.

Benefits shown in the project: consistency (one visual language), less
duplication, and isolated unit tests per component.

## 4. React state and hooks

**State** is data a component remembers between renders; changing it re-renders
the component. **Hooks** are functions that let function components use state
and lifecycle features:

- `useState` holds local UI state — e.g. the prediction form's six string
  fields, the submit-in-flight flag, the selected history filter.
- `useEffect` runs code around rendering — e.g. `useApiQuery` starts a fetch
  when a page mounts and aborts it (AbortController) when it unmounts.
- `useRef` stores values that survive re-renders without causing one (the
  latest fetcher), `useId` generates accessible input ids, custom hooks
  (`useApiQuery`, `useHealth`, `useDocumentTitle`) reuse logic across pages.

Rules demonstrated: hooks are only called at the top level of components, and
effects clean up after themselves (the abort listener is removed; "cancelled"
flags prevent stale updates — see `hooks/useApiQuery.ts`).

## 5. Client-side routing

`react-router-dom` maps URL paths to components without full page reloads
(`App.tsx`): `/` → Overview, `/predict` → Failure Prediction, `/analytics`,
`/models`, `/history`, `/about`, plus `*` → an honest 404. `NavLink` highlights
the active route and provides the sidebar's accessible labels; `Link` powers
in-page actions ("New Assessment", "Run first assessment"). Each page sets a
meaningful `document.title` via `useDocumentTitle`, so browser tabs and screen
readers reflect the current page. Deep links work: refreshing
`http://localhost:5173/history` reopens the same page.

## 6. REST API integration

The backend exposes a REST API over HTTP: resources addressed by URL, verbs
carrying meaning (GET reads, POST creates), JSON bodies, and status codes
(200/201/422/503). The frontend integrates through one typed client:

- `services/api.ts` has exactly one function per contract endpoint
  (`getHealth`, `getDataSummary`, `getModelMetrics`, `postPredict`,
  `getPredictions`, `exportPredictionsCsv`) — the UI cannot call anything else.
- `services/apiClient.ts` adds the base URL (`VITE_API_BASE_URL`), a
  per-request timeout via AbortController, JSON parsing, and error translation
  (connection refused → `BackendUnavailableError`; 422/503 envelope →
  `HttpApiError` with `code/message/fields`).
- Cross-origin calls work because the backend's CORS policy explicitly lists
  the frontend origin — and, as the About page clarifies, CORS is a browser
  sharing policy, not authentication.

## 7. Responsive design

The same HTML adapts to screen size using CSS rather than separate mobile
pages: Tailwind breakpoints (`lg:` = 1024px) switch the fixed navy sidebar to a
hamburger + drawer (`AppShell`); grids use `grid-cols-1 sm:grid-cols-2 xl:…`
so tiles and charts stack on phones; tables live inside `overflow-x-auto`
wrappers so they scroll within their cards; forms are single-column on mobile.
Verification was real: screenshots at 360/768/1024/1440 px
(`reports/stage4_screenshots/`) and an automated check that the page has no
horizontal overflow at 360 px (Playwright T09 scenario 15).

## 8. Frontend validation versus backend validation

Both exist, on purpose, with different jobs:

- **Frontend validation** (`utils/validation.ts`) gives instant, accessible
  feedback: required fields, "empty is not zero", plain-number parsing,
  finiteness, `>0` for temperatures/speed, `>=0` for torque/wear, L/M/H. It
  saves a wasted round-trip and improves usability — but it is *not* a security
  boundary: it runs in the user's browser and can be bypassed.
- **Backend validation** (Stage 3 Pydantic schemas) is the authoritative gate:
  it re-checks everything with strict types (booleans and numeric strings
  rejected, `extra=forbid`, no NaN/Infinity) and returns structured 422 errors
  that the frontend maps back onto the offending fields.

One deliberate asymmetry: values **inside** the contract but **outside** the
training distribution (e.g. torque 95 Nm) are *not* blocked by the frontend —
they are valid requests, and the backend annotates them with reliability
warnings that the UI must show.

## 9. Data visualization

Charts turn numbers into perceivable patterns. Rules implemented here:

- **Only real data**: every chart is built from fields the API actually serves
  (e.g. the F1 comparison chart plots `tuned_cv.*.best_mean_cv_f1`).
- **Honest encodings**: where only summary statistics exist, the UI draws
  five-number range bars (min/Q1/median/Q3/max) instead of pretending to know
  the histogram shape; the correlation heatmap is a coloured table that also
  prints every coefficient; the score gauge shows the Low/Moderate/High
  display bands with the score marker — explicitly a display bucket, not a
  calibrated probability.
- **Accessible charts**: legends, units, axis labels, scope captions, and a
  screen-reader summary per chart (`ChartCard`).
- The tool is Recharts (SVG), plus small hand-built components where honest
  encoding matters more than a library default.

## 10. Loading, error and empty states

A production UI must say something truthful in *every* state:

- **Loading**: skeleton placeholders (shape-matching grey blocks) with
  `role="status"` labels; the predict form disables itself while in flight.
- **Error**: `ErrorState` explains the failure kind in plain language —
  unreachable backend, timeout, HTTP 503, malformed response — shows the
  technical message, and offers Retry **only for GET** (POST /api/predict is
  never retried, to avoid duplicate persisted assessments).
- **Empty**: genuine "nothing yet" screens with a next step (e.g. "No
  assessments yet" → link to the prediction page; filtered history → "No
  records match this filter").

Fabricating placeholder data is forbidden in this project — the states above
are the honest alternative, and tests assert they appear (e.g. the 503 test
checks that no result card is rendered).

## 11. How prediction history updates

There is no client-side cache to invalidate — and that is deliberate. Each
page fetches fresh data from the backend when it mounts. After a successful
assessment, navigating to Prediction History triggers a new
`GET /api/predictions?limit=…&offset=…`, so the new record (newest first, with
an id tie-breaker) appears immediately, straight from the database. The
Overview's "Recent saved assessments" behaves the same. Pagination, filtering
and export are all executed by the backend; the frontend only sends the
supported parameters (limit, offset, machine_failure) — it never invents
server features.

## 12. Why frontend predictions must originate from the backend

1. **Single source of truth**: the trained, checksum-verified pipeline
   (`v1.0.0-20261127-decision_tree-2adf8c63`) lives on the server. If the
   browser computed predictions, there would be no way to guarantee it uses
   the same model, the same preprocessing, or the same version.
2. **Traceability**: only backend predictions are persisted (prediction ID,
   UTC timestamp, model version) and therefore auditable in Prediction History
   and CSV exports. A client-side result would be invisible to the record.
3. **Honesty under failure**: when the model is unavailable, the backend
   answers 503 and the UI shows an honest error. A frontend "fallback" would
   fabricate an assessment exactly when the system is supposed to admit it
   cannot produce one.
4. **Protection of the model**: the model artifact never ships to browsers;
   the API surface stays the reviewed six-endpoint contract.

That is why the predicted class on screen is always the backend's
`machine_failure` field — the risk band is display-only, and the code contains
no path that derives a class from it.

## 13. What end-to-end testing means

Unit tests check pieces in isolation (a validator, a component with mocked
fetch). **End-to-end (E2E) testing drives the real, assembled system the way a
user does**: a real browser opens the real frontend, which talks to the real
backend with its real database. Playwright automates this — clicking, typing,
pressing keys, resizing the viewport, even reading downloaded files.

In this project the T09 suite starts the actual FastAPI server (on a dedicated
temporary SQLite database, cleared first for determinism) and the actual Vite
server, then verifies the full chain: submit a form → HTTP 201 from the model
API → row appears in history → CSV export contains the persisted record →
Model Lab numbers equal the API's numbers → invalid input is rejected → the
UI behaves honestly when the network fails → keyboard and mobile checks. E2E
tests catch integration bugs that no unit test can see (for example, the
browser hiding the `Content-Disposition` header was discovered exactly this
way) and give the highest confidence that "the demo will work".
