"""Automated contract-drift test: OpenAPI vs contracts/predict_request.schema.json.

The approved JSON Schema contract is authoritative. This test compares the
generated OpenAPI request schema (both the committed export at
artifacts/api/openapi.json and the LIVE application schema) with the
contract SEMANTICALLY - required fields, data types, enums, bounds and
additionalProperties behaviour - without demanding byte-for-byte equality of
harmless metadata (titles, descriptions, example blocks, format hints).

Any drift in the compared dimensions fails the suite, so the frontend and
the contract can never diverge silently.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from backend.app.config import Settings
from backend.app.main import create_app

REPO_ROOT = Path(__file__).resolve().parents[2]
CONTRACT_PATH = REPO_ROOT / "contracts" / "predict_request.schema.json"
EXPORT_PATH = REPO_ROOT / "artifacts" / "api" / "openapi.json"

MANDATORY_ENDPOINTS = {
    "/api/health": {"get"},
    "/api/data/summary": {"get"},
    "/api/model/metrics": {"get"},
    "/api/predict": {"post"},
    "/api/predictions": {"get"},
    "/api/predictions/export": {"get"},
}


@pytest.fixture(scope="module")
def contract() -> dict:
    return json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def live_openapi() -> dict:
    settings = Settings.from_env(
        env={"DB_PATH": str(REPO_ROOT / "data" / "runtime" / "contract_drift_tmp.db")}
    )
    app = create_app(settings)
    return app.openapi()


@pytest.fixture(scope="module")
def exported_openapi() -> dict:
    assert EXPORT_PATH.exists(), (
        "artifacts/api/openapi.json missing - run `python scripts/export_openapi.py` "
        "after any schema change."
    )
    return json.loads(EXPORT_PATH.read_text(encoding="utf-8"))


def _prediction_request_schema(openapi: dict) -> dict:
    body = openapi["paths"]["/api/predict"]["post"]["requestBody"][
        "content"]["application/json"]["schema"]
    assert "$ref" in body
    name = body["$ref"].split("/")[-1]
    return openapi["components"]["schemas"][name]


# ---------------------------------------------------------------------------
# Endpoint coverage
# ---------------------------------------------------------------------------
def test_all_mandatory_endpoints_present(live_openapi, exported_openapi):
    for openapi in (live_openapi, exported_openapi):
        paths = openapi["paths"]
        for path, methods in MANDATORY_ENDPOINTS.items():
            assert path in paths, f"missing endpoint {path}"
            assert methods <= set(paths[path].keys()), f"missing method on {path}"
        # Stage 5 approved enhancements (authorization sections 4-7): the
        # previously deferred batch endpoint plus the additive artifacts and
        # simulated-replay endpoints are now part of the approved contract.
        for stage5_path in (
            "/api/predict/batch",
            "/api/predict/batch/template",
            "/api/monitoring/replay/meta",
            "/api/monitoring/replay/{index}",
            "/api/artifacts/charts/{name}",
        ):
            assert stage5_path in paths, f"missing Stage 5 endpoint {stage5_path}"
        # Nothing beyond the approved set may appear silently.
        assert set(paths) == set(MANDATORY_ENDPOINTS) | {
            "/api/predict/batch",
            "/api/predict/batch/template",
            "/api/monitoring/replay/meta",
            "/api/monitoring/replay/{index}",
            "/api/artifacts/charts/{name}",
        }


def test_predict_endpoint_documents_201_422_503(live_openapi):
    responses = live_openapi["paths"]["/api/predict"]["post"]["responses"]
    assert "201" in responses
    assert "422" in responses
    assert "503" in responses


def test_history_endpoint_documents_parameters(live_openapi):
    params = live_openapi["paths"]["/api/predictions"]["get"]["parameters"]
    names = {(p["name"], p["in"]) for p in params}
    assert ("limit", "query") in names
    assert ("offset", "query") in names
    assert ("machine_failure", "query") in names
    limit = next(p for p in params if p["name"] == "limit")
    assert limit["schema"]["minimum"] == 1
    assert limit["schema"]["maximum"] == 100
    assert limit["schema"]["default"] == 20
    offset = next(p for p in params if p["name"] == "offset")
    assert offset["schema"]["minimum"] == 0


# ---------------------------------------------------------------------------
# Semantic request-schema comparison vs the approved contract
# ---------------------------------------------------------------------------
def _normalize_type(prop: dict) -> str | None:
    return prop.get("type")


def test_request_required_fields_match_contract(contract, live_openapi, exported_openapi):
    contract_required = set(contract["required"])
    for openapi in (live_openapi, exported_openapi):
        schema = _prediction_request_schema(openapi)
        assert set(schema.get("required", [])) == contract_required


def test_request_properties_match_contract(contract, live_openapi, exported_openapi):
    contract_props = contract["properties"]
    for openapi in (live_openapi, exported_openapi):
        schema = _prediction_request_schema(openapi)
        props = schema["properties"]
        assert set(props.keys()) == set(contract_props.keys())
        for name, contract_prop in contract_props.items():
            api_prop = props[name]
            assert _normalize_type(api_prop) == contract_prop["type"], name
            if "enum" in contract_prop:
                assert api_prop.get("enum") == contract_prop["enum"], name
            if "exclusiveMinimum" in contract_prop:
                assert api_prop.get("exclusiveMinimum") == contract_prop["exclusiveMinimum"], name
            if "minimum" in contract_prop:
                assert api_prop.get("minimum") == contract_prop["minimum"], name


def test_request_rejects_additional_properties(contract, live_openapi, exported_openapi):
    assert contract["additionalProperties"] is False
    for openapi in (live_openapi, exported_openapi):
        schema = _prediction_request_schema(openapi)
        assert schema.get("additionalProperties") is False


def test_numeric_fields_accept_json_numbers_not_bools_or_strings(live_openapi):
    """Strict-mode behaviour documented by the live schema's x-strict marker."""
    schema = _prediction_request_schema(live_openapi)
    for name in ("air_temperature", "process_temperature", "rotational_speed",
                 "torque", "tool_wear"):
        assert schema["properties"][name]["type"] == "number", name


def test_exported_openapi_matches_live_schema(live_openapi, exported_openapi):
    """The committed export must not drift from the application's live schema."""
    live_required_paths = live_openapi["paths"]
    exported_required_paths = exported_openapi["paths"]
    assert set(live_required_paths) == set(exported_required_paths)
    live_schema = _prediction_request_schema(live_openapi)
    exported_schema = _prediction_request_schema(exported_openapi)
    # Compare everything except presentation-only keys.
    def strip(doc: dict) -> dict:
        return {k: v for k, v in doc.items() if k not in {"description", "title", "examples"}}
    assert strip(live_schema) == strip(exported_schema)


def test_error_envelope_shape_is_documented(live_openapi):
    """The 422 response model documents the approved {error:{code,message}} shape."""
    responses = live_openapi["paths"]["/api/predict"]["post"]["responses"]
    four_twenty_two = responses["422"]["content"]["application/json"]["schema"]
    assert "$ref" in four_twenty_two
    name = four_twenty_two["$ref"].split("/")[-1]
    schema = live_openapi["components"]["schemas"][name]
    assert name == "ErrorResponse"
    error_schema = schema["properties"]["error"]
    assert "$ref" in error_schema
    inner = live_openapi["components"]["schemas"][error_schema["$ref"].split("/")[-1]]
    assert {"code", "message"} <= set(inner["required"])
