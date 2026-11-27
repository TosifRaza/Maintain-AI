"""Stage 5 enhancement B — CORS exposure of Content-Disposition.

The browser must be able to READ the backend-generated CSV attachment
filename (docs/04 export flow, Stage 4 follow-up). The exposure must:

- add Content-Disposition to Access-Control-Expose-Headers on responses;
- keep the restricted origins policy (no wildcard, no credentials);
- still reject origins that are not explicitly configured.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.app.main import create_app

from backend.tests.conftest import make_settings

ALLOWED_ORIGIN = "http://localhost:5173"


@pytest.fixture()
def client(tmp_path):
    settings = make_settings(tmp_path)
    application = create_app(settings)
    with TestClient(application) as test_client:
        yield test_client


def test_content_disposition_exposed_to_allowed_origin(client):
    response = client.get(
        "/api/predictions/export",
        headers={"Origin": ALLOWED_ORIGIN},
    )
    assert response.status_code == 200
    exposed = response.headers.get("access-control-expose-headers", "")
    assert "content-disposition" in exposed.lower()
    # The backend-generated filename is present on the response itself.
    assert 'filename="predictions_export_' in response.headers["content-disposition"]


def test_exposure_also_on_batch_template(client):
    response = client.get(
        "/api/predict/batch/template",
        headers={"Origin": ALLOWED_ORIGIN},
    )
    assert response.status_code == 200
    assert "content-disposition" in response.headers.get("access-control-expose-headers", "").lower()


def test_no_wildcard_origin_policy_unchanged(client):
    response = client.get(
        "/api/predictions/export",
        headers={"Origin": "http://evil.example.com"},
    )
    # Non-allowlisted origins get no CORS grant (browser will block reads).
    assert response.headers.get("access-control-allow-origin") is None


def test_preflight_allows_expected_request_headers(client):
    response = client.options(
        "/api/predict",
        headers={
            "Origin": ALLOWED_ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == ALLOWED_ORIGIN
    assert response.headers.get("access-control-allow-credentials") is None


def test_expose_headers_constant_in_app_factory():
    """The CORS configuration itself carries the exposure (config-level test)."""
    import inspect

    from backend.app import main

    source = inspect.getsource(main.create_app)
    assert "expose_headers" in source
    assert "Content-Disposition" in source
    assert "allow_credentials=False" in source
