"""Reusable scikit-learn preprocessing and classification pipelines (Stage 2).

Design rules enforced here (docs/03_ML_Experiment_Plan.md "Fixed protocol"
items 3-5; user authorization sections 4-8):

- Preprocessing and classifier live in ONE Pipeline object, so every
  cross-validation fold, grid-search candidate and the final serialized model
  carries its own fitted preprocessing. Nothing is ever fitted on the full
  dataset before CV ("fold-fitted preprocessing").
- ColumnTransformer splits the six allowlisted features into:
    * categorical "Type": most-frequent imputation -> OneHotEncoder(
      handle_unknown="ignore")  (docs/03 item 3; unknown machine types must
      never crash or be silently invented at prediction time)
    * numeric five: median imputation -> StandardScaler ONLY for Logistic
      Regression (distance/gradient-scale sensitivity); trees do not need
      scaling and are left unscaled per docs/03.
- Hyperparameter grids are copied VERBATIM from docs/03 item 5. They are part
  of the approved experiment contract and must not be edited after seeing
  test performance.
- Bounded parallelism: GridSearchCV/CV run with 2 worker processes while every
  RandomForest stays single-threaded (n_jobs=1) to avoid nested
  oversubscription on 2-vCPU machines (docs/03 item 5).

Everything the later FastAPI backend needs (pipeline construction, feature
order, scorer set) is exported from this module so Stage 3 can reuse it
without re-implementing preprocessing.
"""

from __future__ import annotations

import numpy as np
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    f1_score,
    make_scorer,
    precision_score,
    recall_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.tree import DecisionTreeClassifier

from ml.features import CATEGORICAL_FEATURES, NUMERIC_FEATURES

# ---------------------------------------------------------------------------
# Algorithm registry
# ---------------------------------------------------------------------------
ALGORITHM_DISPLAY_NAMES: dict[str, str] = {
    "logistic_regression": "Logistic Regression",
    "decision_tree": "Decision Tree",
    "random_forest": "Random Forest",
    "dummy_majority": "Dummy (majority class)",
}

# docs/03 item 6: "simpler model in LR, tree, RF order" (lower = simpler).
SIMPLICITY_ORDER: dict[str, int] = {
    "logistic_regression": 0,
    "decision_tree": 1,
    "random_forest": 2,
}

# Baseline hyperparameters (docs/03 item 4), used before grid search.
BASELINE_PARAMS: dict[str, dict] = {
    "logistic_regression": {"max_iter": 2000, "random_state": 42},
    "decision_tree": {"random_state": 42},
    "random_forest": {"random_state": 42, "n_estimators": 100, "n_jobs": 1},
}

# Reference baseline only (docs/03 item 2: majority-class DummyClassifier).
DUMMY_PARAMS: dict = {"strategy": "most_frequent", "random_state": 42}


def build_preprocessor(scale_numeric: bool) -> ColumnTransformer:
    """Fold-fitted preprocessing for the six allowlisted features.

    scale_numeric=True  -> median imputation + StandardScaler (LogisticRegression)
    scale_numeric=False -> median imputation only (trees; scaling would not
                           change split quality and hurts interpretability)
    """
    categorical_branch = Pipeline(
        steps=[
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("onehot", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]
    )
    numeric_steps: list = [("imputer", SimpleImputer(strategy="median"))]
    if scale_numeric:
        numeric_steps.append(("scaler", StandardScaler()))
    return ColumnTransformer(
        transformers=[
            ("categorical", categorical_branch, CATEGORICAL_FEATURES),
            ("numeric", Pipeline(numeric_steps), NUMERIC_FEATURES),
        ],
        remainder="drop",  # nothing outside the allowlist may pass through
        verbose_feature_names_out=True,
    )


def _make_classifier(algorithm: str):
    if algorithm == "logistic_regression":
        return LogisticRegression(**BASELINE_PARAMS[algorithm])
    if algorithm == "decision_tree":
        return DecisionTreeClassifier(**BASELINE_PARAMS[algorithm])
    if algorithm == "random_forest":
        return RandomForestClassifier(**BASELINE_PARAMS[algorithm])
    if algorithm == "dummy_majority":
        return DummyClassifier(**DUMMY_PARAMS)
    raise ValueError(f"Unknown algorithm: {algorithm!r}")


def build_pipeline(algorithm: str, classifier_params: dict | None = None) -> Pipeline:
    """Full preprocessing+classification pipeline for one algorithm.

    classifier_params override baseline hyperparameters (used by GridSearchCV
    candidates and by the final refit with the selected best parameters).
    """
    scale = algorithm == "logistic_regression"
    clf = _make_classifier(algorithm)
    if classifier_params:
        clf.set_params(**classifier_params)
    return Pipeline(
        steps=[
            ("preprocessor", build_preprocessor(scale_numeric=scale)),
            ("classifier", clf),
        ]
    )


# ---------------------------------------------------------------------------
# Approved hyperparameter grids (docs/03 item 5 — VERBATIM, do not edit)
# ---------------------------------------------------------------------------
PARAM_GRIDS: dict[str, dict] = {
    "logistic_regression": {
        "classifier__C": [0.1, 1, 10],
        "classifier__class_weight": [None, "balanced"],
    },
    "decision_tree": {
        "classifier__max_depth": [3, 5, 10, None],
        "classifier__min_samples_leaf": [1, 5, 10],
        "classifier__class_weight": [None, "balanced"],
    },
    "random_forest": {
        "classifier__n_estimators": [100, 200],
        "classifier__max_depth": [5, 10, None],
        "classifier__min_samples_leaf": [1, 5],
        "classifier__class_weight": [None, "balanced"],
    },
}


def grid_candidate_count(algorithm: str) -> int:
    grid = PARAM_GRIDS[algorithm]
    count = 1
    for values in grid.values():
        count *= len(values)
    return count


# ---------------------------------------------------------------------------
# Scoring (docs/03 item 5: f1, recall, precision, accuracy, average_precision;
# ROC-AUC added as supplementary metric per authorization section 6;
# zero_division=0 where applicable).
# ---------------------------------------------------------------------------
SCORING: dict = {
    "accuracy": make_scorer(accuracy_score),
    "precision": make_scorer(precision_score, pos_label=1, zero_division=0),
    "recall": make_scorer(recall_score, pos_label=1, zero_division=0),
    "f1": make_scorer(f1_score, pos_label=1, zero_division=0),
    "average_precision": "average_precision",
    "roc_auc": "roc_auc",
}

METRIC_KEYS: list[str] = list(SCORING.keys())
PRIMARY_METRIC = "f1"
REFIT_METRIC = "f1"


def cv_worker_count() -> int:
    """Bounded outer parallelism (docs/03 item 5: ~2 jobs).

    RandomForest estimators stay single-threaded (BASELINE_PARAMS), so 2 outer
    workers never oversubscribe the 2 reference vCPUs.
    """
    return 2


def assert_pipelines_valid() -> None:
    """Import-time self-checks: allowlist coverage and grid sanity."""
    from ml.features import RAW_FEATURE_COLUMNS

    covered = set(CATEGORICAL_FEATURES) | set(NUMERIC_FEATURES)
    assert covered == set(RAW_FEATURE_COLUMNS), "preprocessor must cover exactly the six allowlisted features"
    assert set(PARAM_GRIDS) == {"logistic_regression", "decision_tree", "random_forest"}
    assert grid_candidate_count("logistic_regression") == 6
    assert grid_candidate_count("decision_tree") == 24
    assert grid_candidate_count("random_forest") == 24


assert_pipelines_valid()
