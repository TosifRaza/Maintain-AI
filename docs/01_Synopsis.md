# Project synopsis
## MAINTAIN AI — Industrial Machine Failure Prediction and Predictive Maintenance System
**Programme:** Master of Computer Applications (MCA), Section C  
**Student / roll number / institution / supervisor:** To be filled by student.  
**Status:** Proposed academic project; no experimental results yet.

## Abstract
Unexpected equipment failures can disrupt production and increase maintenance expenditure. This project proposes a machine learning-based decision-support prototype that classifies industrial operating records into failure or non-failure using the public AI4I 2020 dataset. Three classifiers—Logistic Regression, Decision Tree and Random Forest—will be compared using stratified five-fold cross-validation and hyperparameter tuning. The best model will be selected using training validation F1 and assessed using an untouched test partition. A React interface and FastAPI service will expose the saved model, model evaluation results and prediction history. The study will investigate whether useful failure-class precision and recall can be achieved on a synthetic benchmark while avoiding leakage. It does not claim to forecast the exact time of a failure or replace industrial safety procedures.

## Problem statement and motivation
Reactive maintenance responds after a breakdown; fixed-interval preventive maintenance schedules servicing independent of current readings. Condition-based decision support may help prioritize inspection from observed operating conditions. The challenge is that failure cases may be uncommon, so a high overall accuracy can conceal missed failures. A reproducible comparison of classifiers and a usable interface are needed for this academic task.

## Aim and objectives
- Develop a reusable binary classifier for machine failure using six available inputs.
- Analyse data quality, distributions and class imbalance; prevent target leakage.
- Compare the three required models; conduct five-fold CV and GridSearchCV on training data.
- Assess the selected model on held-out data with precision, recall, F1 and confusion matrix.
- Serve the saved preprocessing/model pipeline through a validated web interface and store prediction history.
- Communicate model uncertainty, synthetic-data limitations and non-authoritative inspection advice.

## Research questions
RQ1: Which candidate has the highest mean validation failure-class F1 under the specified protocol? RQ2: How does class weighting change minority-class recall and precision? RQ3: Which measured features are associated with model performance, as assessed using permutation importance? These are questions, not pre-established findings.

## Preliminary literature review
Carvalho et al. (2019) surveyed machine learning approaches to predictive maintenance [2]; this motivates a comparison rather than assuming a single algorithm wins. Matzka (2020) introduced a synthetic benchmark in the context of explainable predictive maintenance [1,3]; it enables reproducible academic experimentation but cannot establish real industrial reliability. Saito and Rehmsmeier (2015) examined precision–recall evaluation for imbalanced classifiers [4]; this supports reporting failure precision, recall and average precision rather than accuracy alone. Scikit-learn's pitfalls guide [5] motivates preprocessing inside pipelines and avoiding information leakage. The contribution here is an educational, end-to-end implementation and transparent comparison on this benchmark, not a claim of novel algorithms or a literature-wide research gap. A fuller literature review may be required by the supervisor.

## Proposed methodology
Acquire and verify the official AI4I CSV (10,000 synthetic rows). Inspect schema and quality; separate six operating features and binary target; exclude identifiers and five failure indicators. Use a stratified 80/20 partition, train three pipelines, conduct stratified 5-fold CV and tune each using GridSearchCV. Select by mean failure F1, evaluate the locked winner on test data, save model plus metadata, implement REST API and UI, then test input validation, prediction consistency and persistence. A contiguous-row sensitivity check is optional to examine synthetic sequence dependence; it is not a real future-failure forecast.

## Scope and feasibility
Local single-user educational web prototype, no hardware or paid runtime AI service required. Python, scikit-learn, React, TypeScript, FastAPI and SQLite form the proposed stack. A laptop with approximately 8 GB RAM is a planning assumption, to be verified locally; cap training workers if needed. Dataset replay and batch prediction are enhancements after the core passes. Real sensor integration, exact failure time, remaining useful life, certified safety, multi-user authentication and production deployment are excluded from MVP.

## Expected outcomes
Clean data analysis, three trained classifiers, metrics and plots, five-fold scores, tuned parameters, a selected saved model, working user input form, persistent history and reproducible setup instructions. Actual performance and limitations will be reported after experiments; no fixed accuracy promise.

## References

[1] Matzka, S. (2020). AI4I 2020 Predictive Maintenance Dataset. UCI Machine Learning Repository. https://doi.org/10.24432/C5HS5C ; https://archive.ics.uci.edu/dataset/601/ai4i

[2] Carvalho et al. (2019). A systematic literature review of machine learning methods applied to predictive maintenance. Computers & Industrial Engineering. https://doi.org/10.1016/j.cie.2019.106024

[3] Matzka, S. (2020). Explainable Artificial Intelligence for Predictive Maintenance Applications. 2020 Third International Conference on Artificial Intelligence for Industries. https://doi.org/10.1109/AI4I49448.2020.00023

[4] Saito, T., & Rehmsmeier, M. (2015). The precision-recall plot is more informative than the ROC plot when evaluating binary classifiers on imbalanced datasets. PLOS ONE. https://doi.org/10.1371/journal.pone.0118432

[5] Scikit-learn documentation. Common pitfalls and recommended practices. https://scikit-learn.org/stable/common_pitfalls.html

[6] MCA - C D E - PBL PROJECT 2.docx, Section C, pages 1–4 (provided assignment).
