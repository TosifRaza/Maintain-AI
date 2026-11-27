# SRS and product requirements
Baseline v1.0. MUST = academic or essential MVP; SHOULD = selected enhancement; COULD = optional. All are proposed, not approved.

| ID | Requirement | Priority | Acceptance evidence |
|---|---|---|---|
| FR01 | Load official CSV; show shape, types, missing and duplicates | MUST | Data audit and source hash |
| FR02 | EDA: distributions, class counts, feature relationships | MUST | Reproducible notebook and charts |
| FR03 | Six-feature preprocessing with leakage exclusion | MUST | Pipeline and feature schema test |
| FR04 | Stratified train/test partition | MUST | Split manifest and class counts |
| FR05 | Logistic Regression, Decision Tree, Random Forest | MUST | Three fitted baseline pipelines or recorded training runs |
| FR06 | Accuracy, precision, recall, F1, confusion matrices | MUST | Baseline CV comparison table and plots |
| FR07 | Five-fold validation per model | MUST | Five scores and mean/std for each |
| FR08 | GridSearchCV for each | MUST | Grid, best parameters and scores |
| FR09 | Select by training CV F1 and evaluate held-out test | MUST | Locked selection and final report |
| FR10 | Predict new measurements with class and score | MUST | UI/API and direct pipeline equivalence |
| FR11 | Save full joblib pipeline and demonstrate reuse | MUST | Inference after restart without retraining |
| FR12 | Dashboard and dataset/model analytics | MUST (product) | Real artifact-derived values, empty states |
| FR13 | Store and browse predictions, CSV export | MUST (product) | History survives restart; export matches records |
| FR14 | Global feature importance and score-band explanation | SHOULD | Verified importance method; labels and limitations |
| FR15 | Batch CSV prediction, simulated dataset replay | COULD | Bounded inputs, clearly simulated, no fabricated outputs |

## Actors and use cases
Single local user (operator, engineer, manager or examiner as conceptual personas; no access control differences). UC1 view overview/data; UC2 enter six fields and assess; UC3 view model evaluation; UC4 browse/export prediction history; UC5 read methodology. Developer runs offline training and regenerates artifacts. Authentication and profile management excluded from MVP. No direct machine control.

## Non-functional requirements
NFR01 reproducibility: fixed seeds, data SHA256, split manifest, tested dependency lock and regeneration commands. NFR02 reliability: no silent model fallback; invalid input gives 422, unavailable model 503; stale artifact incompatibility fails clearly. NFR03 usability: labeled inputs with units, keyboard navigation, responsive layouts, text alongside colour. NFR04 privacy/security: local-only binding by default, restricted CORS, validated data, parameterized SQL, no secrets or private history in Git; never load an untrusted joblib. NFR05 performance: proposed local single prediction p95 <1 s after warmup, measure on actual laptop and report hardware; not guaranteed. NFR06 maintainability: separate offline ML, API, UI, tests and generated artifacts. NFR07 scientific integrity: no fabricated data, plots or test results, no use of test set for model selection. NFR08 safety: score is not certified risk; no automatic shutdown/start command. Outside training support show warning.

## Scope decisions
Core pages: Overview, Predict, Dataset Analytics, Model Lab, History, About. Optional Monitoring after acceptance. Risk band is illustrative, not an engineering threshold. No login, multi-tenant roles, external AI API, cloud deployment, automated maintenance orders or remaining useful life prediction. GLM is a coding assistant only. Academic requirement source: provided Section C pages 1–4. All other product choices are proposed and may be adjusted with supervisor approval.
