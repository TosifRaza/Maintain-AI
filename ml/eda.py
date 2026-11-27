"""Exploratory data analysis for MAINTAIN AI (Stage 1).

Scope discipline (docs/03; Stage 1 authorization section 6):
- Full-dataset values are used ONLY for schema/integrity context (shape,
  missing, duplicates, label anomalies, overall class/type counts).
- Every analytical chart and every feature/target statistic is computed on the
  TRAINING partition only (8,000 rows), so the held-out test partition cannot
  influence exploratory decisions or feature engineering.
- Charts state their scope explicitly; no causal language is used anywhere.

Charts are written to artifacts/charts/ at 150 dpi (publication quality) and
the combined statistics are written to artifacts/data_summary.json.

CLI:
    python -m ml.eda build [--data PATH] [--artifacts DIR]
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# Backend note: no backend is forced here on purpose. In headless CLI runs
# matplotlib automatically selects Agg; inside Jupyter the inline backend
# stays active so charts render in the notebook as well as being saved.

from ml.data import (
    REPO_ROOT,
    build_feature_matrix,
    build_target_vector,
    compute_sha256,
    inspect_file_encoding,
    load_raw_csv,
    make_stratified_split,
    validate_dataset,
)
from ml.features import (
    DATASET_SHA256,
    NUMERIC_FEATURES,
    TARGET_COLUMN,
)

# Industrial SaaS palette (docs/05_UI_UX.md)
NAVY = "#101C30"
TEXT = "#0F172A"
TEAL = "#0F766E"
AMBER = "#B45309"
RED = "#B91C1C"
SLATE = "#64748B"
GRID = "#CBD5E1"
CARD = "#F1F5F9"

plt.rcParams.update(
    {
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "axes.edgecolor": GRID,
        "axes.labelcolor": TEXT,
        "axes.grid": True,
        "grid.color": GRID,
        "grid.linewidth": 0.6,
        "grid.alpha": 0.55,
        "xtick.color": SLATE,
        "ytick.color": SLATE,
        "axes.unicode_minus": False,
        "font.size": 10,
    }
)

SOURCE_NOTE = "Source: UCI AI4I 2020 Predictive Maintenance Dataset (CC BY 4.0) - synthetic benchmark, not live industrial data."


def _save(fig: plt.Figure, out_dir: Path, name: str) -> dict:
    out_path = out_dir / name
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    return {"file": f"charts/{name}", "bytes": out_path.stat().st_size}


def _scope_note(partition: str, n: int, extra: str | None = None) -> str:
    first = f"{SOURCE_NOTE}"
    second = f"Scope: {partition} (n={n:,})."
    if extra:
        second = f"{second} {extra}"
    return f"{first}\n{second}"


# ---------------------------------------------------------------------------
# Chart builders (each returns the chart registry entry)
# ---------------------------------------------------------------------------
def chart_class_distribution(ax: plt.Axes, counts: dict) -> None:
    labels = ["No failure (0)", "Failure (1)"]
    vals = [counts["0"], counts["1"]]
    colors = [TEAL, RED]
    bars = ax.bar(labels, vals, color=colors, width=0.55, zorder=3)
    total = sum(vals)
    for b, v in zip(bars, vals):
        ax.annotate(
            f"{v:,}\n({v / total:.1%})",
            (b.get_x() + b.get_width() / 2, b.get_height()),
            ha="center", va="bottom", fontsize=9, color=TEXT,
        )
    ax.set_ylim(0, max(vals) * 1.18)
    ax.set_ylabel("Training rows")
    ax.set_title("Target class distribution - severe imbalance", fontsize=12, fontweight="bold", loc="left")


def chart_machine_type_distribution(ax: plt.Axes, type_counts: dict) -> None:
    labels = [f"Type {k}" for k in ["L", "M", "H"]]
    vals = [type_counts.get(k, 0) for k in ["L", "M", "H"]]
    bars = ax.bar(labels, vals, color=[NAVY, TEAL, AMBER], width=0.55, zorder=3)
    for b, v in zip(bars, vals):
        ax.annotate(f"{v:,}", (b.get_x() + b.get_width() / 2, b.get_height()),
                    ha="center", va="bottom", fontsize=9, color=TEXT)
    ax.set_ylim(0, max(vals) * 1.15)
    ax.set_ylabel("Rows (full dataset)")
    ax.set_title("Machine quality type distribution (integrity context)", fontsize=12, fontweight="bold", loc="left")


def chart_failure_frequency_by_type(ax: plt.Axes, train_df: pd.DataFrame) -> None:
    stats = (
        train_df.groupby("Type")[TARGET_COLUMN]
        .agg(failures="sum", rows="count")
        .reindex(["L", "M", "H"])
    )
    rate = stats["failures"] / stats["rows"] * 100
    bars = ax.bar(stats.index, rate, color=[AMBER, TEAL, NAVY], width=0.55, zorder=3)
    for b, (typ, r) in zip(bars, rate.items()):
        ax.annotate(
            f"{r:.2f}%\n({int(stats.loc[typ, 'failures'])} / {int(stats.loc[typ, 'rows']):,})",
            (b.get_x() + b.get_width() / 2, b.get_height()),
            ha="center", va="bottom", fontsize=9, color=TEXT,
        )
    overall = train_df[TARGET_COLUMN].mean() * 100
    ax.axhline(overall, color=RED, linestyle="--", linewidth=1.2, zorder=4)
    ax.text(0.99, overall + 0.12, f"overall {overall:.2f}%", transform=ax.get_yaxis_transform(),
            ha="right", fontsize=8, color=RED)
    ax.set_ylim(0, max(rate) * 1.25)
    ax.set_xlabel("Machine quality type")
    ax.set_ylabel("Failure rate (%)")
    ax.set_title("Failure frequency by machine type (training partition)", fontsize=12, fontweight="bold", loc="left")


def chart_numeric_distribution(ax: plt.Axes, series: pd.Series, title: str, unit: str, color: str) -> None:
    ax.hist(series, bins=30, color=color, alpha=0.85, edgecolor="white", linewidth=0.4, zorder=3)
    mean, median = float(series.mean()), float(series.median())
    ax.axvline(mean, color=NAVY, linestyle="--", linewidth=1.2, zorder=4)
    ax.axvline(median, color=AMBER, linestyle=":", linewidth=1.4, zorder=4)
    ax.text(0.99, 0.97, f"mean {mean:.2f} | median {median:.2f} | sd {series.std():.2f}",
            transform=ax.transAxes, ha="right", va="top", fontsize=8, color=SLATE)
    ax.set_xlabel(f"{title} ({unit})")
    ax.set_ylabel("Training rows")
    ax.set_title(title, fontsize=12, fontweight="bold", loc="left")


def chart_correlation_heatmap(ax: plt.Axes, corr: pd.DataFrame) -> None:
    data = corr.to_numpy()
    im = ax.imshow(data, cmap="RdBu_r", vmin=-1, vmax=1)
    ax.grid(False)
    labels = [
        "Air temp [K]", "Process temp [K]", "Rot. speed [rpm]", "Torque [Nm]",
        "Tool wear [min]", "Machine failure",
    ]
    ax.set_xticks(range(len(labels)), labels, rotation=35, ha="right", fontsize=8)
    ax.set_yticks(range(len(labels)), labels, fontsize=8)
    for i in range(data.shape[0]):
        for j in range(data.shape[1]):
            v = data[i, j]
            ax.text(j, i, f"{v:+.2f}", ha="center", va="center", fontsize=7.5,
                    color="white" if abs(v) > 0.55 else TEXT)
    ax.set_title("Pearson correlation - numeric features and target",
                 fontsize=12, fontweight="bold", loc="left")
    cbar = ax.figure.colorbar(im, ax=ax, shrink=0.85)
    cbar.ax.tick_params(labelsize=8)


def chart_features_by_class(fig: plt.Figure, train_df: pd.DataFrame, axes) -> None:
    mask_fail = train_df[TARGET_COLUMN] == 1
    for ax, feat in zip(axes, NUMERIC_FEATURES):
        no_fail = train_df.loc[~mask_fail, feat]
        fail = train_df.loc[mask_fail, feat]
        bins = np.histogram_bin_edges(np.concatenate([no_fail, fail]), bins=30)
        ax.hist(no_fail, bins=bins, density=True, color=TEAL, alpha=0.6, edgecolor="white",
                linewidth=0.3, zorder=3, label="No failure")
        ax.hist(fail, bins=bins, density=True, color=RED, alpha=0.6, edgecolor="white",
                linewidth=0.3, zorder=4, label="Failure")
        ax.set_title(feat, fontsize=9.5)
        ax.tick_params(labelsize=8)
    # Legend lives in the unused sixth cell so it can never collide with the title.
    axes[-1].axis("off")
    handles, labels_ = axes[0].get_legend_handles_labels()
    axes[-1].legend(handles, labels_, loc="center", frameon=False, fontsize=11)


def chart_torque_vs_speed(ax: plt.Axes, train_df: pd.DataFrame) -> None:
    no_fail = train_df[train_df[TARGET_COLUMN] == 0]
    fail = train_df[train_df[TARGET_COLUMN] == 1]
    ax.scatter(no_fail["Rotational speed [rpm]"], no_fail["Torque [Nm]"],
               s=7, color=TEAL, alpha=0.25, edgecolors="none", zorder=3, label="No failure")
    ax.scatter(fail["Rotational speed [rpm]"], fail["Torque [Nm]"],
               s=14, color=RED, alpha=0.75, edgecolors="white", linewidths=0.3, zorder=4, label="Failure")
    ax.set_xlabel("Rotational speed (rpm)")
    ax.set_ylabel("Torque (Nm)")
    ax.legend(loc="upper left", frameon=False, fontsize=9)
    r = float(np.corrcoef(train_df["Rotational speed [rpm]"], train_df["Torque [Nm]"])[0, 1])
    ax.text(0.99, 0.97, f"Pearson r = {r:+.3f}", transform=ax.transAxes,
            ha="right", va="top", fontsize=9, color=TEXT)
    ax.set_title("Torque vs rotational speed, coloured by class (training partition)",
                 fontsize=12, fontweight="bold", loc="left")


def chart_temperature_difference(ax: plt.Axes, train_df: pd.DataFrame) -> None:
    diff = train_df["Process temperature [K]"] - train_df["Air temperature [K]"]
    no_fail, fail = diff[train_df[TARGET_COLUMN] == 0], diff[train_df[TARGET_COLUMN] == 1]
    bins = np.histogram_bin_edges(diff, bins=30)
    ax.hist(no_fail, bins=bins, density=True, color=TEAL, alpha=0.6, edgecolor="white",
            linewidth=0.3, zorder=3, label="No failure")
    ax.hist(fail, bins=bins, density=True, color=RED, alpha=0.6, edgecolor="white",
            linewidth=0.3, zorder=4, label="Failure")
    ax.axvline(float(diff.mean()), color=NAVY, linestyle="--", linewidth=1.2, zorder=5)
    ax.set_xlabel("Process temperature - Air temperature (K)")
    ax.set_ylabel("Density")
    ax.legend(loc="upper left", frameon=False, fontsize=9)
    ax.text(0.99, 0.97, f"mean {diff.mean():.2f} K | sd {diff.std():.2f} K | range "
                        f"[{diff.min():.2f}, {diff.max():.2f}]",
            transform=ax.transAxes, ha="right", va="top", fontsize=8, color=SLATE)
    ax.set_title("Temperature difference analysis (training partition)",
                 fontsize=12, fontweight="bold", loc="left")


# ---------------------------------------------------------------------------
# Statistics assembly
# ---------------------------------------------------------------------------
def describe_series(s: pd.Series) -> dict:
    q1, med, q3 = s.quantile([0.25, 0.50, 0.75])
    return {
        "mean": round(float(s.mean()), 4),
        "std": round(float(s.std()), 4),
        "min": round(float(s.min()), 4),
        "q1": round(float(q1), 4),
        "median": round(float(med), 4),
        "q3": round(float(q3), 4),
        "max": round(float(s.max()), 4),
    }


def build_summary(
    df_full: pd.DataFrame,
    validation: dict,
    split: dict,
    train_df: pd.DataFrame,
    chart_entries: list[dict],
) -> dict:
    num_cols = NUMERIC_FEATURES + [TARGET_COLUMN]
    corr = train_df[num_cols].corr(numeric_only=True).round(4)
    by_class: dict[str, dict] = {}
    for feat in NUMERIC_FEATURES:
        by_class[feat] = {
            str(k): describe_series(train_df.loc[train_df[TARGET_COLUMN] == k, feat])
            for k in (0, 1)
        }
    diff = train_df["Process temperature [K]"] - train_df["Air temperature [K]"]
    failure_by_type = (
        train_df.groupby("Type")[TARGET_COLUMN]
        .agg(failures="sum", rows="count", rate=lambda s: round(float(s.mean()), 6))
        .reindex(["L", "M", "H"])
    )
    return {
        "artifact": "data_summary",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "generator": "python -m ml.eda build",
        "dataset": {
            "name": "AI4I 2020 Predictive Maintenance Dataset",
            "source_url": "https://archive.ics.uci.edu/dataset/601/ai4i",
            "doi": "https://doi.org/10.24432/C5HS5C",
            "license": "CC BY 4.0",
            "sha256": DATASET_SHA256,
            "shape": validation["shape"],
            "columns": validation["columns"],
            "dtypes": validation["dtypes"],
            "missing_values_total": validation["missing_values_total"],
            "exact_duplicate_rows": validation["exact_duplicate_rows"],
            "duplicate_feature_vector_rows": validation["duplicate_feature_vector_rows"],
            "label_anomalies": validation["label_anomalies"],
            "target_counts_full_dataset": validation["target_counts"],
            "target_failure_rate_full_dataset": validation["target_failure_rate"],
            "machine_type_counts_full_dataset": validation["machine_type_counts"],
            "numeric_ranges_full_dataset": validation["numeric_ranges"],
        },
        "split": {
            "manifest": "artifacts/split_manifest.json",
            "random_state": split["random_state"],
            "test_size": split["test_size"],
            "train_rows": split["train_rows"],
            "test_rows": split["test_rows"],
            "train_class_counts": split["train_class_counts"],
            "test_class_counts": split["test_class_counts"],
            "train_failure_rate": split["train_failure_rate"],
            "test_failure_rate": split["test_failure_rate"],
            "overlap_rows": split["overlap_rows"],
            "covers_all_rows": split["covers_all_rows"],
            "indices_digest_sha256": split["indices_digest_sha256"],
        },
        "training_partition": {
            "scope": "ALL analytical statistics below use the training partition only",
            "rows": int(len(train_df)),
            "failures": int(train_df[TARGET_COLUMN].sum()),
            "type_counts": {k: int(v) for k, v in train_df["Type"].value_counts().sort_index().items()},
            "failure_rate_by_type": {
                typ: {
                    "failures": int(row["failures"]),
                    "rows": int(row["rows"]),
                    "rate": float(row["rate"]),
                }
                for typ, row in failure_by_type.iterrows()
            },
            "descriptive_stats": {c: describe_series(train_df[c]) for c in NUMERIC_FEATURES},
            "correlation_pearson": {c: corr.loc[c].to_dict() for c in num_cols},
            "feature_stats_by_class": by_class,
            "torque_vs_speed_pearson_r": float(
                np.corrcoef(train_df["Rotational speed [rpm]"], train_df["Torque [Nm]"])[0, 1]
            ),
            "temperature_difference": {
                "mean_k": round(float(diff.mean()), 4),
                "std_k": round(float(diff.std()), 4),
                "min_k": round(float(diff.min()), 4),
                "max_k": round(float(diff.max()), 4),
                "by_class": {
                    str(k): describe_series(diff[train_df[TARGET_COLUMN] == k]) for k in (0, 1)
                },
            },
        },
        "charts": chart_entries,
    }


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------
def run_eda(data_path: Path, artifacts_dir: Path) -> dict:
    charts_dir = artifacts_dir / "charts"
    charts_dir.mkdir(parents=True, exist_ok=True)

    file_info = inspect_file_encoding(data_path)
    df = load_raw_csv(data_path)
    validation = validate_dataset(df)
    sha = compute_sha256(data_path)
    assert sha == DATASET_SHA256, "dataset checksum changed; refusing to analyse"

    split = make_stratified_split(df, test_size=0.20, random_state=42, dataset_sha256=sha)
    train_df = df.iloc[split["train_indices"]].reset_index(drop=True)
    n_train = len(train_df)

    entries: list[dict] = []
    note = _scope_note("training partition", n_train)
    note_full = _scope_note("full dataset (integrity context only)", len(df))

    # 01 class distribution (training scope, full-dataset context in the footnote)
    note_ctx = _scope_note(
        "training partition", n_train,
        extra=("Full dataset (integrity context): "
               f"{validation['target_counts']['1']:,} failures / "
               f"{validation['target_counts']['0']:,} non-failures."),
    )
    fig, ax = plt.subplots(figsize=(6.4, 4.6), constrained_layout=True)
    chart_class_distribution(ax, split["train_class_counts"])
    fig.supxlabel(note_ctx, fontsize=8, color=SLATE)
    entries.append(_save(fig, charts_dir, "01_class_distribution.png"))

    # 02 machine type distribution (integrity context)
    fig, ax = plt.subplots(figsize=(6.4, 4.4), constrained_layout=True)
    chart_machine_type_distribution(ax, validation["machine_type_counts"])
    fig.supxlabel(note_full, fontsize=8, color=SLATE)
    entries.append(_save(fig, charts_dir, "02_machine_type_distribution.png"))

    # 03 failure frequency by type (training)
    fig, ax = plt.subplots(figsize=(6.8, 4.6), constrained_layout=True)
    chart_failure_frequency_by_type(ax, train_df)
    fig.supxlabel(note, fontsize=8, color=SLATE)
    entries.append(_save(fig, charts_dir, "03_failure_frequency_by_type.png"))

    # 04-08 single-feature distributions (training)
    single_specs = [
        ("Air temperature [K]", "Air temperature", "K", TEAL, "04_air_temperature_distribution.png"),
        ("Process temperature [K]", "Process temperature", "K", TEAL, "05_process_temperature_distribution.png"),
        ("Rotational speed [rpm]", "Rotational speed", "rpm", NAVY, "06_rotational_speed_distribution.png"),
        ("Torque [Nm]", "Torque", "Nm", NAVY, "07_torque_distribution.png"),
        ("Tool wear [min]", "Tool wear", "min", AMBER, "08_tool_wear_distribution.png"),
    ]
    for col, title, unit, color, fname in single_specs:
        fig, ax = plt.subplots(figsize=(6.4, 4.4), constrained_layout=True)
        chart_numeric_distribution(ax, train_df[col], title, unit, color)
        fig.supxlabel(note, fontsize=8, color=SLATE)
        entries.append(_save(fig, charts_dir, fname))

    # 09 correlation heatmap (training)
    num_cols = NUMERIC_FEATURES + [TARGET_COLUMN]
    corr = train_df[num_cols].corr(numeric_only=True)
    fig, ax = plt.subplots(figsize=(8.8, 6.2), constrained_layout=True)
    chart_correlation_heatmap(ax, corr)
    fig.supxlabel(note, fontsize=8, color=SLATE)
    entries.append(_save(fig, charts_dir, "09_correlation_heatmap.png"))

    # 10 feature distributions by class (training)
    fig, axes = plt.subplots(2, 3, figsize=(11.5, 6.6), constrained_layout=True)
    chart_features_by_class(fig, train_df, axes.ravel())
    fig.suptitle("Feature distributions grouped by failure class", fontsize=13, fontweight="bold")
    fig.supxlabel(note, fontsize=8, color=SLATE)
    entries.append(_save(fig, charts_dir, "10_features_by_failure_class.png"))

    # 11 torque vs speed (training)
    fig, ax = plt.subplots(figsize=(7.0, 5.0), constrained_layout=True)
    chart_torque_vs_speed(ax, train_df)
    fig.supxlabel(note, fontsize=8, color=SLATE)
    entries.append(_save(fig, charts_dir, "11_torque_vs_rotational_speed.png"))

    # 12 temperature difference (training)
    fig, ax = plt.subplots(figsize=(7.0, 5.0), constrained_layout=True)
    chart_temperature_difference(ax, train_df)
    fig.supxlabel(note, fontsize=8, color=SLATE)
    entries.append(_save(fig, charts_dir, "12_temperature_difference.png"))

    return build_summary(df, validation, split, train_df, entries)


def _cli(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reproducible Stage 1 EDA for MAINTAIN AI.")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("build", help="run EDA -> artifacts/data_summary.json + charts/")
    p.add_argument("--data", default=str(REPO_ROOT / "data" / "raw" / "ai4i2020.csv"))
    p.add_argument("--artifacts", default=str(REPO_ROOT / "artifacts"))
    args = parser.parse_args(argv)

    summary = run_eda(Path(args.data), Path(args.artifacts))
    out_path = Path(args.artifacts) / "data_summary.json"
    out_path.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")

    tp = summary["training_partition"]
    print(f"Charts written      : {len(summary['charts'])} -> {Path(args.artifacts) / 'charts'}")
    print(f"Summary written     : {out_path}")
    print(f"Training rows       : {tp['rows']:,} (failures {tp['failures']})")
    print("Failure rate by type: " + ", ".join(
        f"{k}={v['rate']:.2%} ({v['failures']}/{v['rows']:,})"
        for k, v in tp["failure_rate_by_type"].items()
    ))
    corr = tp["correlation_pearson"]
    print("Key correlations (training):")
    print(f"  Torque vs Rotational speed : {tp['torque_vs_speed_pearson_r']:+.4f}")
    print(f"  Process vs Air temperature : {corr['Process temperature [K]']['Air temperature [K]']:+.4f}")
    for feat in NUMERIC_FEATURES:
        print(f"  {feat:24s} vs Machine failure : {corr[feat]['Machine failure']:+.4f}")
    td = tp["temperature_difference"]
    print(f"Temp difference (process-air): mean {td['mean_k']:.2f} K, sd {td['std_k']:.2f} K, "
          f"range [{td['min_k']:.2f}, {td['max_k']:.2f}]")
    return 0


if __name__ == "__main__":
    sys.exit(_cli())
