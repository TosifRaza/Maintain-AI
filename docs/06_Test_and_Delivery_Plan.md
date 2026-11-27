# Delivery, test and readiness plan
## Traceability and tests (planned, not executed)
| Test | Requirement | Expected result |
|---|---|---|
| T01 raw schema/hash, missing and duplicates | FR01–02 | Official data, audit and plots saved |
| T02 feature allowlist, split overlap, fold preprocessing | FR03–04 | No prohibited columns or test fitting; disjoint partitions |
| T03 baseline three models and CV | FR05–07 | All models, five scores each, OOF metrics and matrices |
| T04 grid and winner | FR08–09 | All grids searched, selection locked before test; test report |
| T05 direct vs API vs reload prediction | FR10–11 | Same class/score within tolerance; no retraining |
| T06 invalid category, missing fields, nonfinite/negative values | FR10 | 422, no saved record |
| T07 missing or incompatible model | FR10–11 | 503, clear unavailable state |
| T08 outside training range | FR10 | Warning, no guarantee of reliability |
| T09 frontend smoke and accessibility | FR12 | Navigate six pages, responsive, keyboard, loading/error states |
| T10 DB restart, filtering and export | FR13 | Persist success, CSV/filter matches records, no duplicates due to UI retry |
| T11 global importance and band boundary | FR14 | Importance from selected model, label heuristic; test .30/.70 |
| T12 optional batch/replay | FR15 | Bounded rows and errors, explicit simulated label |
| T13 local clean install and build | NFR01/06 | README commands reproducible on tested environment |
| T14 local latency and failure handling | NFR02/05 | Record measured p95 and hardware; disclose deviations |
| T15 secret/leakage audit | NFR04/07/08 | No secrets, fake values, test-selection or safety guarantee |

## Implementation sequence and exit gates
| Stage | Suggested allocation | Gate |
|---|---|---|
| 0 planning and local setup | 2 days | Guide approval where required, official CSV, installed runtime checks |
| 1 data/EDA | 4 days | T01–02; notebook and manifest |
| 2 ML core | 6 days | T03–04; saved pipeline, actual results |
| 3 backend and DB | 5 days | T05–08 and T10 pass |
| 4 frontend integration | 6 days | T09 and end-to-end assessment pass |
| 5 enhancement and QA | 4 days | T11–15 applicable tests; optional work only after core |
| 6 final academic materials | 3 days | Report with actual results, PPT, demo script, viva and README |
Allocation is a proposed planning schedule, not promised completion date. Adjust to submission deadline and team size.

## Risk register
| Risk | Likelihood / impact | Mitigation |
|---|---|---|
| Rare failure class | High / high | Stratification, class weights, F1 and recall, baseline |
| Leakage through failure flags | High / high | Strict allowlist, pipeline tests |
| Synthetic-to-real mismatch | High / high | Limit claims; no live inference certification |
| Network/data download blocked | Medium / high | Official manual retrieval and SHA verification; no fake replacement |
| Slow tuning laptop | Medium / medium | Bounded workers and grids, report runtime |
| Scope creep | Medium / high | Core gates before batch/replay/login |
| Artifact mismatch | Medium / high | Version lock, schema and startup checks |
| Weak results | Medium / high | Report honestly; training-only experiments |
| Guide format requirements unknown | Medium / medium | Confirm institutional format and approval before submission |

## Academic deliverables
Before development: synopsis, preliminary literature review, SRS, scope, architecture, data dictionary, ML plan, API/DB contracts, UI wireframes, diagrams, test plan, risk register, coding instructions. During development: dataset and notebook, code, versioned trained artifacts, results and tests. After development: actual final report, presentation, demo, viva notes. Do not present plans as completed research.

## Readiness gate
Design baseline prepared. Pending user-side checks: verify college template/guide approval, student and group details, deadline, local OS/hardware/Python/Node/Git availability and official CSV download. These do not prevent reading the design; they must be confirmed before training. No implementation or empirical test has been run. Definition of done: all FR01–13 and applicable NFRs demonstrated with real evidence, optional FR14–15 clearly marked if not implemented.

## Local setup checks (Stage 0)
Run `python --version` (or `py --version` on Windows), `node --version`, `npm --version`, `git --version`, and check RAM/free disk. Install supported Python and Node LTS only if missing; choose compatible dependencies and record versions before locking. Create a virtual environment using `python -m venv .venv` after repository initialization. Activate with `.venv\Scripts\Activate.ps1` on Windows PowerShell or `source .venv/bin/activate` on Linux/macOS. Do not install packages globally. Download official dataset per data/README.md. Stage 0 gate is not passed until actual command output and CSV audit are available.
