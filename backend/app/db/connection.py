"""SQLite connection management (Stage 3 authorization section 8).

Rules enforced here for EVERY connection:

- ``PRAGMA foreign_keys=ON`` is executed immediately after connect, so the
  ``predictions.model_version -> model_versions.version`` foreign key is
  enforced on every code path (verified by test T10).
- ``PRAGMA busy_timeout=5000`` so concurrent requests serialize on SQLite's
  file lock instead of failing with "database is locked".
- ``sqlite3.Row`` row factory for name-based access.
- Connections are created per operation and always closed by the context
  managers below (no shared mutable connection state across requests/threads;
  FastAPI runs sync endpoints in a thread pool).

Transactions: the ``transaction()`` context manager opens an explicit
``BEGIN IMMEDIATE`` write transaction and either commits (success) or rolls
back and re-raises (any exception) - callers never build SQL strings with
interpolated values; all statements use bound parameters (``?``).
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from collections.abc import Iterator
from pathlib import Path

BUSY_TIMEOUT_MS = 5000


def connect(db_path: Path | str) -> sqlite3.Connection:
    """Open a new SQLite connection with the required pragmas applied."""
    conn = sqlite3.connect(str(db_path), timeout=BUSY_TIMEOUT_MS / 1000.0)
    conn.row_factory = sqlite3.Row
    # Per-connection pragmas (must be outside any transaction to take effect).
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute(f"PRAGMA busy_timeout={BUSY_TIMEOUT_MS}")
    return conn


@contextmanager
def connection(db_path: Path | str) -> Iterator[sqlite3.Connection]:
    """Read/write connection that is always closed; autocommit-style reads."""
    conn = connect(db_path)
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def transaction(db_path: Path | str) -> Iterator[sqlite3.Connection]:
    """Explicit write transaction: commit on success, rollback on any error.

    BEGIN IMMEDIATE acquires the write lock up front so two concurrent
    prediction writes queue on busy_timeout instead of failing mid-write.
    """
    conn = connect(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
        except BaseException:
            conn.rollback()
            raise
        else:
            conn.commit()
    finally:
        conn.close()
