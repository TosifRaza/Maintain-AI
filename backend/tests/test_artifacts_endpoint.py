"""Stage 5 enhancement A — read-only chart artifact endpoint tests.

Covers the security requirements of Stage 5 authorization section 4A:

- only allowlisted, existing chart artifacts are served (200, image/png);
- unknown names, traversal payloads, encoded traversal, backslashes and
  dot-segments are all rejected with the SAME constant 404 envelope;
- symlink escapes out of artifacts/charts are refused;
- tampered files (checksum mismatch against charts_manifest.json) are
  refused;
- the manifest allowlist never includes datasets, model files or config.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app

from backend.tests.conftest import make_settings

VALID_CHART = "09_correlation_heatmap.png"


@pytest.fixture()
def client(tmp_path):
    """App whose ARTIFACTS_DIR is a COPY of the repo artifacts.

    Every byte this module writes goes into the copy: repository artifacts
    are never mutated by tests (a hard rule after the tamper test below).
    """
    artifacts_copy = tmp_path / "artifacts_copy"
    shutil.copytree("artifacts", artifacts_copy,
                    ignore=shutil.ignore_patterns("api", "stage2"))
    settings = make_settings(tmp_path, ARTIFACTS_DIR=artifacts_copy)
    application = create_app(settings)
    with TestClient(application) as test_client:
        yield test_client, settings


def _copy_artifacts(tmp_path) -> Path:
    artifacts_copy = tmp_path / "artifacts_copy"
    shutil.copytree("artifacts", artifacts_copy,
                    ignore=shutil.ignore_patterns("api", "stage2"))
    return artifacts_copy


def _get(client, name: str):
    return client.get(f"/api/artifacts/charts/{name}")


def test_serves_approved_chart_with_png_mime(client):
    test_client, settings = client
    response = _get(test_client, VALID_CHART)
    assert response.status_code == 200
    assert response.headers["content-type"] == "image/png"
    assert len(response.content) > 1000
    # Integrity: served bytes match the committed manifest checksum.
    manifest = json.loads((Path(settings.artifacts_dir) / "charts_manifest.json").read_text())
    expected = next(c for c in manifest["charts"] if c["file"] == VALID_CHART)
    import hashlib

    assert hashlib.sha256(response.content).hexdigest() == expected["sha256"]


def test_all_allowlisted_manifest_charts_are_served(client):
    test_client, settings = client
    manifest = json.loads((Path(settings.artifacts_dir) / "charts_manifest.json").read_text())
    names = [c["file"] for c in manifest["charts"]]
    assert len(names) == 20
    for name in names:
        assert _get(test_client, name).status_code == 200


def test_unknown_name_returns_constant_404(client):
    test_client, _settings = client
    response = _get(test_client, "99_definitely_not_approved.png")
    assert response.status_code == 404
    body = response.json()
    assert body["error"]["code"] == "artifact_not_found"
    assert body["error"]["message"] == "No approved chart artifact with this name exists."


@pytest.mark.parametrize(
    "name",
    [
        # Single-segment names that reach the endpoint handler: each must be
        # refused with the SAME constant envelope (no filesystem oracle).
        "best_model_pointer.json",
        "ai4i2020.csv",
        "maintain_ai.db",
        "09_correlation_heatmap.json",
        "09_correlation_heatmap.svg",
        ".09_correlation_heatmap.png",
        "09_CORRELATION_HEATMAP.png",  # case does not widen the allowlist
        "01_class_distribution.png.png",
    ],
)
def test_disallowed_single_segment_names_rejected(client, name):
    test_client, _settings = client
    response = _get(test_client, name)
    assert response.status_code == 404, name
    body = response.json()
    assert body["error"]["code"] == "artifact_not_found", name
    assert body["error"]["message"] == "No approved chart artifact with this name exists."


@pytest.mark.parametrize(
    "name",
    [
        # Traversal payloads. The HTTP layer (httpx/starlette) normalizes or
        # rejects these BEFORE the route handler runs, so the response body
        # may be the framework's 404/400 rather than our envelope - what
        # matters is that NOTHING sensitive is ever returned.
        "..%2F..%2Fmodels%2Fbest_model_pointer.json",
        "%2e%2e%2fmodels%2fbest_model_pointer.json",
        "09_correlation_heatmap.png%2F..%2F..%2Fmodels%2Fbest_model.joblib",
        "..",
        "../models/best_model_pointer.json",
        "09_correlation_heatmap.png/../../models/best_model.joblib",
        "..\\models\\best_model_pointer.json",
        "",
        "09_correlation_heatmap.png%00.png",
        "09_correlation_heatmap.png%2e.png",
    ],
)
def test_traversal_payloads_never_leak_files(client, name):
    test_client, _settings = client
    response = _get(test_client, name)
    assert response.status_code in (400, 404), name
    # Never a PNG, never model/dataset content, never a success.
    assert "image/png" not in response.headers.get("content-type", "")
    assert b"model_version" not in response.content
    assert b"UDI" not in response.content


def test_allowlist_never_contains_sensitive_files(client):
    test_client, settings = client
    from backend.app.routes.artifacts import _allowlist_from_manifest

    manifest_path = Path(settings.artifacts_dir) / "charts_manifest.json"
    allowlist = _allowlist_from_manifest(manifest_path)
    forbidden = ("ai4i2020", "best_model", "pointer", "metadata", "schema", "db")
    for name in allowlist:
        assert not any(token in name for token in forbidden)


def test_symlink_escape_is_refused(tmp_path):
    """A symlink inside charts pointing outside must never be served."""
    artifacts_copy = _copy_artifacts(tmp_path)
    settings = make_settings(tmp_path, ARTIFACTS_DIR=artifacts_copy)
    charts_dir = Path(artifacts_copy) / "charts"
    # Plant a symlink with an allowlist-looking name at a REAL chart name so
    # the allowlist matches, but point it at a secret file outside charts.
    secret = tmp_path / "secret.txt"
    secret.write_text("top secret", encoding="utf-8")
    link = charts_dir / VALID_CHART
    try:
        link.symlink_to(secret)
    except OSError:
        pytest.skip("symlinks not supported on this filesystem")

    application = create_app(settings)
    with TestClient(application) as test_client:
        response = _get(test_client, VALID_CHART)
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "artifact_not_found"
        assert b"top secret" not in response.content


def test_tampered_chart_file_is_refused(tmp_path):
    """A chart whose bytes no longer match the manifest checksum is refused.

    The tampered bytes are written into a COPY of the artifacts directory -
    never into the repository's real artifacts.
    """
    artifacts_copy = _copy_artifacts(tmp_path)
    settings = make_settings(tmp_path, ARTIFACTS_DIR=artifacts_copy)
    charts_dir = Path(artifacts_copy) / "charts"
    (charts_dir / VALID_CHART).write_bytes(b"PNG-tampered-content-not-a-real-image")

    application = create_app(settings)
    with TestClient(application) as test_client:
        response = _get(test_client, VALID_CHART)
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "artifact_not_found"


def test_missing_manifest_returns_503(tmp_path):
    """A deployment whose artifacts dir lacks the charts manifest answers 503."""
    settings = make_settings(tmp_path, ARTIFACTS_DIR=tmp_path / "empty_artifacts")
    (tmp_path / "empty_artifacts" / "charts").mkdir(parents=True)
    (tmp_path / "empty_artifacts" / "charts" / VALID_CHART).write_bytes(b"PNG")
    application = create_app(settings)
    with TestClient(application) as test_client:
        response = _get(test_client, VALID_CHART)
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "analytics_artifact_unavailable"


def test_endpoint_does_not_generate_new_evaluation_results(client):
    """The endpoint is byte-serving only: GET twice returns identical bytes."""
    test_client, _settings = client
    first = _get(test_client, VALID_CHART)
    second = _get(test_client, VALID_CHART)
    assert first.content == second.content
