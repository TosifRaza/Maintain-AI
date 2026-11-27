"""Clean-kernel notebook execution for MAINTAIN AI.

Executes a notebook in-place on a fresh Python kernel (nbclient), then reports
cell counts and any error outputs. Exit code 1 if any cell raised an error.

This makes the "clean-kernel execution" claims in the stage reports reproducible
from inside the repository with a portable relative-path command.

Usage (from the repository root):
    python scripts/execute_notebook.py notebooks/analysis.ipynb
    python scripts/execute_notebook.py notebooks/model_development.ipynb
"""

from __future__ import annotations

import sys
from pathlib import Path

import nbclient
import nbformat as nbf

REPO_ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("Usage: python scripts/execute_notebook.py <notebook.ipynb>")
        return 2
    path = (REPO_ROOT / argv[0]).resolve()
    if not path.exists():
        print(f"Notebook not found: {path}")
        return 2
    if REPO_ROOT not in path.parents:
        print(f"Refusing to execute notebooks outside the repository: {path}")
        return 2

    nb = nbf.read(path, as_version=4)
    client = nbclient.NotebookClient(
        nb,
        timeout=900,
        kernel_name="python3",
        resources={"metadata": {"path": str(REPO_ROOT)}},
        allow_errors=False,
    )
    client.execute()
    nbf.write(nb, str(path))

    errors: list[str] = []
    counts: dict[str, int] = {}
    for cell in nb.cells:
        counts[cell.cell_type] = counts.get(cell.cell_type, 0) + 1
        if cell.cell_type == "code":
            for out in cell.get("outputs", []):
                if out.get("output_type") == "error":
                    errors.append(out.get("ename", "UnknownError"))
    print(f"Executed notebook saved: {path}")
    print(f"Cells: {counts}")
    print(f"Execution errors: {errors if errors else 'none'}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
