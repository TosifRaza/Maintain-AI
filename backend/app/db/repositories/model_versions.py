"""Repository for the ``model_versions`` table (approved schema contract).

Identity immutability rule (authorization section 8): the ``version`` string
is the PRIMARY KEY and is NEVER updated. Registration uses ``INSERT OR
IGNORE`` and reports whether the row was newly inserted; re-registering the
same active version on restart is a no-op that neither duplicates nor
overwrites the historical record. Registering a DIFFERENT version simply
adds a new row - historical model versions remain untouched.
"""

from __future__ import annotations

import sqlite3
from typing import Any


def register_model_version(
    conn: sqlite3.Connection,
    *,
    version: str,
    algorithm: str,
    dataset_sha256: str,
    trained_at: str,
    metadata_path: str,
) -> bool:
    """Insert the active model version if absent. True when newly inserted.

    Callers must run this inside an explicit transaction. ``metadata_path``
    is stored exactly as recorded in the trusted pointer (repository-relative
    artifact path, not user-controlled, never exposed by the API).
    """
    cur = conn.execute(
        "INSERT OR IGNORE INTO model_versions "
        "(version, algorithm, dataset_sha256, trained_at, metadata_path) "
        "VALUES (?, ?, ?, ?, ?)",
        (version, algorithm, dataset_sha256, trained_at, metadata_path),
    )
    return cur.rowcount > 0


def get_model_version(conn: sqlite3.Connection, version: str) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT version, algorithm, dataset_sha256, trained_at, metadata_path "
        "FROM model_versions WHERE version = ?",
        (version,),
    ).fetchone()
    return dict(row) if row is not None else None


def count_model_versions(conn: sqlite3.Connection) -> int:
    row = conn.execute("SELECT COUNT(*) FROM model_versions").fetchone()
    return int(row[0])
