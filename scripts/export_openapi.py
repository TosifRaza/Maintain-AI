"""Export the backend's OpenAPI schema to artifacts/api/openapi.json.

Usage:
    python scripts/export_openapi.py

The export is produced from the live application factory (no server start,
no database writes, no model load - the lifespan is not executed). The
committed file is used by the Stage 3 contract-drift test and by the Stage 4
frontend team as the stable interface reference.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from backend.app.config import Settings  # noqa: E402
from backend.app.main import create_app  # noqa: E402

OUT_PATH = REPO_ROOT / "artifacts" / "api" / "openapi.json"


def main() -> int:
    # Explicit env (not the developer's .env) so the export is reproducible.
    settings = Settings.from_env(env={"DB_PATH": "data/runtime/openapi_export.db"})
    app = create_app(settings)
    schema = app.openapi()
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(json.dumps(schema, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"OpenAPI schema written to {OUT_PATH.relative_to(REPO_ROOT)}")
    print("paths:")
    for path, methods in sorted(schema["paths"].items()):
        print(f"  {', '.join(sorted(m.upper() for m in methods))} {path}")
    print(f"schemas: {', '.join(sorted(schema['components']['schemas'].keys()))}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
