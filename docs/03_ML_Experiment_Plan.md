# ML experiment protocol (before training)
## Data contract
Official UCI AI4I 2020 CSV, expected 10,000 rows. Raw column names: UDI, Product ID, Type, Air temperature [K], Process temperature [K], Rotational speed [rpm], Torque [Nm], Tool wear [min], Machine failure, TWF, HDF, PWF, OSF, RNF. Inputs only Type and the five physical readings. Target Machine failure in {0,1}, positive=1. Exclude UDI, Product ID and five failure indicators from every feature transformation. Preserve raw rows and identifiers only for audit/split provenance. Data has synthetic dependencies and failure rules; no evidence of time-to-failure or plant-level generalization.

## Feature dictionary
| Raw CSV field | API key | Type / unit |
|---|---|---|
| Type | machine_type | category L/M/H |
| Air temperature [K] | air_temperature | numeric Kelvin |
| Process temperature [K] | process_temperature | numeric Kelvin |
| Rotational speed [rpm] | rotational_speed | numeric rpm |
| Torque [Nm] | torque | numeric Nm |
| Tool wear [min] | tool_wear | numeric minutes |
| Machine failure | not an input | binary target 0/1 |

## Acquisition and validation
Download official archive; record retrieval date, SHA256 and license/attribution. Assert columns, target values and feature types. Check missing, invalid, exact duplicate rows and repeated input vectors; do not automatically erase legitimate repeated measurements. If identical feature vectors appear across splits, group them using deterministic group-aware stratification, document deviations from 80/20 and use group-aware CV. Report conflicting labels. Reject schema drift. Inspect overall basic quality and class counts; keep outcome-linked exploratory analysis used for feature/model decisions on training only. Freeze test before tuning and keep it inaccessible to fitting.

## Fixed protocol
1. Stratified 80/20 split seed 42; record raw row indices and class counts. If group split needed document seed and achieved proportions.
2. Training-only EDA, distributions and correlations. Establish majority-class DummyClassifier baseline.
3. ColumnTransformer: Type one-hot, numeric median imputation if needed; standardize numeric features for Logistic Regression only; category most-frequent imputation if justified. Fit inside each training fold. Use Pipeline with classifier. All live inputs require six fields; do not accept unknown quality type.
4. Baseline LogisticRegression(max_iter=2000), DecisionTreeClassifier(random_state=42), RandomForestClassifier(random_state=42,n_estimators=100). Use StratifiedKFold(5, shuffle=True, random_state=42), same folds for all models. Record fold F1, mean/std, out-of-fold class predictions and confusion matrices, accuracy, failure precision, recall and F1. Report average precision from out-of-fold scores; label it AP, not trapezoidal PR-AUC.
5. GridSearchCV on training only; scoring dictionary f1, recall, precision, accuracy, average_precision; refit=f1. Use bounded parallelism (e.g. 2 jobs and RF single-worker to avoid nested oversubscription). Grids below. Use failure positive class=1; zero_division=0 where applicable. Compare class_weight choices.

| Model | Grid |
|---|---|
| Logistic Regression | C=[0.1,1,10]; class_weight=[None,balanced] |
| Decision Tree | max_depth=[3,5,10,None]; min_samples_leaf=[1,5,10]; class_weight=[None,balanced] |
| Random Forest | n_estimators=[100,200]; max_depth=[5,10,None]; min_samples_leaf=[1,5]; class_weight=[None,balanced] |

6. Select by highest mean tuned training CV F1, then mean recall on exact tie, then simpler model in LR, tree, RF order. Save selected hyperparameters and decision before test access. Tuned CV scores are model-selection estimates, not independent final evidence. Refit winner on entire training data. Evaluate once on held-out test; show accuracy, positive precision, recall, F1, confusion matrix [[TN,FP],[FN,TP]], AP and optional ROC AUC. If required to show all test model results, calculate after locking winner, never reselect. No minimum numeric score promised. If weak report it rather than optimizing against test.
7. Report global permutation importance on test only after locking model, F1 scoring, repeated permutations and dispersion; no causal claims or local explanation without validated explainer. Optional contiguous-row evaluation as sensitivity analysis, separate from primary split; predefine before training.
8. Save best_model.joblib, metadata.json (feature names, versions, data SHA, split seed, model version, training ranges and labels), baseline_metrics.json, tuned_metrics.json, test_metrics.json, data_summary.json, plots, split manifest. Positive score uses correct class index from classes_; not calibrated unless separately assessed on training data. Band <0.30 Low, 0.30–<0.70 Moderate, >=0.70 High: heuristic only; class from predict(), not derived from band.

## Results template (intentionally blank)
| Model | CV F1 fold 1–5 | Mean/std | OOF precision/recall/F1 | Tuned params | Tuned CV F1 |
|---|---|---|---|---|---|
| Logistic Regression | Pending | Pending | Pending | Pending | Pending |
| Decision Tree | Pending | Pending | Pending | Pending | Pending |
| Random Forest | Pending | Pending | Pending | Pending | Pending |
Final holdout metrics: pending. No training performed in planning phase.
