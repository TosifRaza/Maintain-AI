import { AppShell } from '@/components/layout/AppShell'
import { useDocumentTitle } from '@/hooks/useDocumentTitle'
import { Card, CardBody, CardHeader, CardTitle, CardDescription } from '@/components/ui/Card'
import { Badge, Alert } from '@/components/ui/Badge'
import { ExternalLink } from 'lucide-react'

/**
 * Page 6 — About Project.
 * Academic project information for faculty demonstration. All content comes
 * from the approved planning documents and actual stage reports; no student
 * names, universities or supervisor details are invented (omitted instead).
 */
export function AboutPage() {
  useDocumentTitle('About Project')
  return (
    <AppShell pageTitle="About Project" breadcrumbs={['MAINTAIN AI', 'About Project']}>
      <div className="space-y-8">
        {/* Header */}
        <Card className="border-teal-200">
          <CardBody>
            <div className="flex flex-wrap items-baseline gap-3">
              <h2 className="text-display text-ink">MAINTAIN AI</h2>
              <Badge tone="teal">Predictive Maintenance Intelligence</Badge>
            </div>
            <p className="mt-2 text-body font-medium text-teal-700">Predict. Prevent. Maintain.</p>
            <p className="mt-3 max-w-3xl text-caption text-muted">
              An MCA final-year project: a full-stack machine-failure risk assessment prototype
              built on the official UCI AI4I 2020 synthetic benchmark dataset. A leakage-safe
              scikit-learn pipeline is trained once, locked, serialized with checksum
              verification, and served by a FastAPI backend; this React frontend consumes only
              that API. Project identity fields (student, institution, supervisor) are
              intentionally omitted rather than invented.
            </p>
          </CardBody>
        </Card>

        {/* Objective / problem / motivation */}
        <section className="grid grid-cols-1 gap-6 lg:grid-cols-3">
          <Card>
            <CardHeader>
              <CardTitle>Objective</CardTitle>
            </CardHeader>
            <CardBody className="text-caption text-muted">
              Build and honestly evaluate a machine-learning service that predicts whether a
              process run will end in machine failure, and expose it through a traceable
              application where every number shown can be traced back to a recorded artifact.
            </CardBody>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Problem statement</CardTitle>
            </CardHeader>
            <CardBody className="text-caption text-muted">
              Unexpected machine failures raise cost and downtime. Given six process parameters
              (machine type, air and process temperature, rotational speed, torque, tool wear),
              estimate the risk that the run fails — while respecting a rare-failure class
              (≈3.4%) that makes plain accuracy misleading.
            </CardBody>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Motivation</CardTitle>
            </CardHeader>
            <CardBody className="text-caption text-muted">
              Predictive maintenance research is easy to overstate. This project deliberately
              demonstrates the opposite discipline: one locked model, one held-out evaluation,
              explicit uncertainty, heuristic (never calibrated) risk bands, and a UI that shows
              limitations instead of hiding them.
            </CardBody>
          </Card>
        </section>

        {/* Dataset */}
        <Card>
          <CardHeader>
            <CardTitle>Dataset and citation</CardTitle>
            <CardDescription>Official data only — SHA-256 verified at every load</CardDescription>
          </CardHeader>
          <CardBody className="space-y-3 text-caption text-muted">
            <p>
              UCI Machine Learning Repository — <strong className="text-ink">AI4I 2020 Predictive Maintenance Dataset</strong>{' '}
              (10,000 rows × 14 columns; 3.39% failures). Licensed CC BY 4.0.{' '}
              <a href="https://archive.ics.uci.edu/dataset/601/ai4i" target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-medium text-teal-700 hover:underline">
                archive.ics.uci.edu/dataset/601/ai4i <ExternalLink aria-hidden="true" className="h-3.5 w-3.5" />
              </a>{' '}
              · DOI:{' '}
              <a href="https://doi.org/10.24432/C5HS5C" target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 font-medium text-teal-700 hover:underline">
                10.24432/C5HS5C <ExternalLink aria-hidden="true" className="h-3.5 w-3.5" />
              </a>
            </p>
            <p>
              The file checksum <span className="font-mono text-[12px]">dc6630cd…bc8a8e</span> is
              asserted at load; the split is deterministic (80/20 stratified, seed 42, zero
              overlap); exploratory analysis used the training partition only; 27 documented label
              anomalies were preserved verbatim.
            </p>
          </CardBody>
        </Card>

        {/* Methodology + workflow */}
        <section className="grid grid-cols-1 gap-6 xl:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>Machine learning methodology</CardTitle>
              <CardDescription>docs/03 protocol — executed exactly once end-to-end</CardDescription>
            </CardHeader>
            <CardBody className="text-caption text-muted">
              <ol className="list-decimal space-y-2 pl-5">
                <li>Six-feature allowlist; all leakage-bearing columns (TWF/HDF/PWF/OSF/RNF modes) excluded from inputs.</li>
                <li>StratifiedKFold(5, shuffle, seed 42) with folds shared by all models and the grid search; preprocessing fitted inside each fold.</li>
                <li>Baselines (Logistic Regression, Decision Tree, Random Forest) plus a DummyClassifier reference exposing the accuracy trap.</li>
                <li>GridSearchCV over approved grids (6/24/24 candidates), refit on F1 for the failure class.</li>
                <li>Selection locked on training-CV evidence BEFORE any test access (Decision Tree won by F1 with a 0.0767 runner-up gap).</li>
                <li>Exactly one held-out test evaluation of the locked model; permutation importance afterwards.</li>
                <li>Serialization with version + SHA-256 checksum; API loads only the checksum-verified artifact.</li>
              </ol>
            </CardBody>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle>Model development workflow</CardTitle>
              <CardDescription>Stage gates with real acceptance tests</CardDescription>
            </CardHeader>
            <CardBody className="space-y-3 text-caption text-muted">
              <dl className="space-y-2">
                <div className="flex gap-3"><dt className="w-24 shrink-0 font-semibold text-ink">Stage 1</dt><dd>Dataset validation, deterministic split, training-only EDA — T01/T02.</dd></div>
                <div className="flex gap-3"><dt className="w-24 shrink-0 font-semibold text-ink">Stage 2</dt><dd>Baselines, CV, tuning, selection lock, single test evaluation, serialization — T03/T04.</dd></div>
                <div className="flex gap-3"><dt className="w-24 shrink-0 font-semibold text-ink">Stage 3</dt><dd>FastAPI backend, SQLite persistence, six contract endpoints — T05–T08, T10 (168 checks green).</dd></div>
                <div className="flex gap-3"><dt className="w-24 shrink-0 font-semibold text-ink">Stage 4</dt><dd>React frontend integration, six-page application, T09 end-to-end acceptance.</dd></div>
                <div className="flex gap-3"><dt className="w-24 shrink-0 font-semibold text-ink">Stage 5</dt><dd>Approved enhancements: batch prediction (non-persisting), explicitly SIMULATED training-partition replay, read-only chart-artifact serving with checksum verification, request-size enforcement, CORS Content-Disposition exposure, accessibility audit, performance benchmarking — T11–T15.</dd></div>
                <div className="flex gap-3"><dt className="w-24 shrink-0 font-semibold text-ink">Stage 6+</dt><dd>Final academic materials (report, presentation, demo) — not yet authorized.</dd></div>
              </dl>
            </CardBody>
          </Card>
        </section>

        {/* Architecture */}
        <Card>
          <CardHeader>
            <CardTitle>System architecture</CardTitle>
            <CardDescription>Approved diagram from the planning baseline (diagrams/01_architecture)</CardDescription>
          </CardHeader>
          <CardBody className="space-y-4">
            <img
              src="/diagrams/01_architecture.svg"
              alt="System architecture: React frontend talks to the FastAPI backend over HTTP; the backend loads the checksum-verified model artifact and reads/writes the SQLite database."
              className="w-full rounded-card border border-line bg-white p-4"
              loading="lazy"
            />
            <div className="text-caption text-muted">
              <p className="font-medium text-ink">How the pieces relate</p>
              <ul className="mt-1 list-disc space-y-1 pl-5">
                <li><strong className="text-ink">React (this frontend)</strong> renders the eight pages (six Stage 4 pages plus Batch Assessment and Simulated Monitoring) and sends typed HTTP requests. It never computes predictions locally — every verdict comes from the backend.</li>
                <li><strong className="text-ink">FastAPI (backend)</strong> validates requests with strict schemas, loads the checksum-verified pipeline once at startup, calls the model in memory, and persists each successful assessment.</li>
                <li><strong className="text-ink">SQLite</strong> stores prediction history and the registered model version (insert-only); data survives backend restarts.</li>
                <li><strong className="text-ink">ML pipeline (scikit-learn)</strong> bundles preprocessing + Decision Tree in one serialized artifact; the API never retrains and never switches versions.</li>
              </ul>
            </div>
            <details className="text-caption">
              <summary className="cursor-pointer font-medium text-teal-700">ML workflow diagram (Stage 2)</summary>
              <img
                src="/diagrams/02_ml_workflow.svg"
                alt="ML workflow: validate data, split, five-fold cross-validation, grid search, selection lock, single test evaluation, serialization."
                className="mt-3 w-full rounded-card border border-line bg-white p-4"
                loading="lazy"
              />
            </details>
            <details className="text-caption">
              <summary className="cursor-pointer font-medium text-teal-700">Data flow diagram</summary>
              <img
                src="/diagrams/04_data_flow.svg"
                alt="Data flow: user input to API to model to database to frontend display."
                className="mt-3 w-full rounded-card border border-line bg-white p-4"
                loading="lazy"
              />
            </details>
          </CardBody>
        </Card>

        {/* Tech stack */}
        <Card>
          <CardHeader>
            <CardTitle>Technology stack</CardTitle>
            <CardDescription>Pinned versions; runs fully locally after installation</CardDescription>
          </CardHeader>
          <CardBody>
            <div className="grid grid-cols-1 gap-4 text-caption sm:grid-cols-2 lg:grid-cols-3">
              <div>
                <h3 className="font-semibold text-ink">Frontend (Stages 4–5)</h3>
                <ul className="mt-1 list-disc space-y-1 pl-5 text-muted">
                  <li>React 18 + TypeScript (strict)</li>
                  <li>Vite 5 · Tailwind CSS 3</li>
                  <li>React Router 6 · Recharts 2 · Lucide icons</li>
                  <li>Route-level code splitting (React.lazy + Suspense)</li>
                  <li>Vitest + React Testing Library · Playwright · @axe-core/playwright</li>
                </ul>
              </div>
              <div>
                <h3 className="font-semibold text-ink">Backend (Stage 3)</h3>
                <ul className="mt-1 list-disc space-y-1 pl-5 text-muted">
                  <li>Python 3.12 · FastAPI · Pydantic v2</li>
                  <li>Uvicorn · SQLite (stdlib sqlite3)</li>
                  <li>Structured error envelope; no stack traces</li>
                  <li>OpenAPI 3.1 + Swagger UI</li>
                </ul>
              </div>
              <div>
                <h3 className="font-semibold text-ink">ML (Stages 1–2)</h3>
                <ul className="mt-1 list-disc space-y-1 pl-5 text-muted">
                  <li>pandas · numpy · scikit-learn 1.5</li>
                  <li>joblib serialization + SHA-256 pointer</li>
                  <li>matplotlib artifacts; Jupyter notebooks</li>
                  <li>pytest suites (168 checks)</li>
                </ul>
              </div>
            </div>
          </CardBody>
        </Card>

        {/* Contribution */}
        <Card>
          <CardHeader>
            <CardTitle>Academic research contribution</CardTitle>
          </CardHeader>
          <CardBody className="space-y-3 text-caption text-muted">
            <p>
              The project's contribution is methodological rather than algorithmic: it demonstrates
              an end-to-end, leakage-safe evaluation discipline (folds shared and auditable,
              selection locked before test access, exactly one held-out evaluation) and an
              integration pattern where UI honesty is enforced by contract — checksum-verified
              model loading, structured error envelopes, persisted evidence for every assessment,
              and a frontend that refuses to fabricate results when the backend is unavailable.
            </p>
            <p>
              It also documents the negative-space decisions that academic projects often omit:
              why accuracy alone is misleading at 3.4% positive rate (DummyClassifier reference),
              why tuned CV metrics are selection estimates rather than final evidence, and why a
              "No Failure" output is not a safety guarantee.
            </p>
          </CardBody>
        </Card>

        {/* Limitations */}
        <Card>
          <CardHeader>
            <CardTitle>Scientific and technical limitations</CardTitle>
          </CardHeader>
          <CardBody className="space-y-4 text-caption text-muted">
            <Alert tone="warning" title="Preserved uncertainty: interrupted Stage 2 training run">
              An earlier, interrupted model-training run left a second version directory. The
              selection record alone does not conclusively prove how that interrupted run
              interacted with the held-out partition; this uncertainty is preserved verbatim in
              <span className="font-mono"> reports/stage2_errata_and_verification_notes.md</span> and
              is not resolved by any later stage. No retraining or re-evaluation was performed to
              “fix” it, because that would itself break test-set discipline.
            </Alert>
            <ul className="list-disc space-y-2 pl-5">
              <li>All metrics characterize the synthetic AI4I 2020 benchmark — one single random stratified split, evaluated once. They are not real-plant performance guarantees.</li>
              <li>The estimated failure score is uncalibrated; risk bands are heuristic display buckets, not probabilities.</li>
              <li>No Failure does not guarantee safe operation; the model missed 18 of 68 test failures in the single held-out evaluation.</li>
              <li>CORS restricts which <em>browsers</em> may call the API from other origins; it is a cross-origin sharing policy — not authentication, not authorization, not comprehensive access control. No login exists in scope.</li>
              <li>The six-field JSON schema constrains request shape; Stage 5 adds actual server-side body-size enforcement (bounded reading, structured HTTP 413) independent of Content-Length.</li>
              <li>Chart images ARE served read-only since the Stage 5 approved enhancement (strict allowlist + SHA-256 verification from the committed manifest); the frontend still never fabricates any visualization that is not served or computable from served numbers.</li>
              <li>Permutation importance is global — it never explains an individual prediction.</li>
            </ul>
          </CardBody>
        </Card>

        {/* References + future */}
        <section className="grid grid-cols-1 gap-6 xl:grid-cols-2">
          <Card>
            <CardHeader>
              <CardTitle>References</CardTitle>
            </CardHeader>
            <CardBody>
              <ul className="list-disc space-y-2 pl-5 text-caption text-muted">
                <li>UCI ML Repository. <em>AI4I 2020 Predictive Maintenance Dataset</em>. DOI 10.24432/C5HS5C. CC BY 4.0.</li>
                <li>Matzka, S. (2020). <em>Explainable Artificial Intelligence applied to a Predictive Maintenance use case</em>. (dataset paper)</li>
                <li>scikit-learn developers. <em>scikit-learn 1.5 User Guide</em> — Pipelines, model evaluation, permutation_importance.</li>
                <li>FastAPI. <em>FastAPI documentation</em> — lifespan, security, Pydantic models.</li>
                <li>React. <em>React documentation</em> — components, hooks, StrictMode.</li>
                <li>W3C. <em>WCAG 2.1</em> — accessibility guidelines used for the UI checks.</li>
                <li>OWASP. <em>CSV Injection</em> — sanitization implemented in the backend export.</li>
              </ul>
            </CardBody>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Future enhancements (not implemented)</CardTitle>
              <CardDescription>Would require explicit approval</CardDescription>
            </CardHeader>
            <CardBody className="text-caption text-muted">
              <ul className="list-disc space-y-2 pl-5">
                <li>Calibration analysis (reliability diagrams) and probability calibration.</li>
                <li>Authentication/authorization if the prototype ever leaves localhost.</li>
                <li>Real sensor connectivity and live monitoring (explicitly out of scope; the monitoring page is a SIMULATED training-data replay only).</li>
                <li>Cloud deployment and paid services (excluded by project scope).</li>
              </ul>
            </CardBody>
          </Card>
        </section>
      </div>
    </AppShell>
  )
}
