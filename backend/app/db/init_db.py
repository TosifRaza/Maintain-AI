"""Idempotent database initialization from the approved schema contract.

The authoritative schema is ``contracts/schema.sql`` (Stage 0 planning
baseline, unchanged in Stage 3). This module only executes it verbatim and
verifies the result - it never improvises tables or columns. If a genuine
schema deficiency were discovered, it would be documented and escalated for
approval, not patched silently.

Idempotency: the contract script uses ``CREATE TABLE IF NOT EXISTS`` /
``CREATE INDEX IF NOT EXISTS``, so initialization on an existing database is
a no-op that preserves all stored rows (T10 restart test relies on this).
"""

from __future__ import annotations

from pathlib import Path

from backend.app.db.connection import connection
from backend.app.errors import PersistenceError

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_SCHEMA_PATH = REPO_ROOT / "contracts" / "schema.sql"

REQUIRED_TABLES = ("model_versions", "predictions")

# Readiness probe statements, fully composed at import time from the
# REQUIRED_TABLES constant. Runtime calls never interpolate anything.
_TABLE_PROBES = {table: f"SELECT 1 FROM {table} LIMIT 1" for table in REQUIRED_TABLES}


def init_db(db_path: Path | str, schema_path: Path = DEFAULT_SCHEMA_PATH) -> None:
    """Create the schema if absent; safe to call on every startup."""
    try:
        db = Path(db_path)
        db.parent.mkdir(parents=True, exist_ok=True)
        script = Path(schema_path).read_text(encoding="utf-8")
        with connection(db) as conn:
            conn.executescript(script)
            conn.commit()
            tables = {
                row[0]
                for row in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                )
            }
        missing = [t for t in REQUIRED_TABLES if t not in tables]
        if missing:
            raise PersistenceError(
                f"Database initialization incomplete; missing table(s): {', '.join(missing)}."
            )
    except PersistenceError:
        raise
    except Exception as exc:  # sqlite errors, IO errors -> uniform 503 path
        raise PersistenceError(
            f"Database initialization failed: {type(exc).__name__}."
        ) from exc


def database_ready(db_path: Path | str) -> bool:
    """Cheap readiness probe: schema present and both tables queryable."""
    try:
        with connection(db_path) as conn:
            for table in REQUIRED_TABLES:
                conn.execute(_TABLE_PROBES[table])
        return True
    except Exception:
        return False
