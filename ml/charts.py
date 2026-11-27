"""Stage 2 chart builders (publication quality, 150 dpi PNG).

Scope discipline: every chart is labelled with the partition it was computed
on — "training out-of-fold (pooled)", "training cross-validation", or "final
held-out test". Values passed to these functions come exclusively from
executed computations (ml.train / ml.evaluate); no number is invented for
presentation.

Charts (numbering continues Stage 1's artifacts/charts/ sequence):
    13_baseline_model_comparison.png
    14_cv_f1_comparison.png
    15_baseline_vs_tuned.png
    16_oof_confusion_matrices.png
    17_test_confusion_matrix.png
    18_pr_curve.png
    19_roc_curve.png
    20_feature_importance.png
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from ml.eda import AMBER, GRID, NAVY, RED, SLATE, TEAL, TEXT

MODEL_COLORS = {
    "logistic_regression": TEAL,
    "decision_tree": AMBER,
    "random_forest": NAVY,
    "dummy_majority": SLATE,
}


def _save(fig: plt.Figure, out_dir: Path, name: str) -> dict:
    out_path = out_dir / name
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    return {"file": f"charts/{name}", "bytes": out_path.stat().st_size}


def _scope_note(partition: str, extra: str | None = None) -> str:
    first = (
        "Source: UCI AI4I 2020 Predictive Maintenance Dataset (CC BY 4.0) - "
        "synthetic benchmark, not live industrial data."
    )
    second = f"Scope: {partition}."
    if extra:
        second = f"{second} {extra}"
    return f"{first}\n{second}"


def _finalize(fig: plt.Figure, out_dir: Path, name: str, partition: str,
              extra: str | None = None) -> dict:
    fig.supxlabel(_scope_note(partition, extra), fontsize=7.5, color=SLATE, linespacing=1.5)
    return {name: _save(fig, out_dir, name)}


# ---------------------------------------------------------------------------
# 13. Baseline model comparison (pooled out-of-fold metrics, training rows)
# ---------------------------------------------------------------------------
def chart_baseline_comparison(oof_metrics: dict[str, dict], out_dir: Path) -> dict:
    order = ["dummy_majority", "logistic_regression", "decision_tree", "random_forest"]
    metrics = ["accuracy", "precision", "recall", "f1", "average_precision"]
    metric_labels = ["Accuracy", "Precision (failure)", "Recall (failure)",
                     "F1 (failure)", "Avg precision"]
    x = np.arange(len(metrics))
    width = 0.2

    fig, ax = plt.subplots(figsize=(9.6, 5.6))
    for i, algo in enumerate(order):
        vals = [oof_metrics[algo][m] for m in metrics]
        ax.bar(x + (i - 1.5) * width, vals, width,
               label=_display_name(algo), color=MODEL_COLORS[algo],
               edgecolor="white", linewidth=0.4)
        for xi, v in zip(x + (i - 1.5) * width, vals):
            ax.text(xi, v + 0.012, f"{v:.2f}", ha="center", va="bottom",
                    fontsize=6.6, color=TEXT)
    ax.set_xticks(x, metric_labels)
    ax.set_ylim(0, 1.08)
    ax.set_ylabel("Score (training out-of-fold)")
    ax.set_title("Baseline model comparison - failure-class metrics")
    ax.legend(loc="upper right", frameon=False, fontsize=8.5)
    return _finalize(fig, out_dir, "13_baseline_model_comparison.png",
                     "training out-of-fold predictions (pooled, n=8,000 training rows)",
                     "DummyClassifier = majority-class reference floor, not a candidate model.")


def _display_name(algo: str) -> str:
    from ml.pipelines import ALGORITHM_DISPLAY_NAMES

    return ALGORITHM_DISPLAY_NAMES[algo]


# ---------------------------------------------------------------------------
# 14. Cross-validation F1 comparison (per-fold + mean)
# ---------------------------------------------------------------------------
def chart_cv_f1_comparison(fold_f1: dict[str, list[float]], out_dir: Path) -> dict:
    order = ["logistic_regression", "decision_tree", "random_forest", "dummy_majority"]
    n_folds = max(len(v) for v in fold_f1.values())
    x = np.arange(n_folds)
    width = 0.2

    fig, ax = plt.subplots(figsize=(9.6, 5.6))
    for i, algo in enumerate(order):
        vals = fold_f1[algo]
        ax.bar(x + (i - 1.5) * width, vals, width,
               label=_display_name(algo), color=MODEL_COLORS[algo],
               edgecolor="white", linewidth=0.4)
        mean = float(np.mean(vals))
        ax.axhline(mean, color=MODEL_COLORS[algo], linestyle="--", linewidth=1.0, alpha=0.9)
        ax.text(n_folds - 0.55, mean + 0.015, f"mean {mean:.3f}",
                color=MODEL_COLORS[algo], fontsize=7, ha="right")
    ax.set_xticks(x, [f"Fold {i + 1}" for i in x])
    ax.set_ylim(0, 1.08)
    ax.set_ylabel("Failure-class F1 (validation fold)")
    ax.set_title("Five-fold cross-validation F1 - identical folds for all models")
    ax.legend(loc="upper left", frameon=False, fontsize=8.5, ncols=2)
    return _finalize(fig, out_dir, "14_cv_f1_comparison.png",
                     "training partition cross-validation (StratifiedKFold, 5 folds, shuffle, seed 42)")


# ---------------------------------------------------------------------------
# 15. Baseline vs tuned mean CV F1
# ---------------------------------------------------------------------------
def chart_baseline_vs_tuned(baseline_mean_f1: dict[str, float],
                            tuned_mean_f1: dict[str, float], out_dir: Path) -> dict:
    order = ["logistic_regression", "decision_tree", "random_forest"]
    x = np.arange(len(order))
    width = 0.32

    fig, ax = plt.subplots(figsize=(9.0, 5.4))
    base = [baseline_mean_f1[a] for a in order]
    tuned = [tuned_mean_f1[a] for a in order]
    b1 = ax.bar(x - width / 2, base, width, label="Baseline (docs/03 defaults)",
                color=SLATE, edgecolor="white", linewidth=0.4)
    b2 = ax.bar(x + width / 2, tuned, width, label="Tuned (GridSearchCV, refit=F1)",
                color=TEAL, edgecolor="white", linewidth=0.4)
    for bars in (b1, b2):
        for rect in bars:
            ax.text(rect.get_x() + rect.get_width() / 2, rect.get_height() + 0.012,
                    f"{rect.get_height():.3f}", ha="center", va="bottom",
                    fontsize=7.5, color=TEXT)
    ax.set_xticks(x, [_display_name(a) for a in order])
    ax.set_ylim(0, 1.08)
    ax.set_ylabel("Mean cross-validated failure-class F1")
    ax.set_title("Baseline vs tuned - mean training CV F1")
    ax.legend(loc="upper left", frameon=False, fontsize=8.5)
    return _finalize(fig, out_dir, "15_baseline_vs_tuned.png",
                     "training partition cross-validation only (test set not involved)",
                     "Selection uses tuned mean CV F1; recall tie-break; simplicity order LR < DT < RF.")


# ---------------------------------------------------------------------------
# 16. Out-of-fold confusion matrices for the three baseline models
# ---------------------------------------------------------------------------
def chart_oof_confusion_matrices(oof_cm: dict[str, list[list[int]]], out_dir: Path) -> dict:
    order = ["logistic_regression", "decision_tree", "random_forest"]
    fig, axes = plt.subplots(1, 3, figsize=(12.6, 4.6))
    for ax, algo in zip(axes, order):
        cm = np.asarray(oof_cm[algo])
        _draw_confusion_matrix(ax, cm, _display_name(algo))
    fig.suptitle("Baseline out-of-fold confusion matrices (training rows)", fontsize=13, y=1.02)
    fig.tight_layout()
    return _finalize(fig, out_dir, "16_oof_confusion_matrices.png",
                     "training out-of-fold predictions (pooled), class 1 = failure",
                     "Dummy (majority) predicts no failure for everyone: TN-only matrix omitted for space.")


def _draw_confusion_matrix(ax: plt.Axes, cm: np.ndarray, title: str) -> None:
    im = ax.imshow(cm, cmap="Blues", vmin=0, vmax=cm.max())
    ax.set_xticks([0, 1], ["Pred 0\n(no failure)", "Pred 1\n(failure)"])
    ax.set_yticks([0, 1], ["True 0", "True 1"])
    ax.set_title(title, fontsize=10.5)
    ax.grid(False)
    thresh = cm.max() / 2 if cm.max() else 0.5
    labels = [["TN", "FP"], ["FN", "TP"]]
    for i in range(2):
        for j in range(2):
            ax.text(j, i, f"{labels[i][j]}\n{cm[i, j]:,}", ha="center", va="center",
                    fontsize=10, color="white" if cm[i, j] > thresh else TEXT)
    fig = ax.figure
    fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)


# ---------------------------------------------------------------------------
# 17. Final test confusion matrix (selected model)
# ---------------------------------------------------------------------------
def chart_test_confusion_matrix(cm: list[list[int]], model_label: str,
                                out_dir: Path) -> dict:
    fig, ax = plt.subplots(figsize=(6.6, 5.4))
    cm_arr = np.asarray(cm)
    _draw_confusion_matrix(ax, cm_arr, model_label)
    ax.set_title(f"Final held-out test confusion matrix - {model_label}", fontsize=11.5)
    fig.tight_layout()
    return _finalize(fig, out_dir, "17_test_confusion_matrix.png",
                     "final held-out test partition (n=2,000; 68 failures / 1,932 non-failures)",
                     "Evaluated exactly once after the model was locked on training CV evidence.")


# ---------------------------------------------------------------------------
# 18/19. Precision-recall and ROC curves (selected model, final test)
# ---------------------------------------------------------------------------
def chart_pr_curve(y_true: np.ndarray, y_score: np.ndarray, ap: float,
                   model_label: str, out_dir: Path) -> dict:
    from sklearn.metrics import precision_recall_curve

    precision, recall, _ = precision_recall_curve(y_true, y_score)
    prevalence = float(y_true.mean())

    fig, ax = plt.subplots(figsize=(7.4, 5.8))
    ax.plot(recall, precision, color=TEAL, linewidth=2.0,
            label=f"{model_label} (AP = {ap:.3f})")
    ax.axhline(prevalence, color=RED, linestyle="--", linewidth=1.2,
               label=f"No-skill prevalence line ({prevalence:.3f})")
    ax.set_xlabel("Recall (failure class)")
    ax.set_ylabel("Precision (failure class)")
    ax.set_xlim(0, 1.0)
    ax.set_ylim(0, 1.05)
    ax.set_title("Precision-recall curve - final held-out test", fontsize=12)
    ax.legend(loc="upper right", frameon=False, fontsize=8.5)
    fig.tight_layout()
    return _finalize(fig, out_dir, "18_pr_curve.png",
                     "final held-out test partition (evaluated once, after locking)",
                     "AP = average precision from the model-estimated failure scores (not PR-AUC).")


def chart_roc_curve(y_true: np.ndarray, y_score: np.ndarray, auc: float,
                    model_label: str, out_dir: Path) -> dict:
    from sklearn.metrics import roc_curve

    fpr, tpr, _ = roc_curve(y_true, y_score)

    fig, ax = plt.subplots(figsize=(7.4, 5.8))
    ax.plot(fpr, tpr, color=NAVY, linewidth=2.0,
            label=f"{model_label} (ROC-AUC = {auc:.3f})")
    ax.plot([0, 1], [0, 1], color=SLATE, linestyle="--", linewidth=1.2,
            label="Chance diagonal (AUC = 0.500)")
    ax.set_xlabel("False positive rate")
    ax.set_ylabel("True positive rate (recall)")
    ax.set_xlim(0, 1.0)
    ax.set_ylim(0, 1.05)
    ax.set_title("ROC curve - final held-out test", fontsize=12)
    ax.legend(loc="lower right", frameon=False, fontsize=8.5)
    fig.tight_layout()
    return _finalize(fig, out_dir, "19_roc_curve.png",
                     "final held-out test partition (evaluated once, after locking)",
                     "ROC-AUC recorded as a supplementary metric; selection used failure-class F1.")


# ---------------------------------------------------------------------------
# 20. Global permutation feature importance (six original feature names)
# ---------------------------------------------------------------------------
def chart_feature_importance(importance: dict[str, dict], model_label: str,
                             out_dir: Path) -> dict:
    names = list(importance.keys())
    means = [importance[n]["mean_f1_drop"] for n in names]
    stds = [importance[n]["std_f1_drop"] for n in names]
    order = np.argsort(means)

    fig, ax = plt.subplots(figsize=(9.4, 5.6))
    ax.barh(np.array(names)[order], np.array(means)[order],
            xerr=np.array(stds)[order], color=TEAL, edgecolor="white",
            linewidth=0.4, error_kw={"ecolor": SLATE, "capsize": 3})
    ax.set_xlabel("Mean F1 drop when the feature is randomly permuted (10 repeats)")
    ax.set_title(f"Global permutation feature importance - {model_label}", fontsize=12)
    ax.tick_params(axis="y", labelsize=9.5)
    fig.tight_layout()
    return _finalize(fig, out_dir, "20_feature_importance.png",
                     "final held-out test partition, computed AFTER the model was locked (docs/03 item 7)",
                     "Error bars: std across 10 permutations. Association with model behaviour, not causation.")
