# Stage 1 Data-Quality Report — MAINTAIN AI

Date: 27 November 2026 | Scope: Stage 1 (dataset validation, data engineering, EDA)
Source: UCI AI4I 2020 Predictive Maintenance Dataset, official archive file, SHA-256 verified.

## 1. Provenance and integrity

| Item | Value |
|---|---|
| File | `data/raw/ai4i2020.csv` (522,048 bytes) |
| SHA-256 | `dc6630cd9b1f0f853922fad78a1b6436570d3f1ec863f1dd5c4340ac56bc8a8e` |
| Matches Phase 0 verified official hash | yes |
| License | CC BY 4.0 |
| Citation | AI4I 2020 Predictive Maintenance Dataset [Dataset]. (2020). UCI ML Repository. DOI 10.24432/C5HS5C |
| Encoding | UTF-8 with BOM; CRLF line endings (10,001 lines: header + 10,000 rows) |
| Git | not committed (hash-pinned download per data/README.md); provenance recorded in artifacts/dataset_manifest.json |

## 2. Validation results (full dataset — integrity scope)

- Shape: 10,000 rows × 14 columns; header exactly matches the official column order (schema drift raises an error at load).
- Dtypes verified: identifiers int/string; the two temperatures and torque float; rotational speed, tool wear, target and five flags int.
- Missing values: 0 (all columns).
- Exact duplicate records: 0.
- Duplicate six-feature vectors: 0 rows / 0 distinct duplicated vectors → the docs/03 group-aware splitting contingency is not triggered; the plain stratified 80/20 split stands (evidence recorded in the split manifest).
- UDI: strictly sequential 1..10,000.
- Target: 9,661 no-failure (96.61%) / 339 failure (3.39%).
- Machine type: L 6,000 / M 2,997 / H 1,003.
- Numeric ranges (min–max): air 295.3–304.5 K; process 305.7–313.8 K; speed 1,168–2,886 rpm; torque 3.8–76.6 Nm; tool wear 0–253 min.

## 3. Label anomalies (documented, preserved)

| Anomaly | Count | Decision |
|---|---|---|
| A failure-mode flag is 1 while Machine failure = 0 | 18 (all RNF) | Keep as distributed. The UCI documentation states RNF is simulated independently and does not force the machine-failure label. |
| Machine failure = 1 with no failure-mode flag set | 9 | Keep as distributed. Unattributed failures are a known trait of the benchmark. |
| Total | 27 | No deletion, no relabelling. The five flags are excluded from features, so these rows cannot leak; the target remains exactly what UCI published. |

## 4. Data-quality decisions

1. **No rows removed or modified.** The raw CSV is read-only for the pipeline; hashes assert identity.
2. **No imputation.** Zero missing values verified; the Stage 2 pipeline still includes median/most-frequent imputers as runtime robustness (they will be no-ops on this data).
3. **Schema drift is an error, not a repair.** `load_raw_csv` compares the observed header to the official one and raises on any difference.
4. **Feature access is centralized.** `build_feature_matrix()` selects strictly from the six-column allowlist in `ml/features.py`; exclusions (UDI, Product ID, TWF/HDF/PWF/OSF/RNF) can never enter the feature matrix, enforced by T02.
5. **Column names are code constants.** The official header's `Tool wear [min]` renders as `Tool wear in]` in some terminals (false-positive ANSI colour stripping); retyping from console output is forbidden by convention, and the schema assertion catches drift.
6. **Test isolation.** The split manifest (seed 42, indices, digests) was committed before any EDA ran; all analytical statistics and charts use the training partition only; a T02 test re-computes summary statistics and rejects any that contain test-partition values.

## 5. Split manifest summary

- Method: `sklearn.train_test_split`, stratified on Machine failure, shuffle=True, random_state=42, test_size 0.20.
- Train: 8,000 rows — 7,729 no-failure / 271 failure (3.39%). Test: 2,000 rows — 1,932 no-failure / 68 failure (3.40%).
- Overlap: 0 rows; coverage: every row exactly once.
- Determinism: re-run produces identical indices (indices digest `719abfb0…dd522`).

## 6. EDA scope statement

Full-dataset values appear only in integrity sections (sections 2–3 above, notebook section 3, chart 02). Every distribution, correlation, by-class comparison and chart in `artifacts/data_summary.json` under `training_partition` derives from the 8,000 training rows. The test partition has not been plotted, correlated, or otherwise analysed.

## 7. Known limitations carried forward

- Synthetic benchmark: findings characterise this dataset, not real plants.
- 68 test positives: final test metrics will have high variance and will be reported with that caveat (Stage 2).
- 27 label anomalies mean the target is not a pure function of the five flags — the flags are therefore neither inputs nor a sanity shortcut.
