"""Application configuration for the MAINTAIN AI backend (Stage 3).

Sources (precedence high -> low)
--------------------------------
1. Process environment variables.
2. A ``.env`` file at the repository root (simple ``KEY=VALUE`` parser; no
   extra dependency; ``#`` comments and blank lines ignored; quotes stripped;
   the file is optional and git-ignored - never commit it).
3. Documented defaults below.

Variables (mirrors ``.env.example``)
------------------------------------
APP_HOST
    Bind host. Default ``127.0.0.1`` (localhost only; deployment beyond
    localhost is out of Stage 3 scope per docs/04).
APP_PORT
    Bind port. Default ``8000``.
DB_PATH
    SQLite database file. Default ``data/runtime/maintain_ai.db``.
    Relative paths resolve against the repository root. The file is
    git-ignored (``*.db``) - prediction history is runtime data.
ARTIFACTS_DIR
    Directory holding Stage 1/2 artifacts (``data_summary.json``,
    ``stage2/*.json``, ``charts/``). Default ``artifacts``.
MODEL_DIR
    Directory holding ``best_model_pointer.json`` and the versioned model
    artifacts. Default ``models``. (Added in Stage 3; compatible with the
    Stage 2 pointer layout because ``ml.predict.load_model`` resolves the
    pointer's artifact paths against this directory.)
ALLOWED_ORIGINS
    Comma-separated CORS origins allowed to call the API from a browser
    (the Stage 4 frontend). Default ``http://localhost:5173,http://127.0.0.1:5173``.
    A wildcard ``*`` is rejected at startup (fail closed): CORS is restricted
    to explicitly configured origins only.

All path-typed settings are stored as absolute ``pathlib.Path`` objects so
behavior is identical on Windows, Linux and macOS.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

_REPO_ROOT_FROM_HERE = Path(__file__).resolve().parents[2]


class ConfigurationError(RuntimeError):
    """Raised for invalid or unsafe configuration; aborts startup."""


def _parse_env_file(path: Path) -> dict[str, str]:
    """Minimal .env parser: KEY=VALUE lines, '#' comments, optional quotes."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        if key:
            values[key] = value
    return values


def _get(env: Mapping[str, str], key: str, default: str) -> str:
    value = env.get(key)
    if value is None or value.strip() == "":
        return default
    return value.strip()


def _resolve_path(env: Mapping[str, str], key: str, default: str, repo_root: Path) -> Path:
    raw = Path(_get(env, key, default))
    if not raw.is_absolute():
        raw = repo_root / raw
    return raw.resolve()


@dataclass(frozen=True)
class Settings:
    """Validated, immutable runtime configuration."""

    app_host: str
    app_port: int
    db_path: Path
    artifacts_dir: Path
    model_dir: Path
    allowed_origins: tuple[str, ...]
    repo_root: Path = field(default_factory=lambda: _REPO_ROOT_FROM_HERE)

    @classmethod
    def from_env(
        cls,
        env: Mapping[str, str] | None = None,
        repo_root: Path | None = None,
    ) -> "Settings":
        env_map = dict(env if env is not None else os.environ)
        root = (repo_root or _REPO_ROOT_FROM_HERE).resolve()

        # .env file supplies values that are NOT already in the environment.
        file_values = _parse_env_file(root / ".env")
        merged: dict[str, str] = {**file_values, **env_map}

        host = _get(merged, "APP_HOST", "127.0.0.1")
        port_raw = _get(merged, "APP_PORT", "8000")
        try:
            port = int(port_raw)
        except ValueError as exc:
            raise ConfigurationError(f"APP_PORT must be an integer, got {port_raw!r}.") from exc
        if not (1 <= port <= 65535):
            raise ConfigurationError(f"APP_PORT out of range 1-65535: {port}.")

        origins_raw = _get(
            merged, "ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
        )
        origins = tuple(
            origin.strip().rstrip("/")
            for origin in origins_raw.split(",")
            if origin.strip()
        )
        if not origins:
            raise ConfigurationError(
                "ALLOWED_ORIGINS must contain at least one explicit origin."
            )
        if "*" in origins:
            raise ConfigurationError(
                'ALLOWED_ORIGINS wildcard "*" is not allowed: CORS is restricted '
                "to explicitly configured frontend origins (Stage 3 authorization "
                "section 11)."
            )

        settings = cls(
            app_host=host,
            app_port=port,
            db_path=_resolve_path(merged, "DB_PATH", "data/runtime/maintain_ai.db", root),
            artifacts_dir=_resolve_path(merged, "ARTIFACTS_DIR", "artifacts", root),
            model_dir=_resolve_path(merged, "MODEL_DIR", "models", root),
            allowed_origins=origins,
            repo_root=root,
        )
        return settings
