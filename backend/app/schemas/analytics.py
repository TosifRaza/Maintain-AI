"""Schemas for analytics endpoints (/api/data/summary, /api/model/metrics).

The stored Stage 1/2 artifacts are reshaped by their services; these models
type the envelope sections explicitly while the artifact payload sections
are typed as ``dict`` passthrough of the recorded values (honest storage,
no reinterpretation). Every section keeps an explicit scope label so
full-dataset integrity statistics, training-only exploratory statistics,
cross-validation evidence, pooled OOF evidence and the single held-out test
evaluation can never be confused.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class DataSummaryResponse(BaseModel):
    """GET /api/data/summary - real Stage 1 statistics, no fallbacks."""

    source: dict[str, Any] = Field(
        description="Dataset identity: name, UCI source URL, DOI, license, SHA-256 and summary generation info.",
    )
    rows: int = Field(description="Rows in the official dataset (full-dataset integrity scope).")
    columns: int = Field(description="Columns in the official dataset.")
    column_names: list[str] = Field(description="Official CSV column names, in file order.")
    class_counts: dict[str, Any] = Field(
        description=(
            "Failure-class and machine-type counts, each with its scope: "
            "full-dataset integrity counts vs training-only exploratory counts "
            "(test partition contributes class counts for the record only)."
        ),
    )
    missing: dict[str, Any] = Field(description="Missing-value totals (full-dataset scope).")
    duplicates: dict[str, Any] = Field(description="Duplicate-row totals (full-dataset scope).")
    split: dict[str, Any] = Field(
        description="Locked stratified split identity: rows, seed, overlap check, indices digest.",
    )
    training_partition: dict[str, Any] = Field(
        description="Training-only exploratory statistics exactly as recorded in Stage 1.",
    )
    charts: list[str] = Field(description="PNG file names of the generated EDA charts.")
    charts_note: str = Field(description="Clarifies that chart names are file names only.")
    scope_notes: dict[str, str] = Field(
        description="Explicit scope definitions for full-dataset vs training-only statistics.",
    )


class MetricsResponse(BaseModel):
    """GET /api/model/metrics - stored Stage 2 evaluation evidence."""

    model_version: str | None = Field(description="Model version the metrics describe.")
    generated_from: str = Field(
        description="States that metrics come from stored artifacts and are not recalculated.",
    )
    scope_labels: dict[str, str] = Field(
        description="Definitions of the CV / OOF / held-out evidence scopes.",
    )
    protocol: dict[str, Any] = Field(
        description="Cross-validation protocol and search protocol as recorded in Stage 2.",
    )
    baseline_cv: dict[str, Any] = Field(
        description="Per-model baseline 5-fold CV scores (mean/std and per-fold values).",
    )
    oof: dict[str, Any] = Field(
        description="Per-model pooled out-of-fold metrics and confusion matrices (training rows).",
    )
    tuned_cv: dict[str, Any] = Field(
        description="Per-model tuned-model CV results at best grid point, from GridSearchCV.",
    )
    selected_model: dict[str, Any] = Field(
        description="Locked selection record: rule, winner, runner-up, timestamps, test-access flag.",
    )
    heldout: dict[str, Any] = Field(
        description=(
            "Final held-out test evaluation (exactly once, after locking): metrics, "
            "confusion matrix and classification report."
        ),
    )
    feature_importance: dict[str, Any] = Field(
        description="Global permutation importance on the selected model with its interpretation note.",
    )
    scientific_limitations_note: str = Field(
        description="Standing limitation note attached to every metrics response.",
    )
