"""The v1 contract in Swagger lists the expected operations and matches the committed contracts/openapi.json."""

import json

from fastapi import FastAPI

from app.export_openapi import CONTRACT_PATH, render_openapi

SPEC_OPERATIONS = {
    ("get", "/health"),
    ("post", "/session"),
    ("get", "/session"),
    ("patch", "/session"),
    ("post", "/session/reset"),
    ("post", "/v1/mandates/parse"),
    ("post", "/v1/mandates"),
    ("get", "/v1/mandates/active"),
    ("post", "/v1/payment-intents"),
    ("get", "/v1/payment-intents"),
    ("get", "/v1/payment-intents/{intent_id}"),
    ("post", "/v1/payment-intents/{intent_id}/approval"),
    ("get", "/wallet"),
    ("post", "/wallet/execute"),
    ("get", "/shop/search"),
    ("get", "/shop/products/{product_id}"),
    ("post", "/agent/runs"),
    ("get", "/agent/runs/{run_id}"),
    ("get", "/agent/runs/{run_id}/events"),
    ("get", "/lab/scenarios"),
    ("post", "/lab/playground/pages"),
}
PUBLIC_OPERATIONS = {("get", "/health"), ("post", "/session")}
ERROR_REF = "#/components/schemas/ErrorResponse"


def operations(spec: dict) -> dict[tuple[str, str], dict]:  # type: ignore[type-arg]
    return {(method, path): op for path, ops in spec["paths"].items() for method, op in ops.items()}


def test_all_spec_endpoints_are_documented(app: FastAPI) -> None:
    assert set(operations(app.openapi())) == SPEC_OPERATIONS


def test_bearer_security_scheme(app: FastAPI) -> None:
    spec = app.openapi()
    assert spec["components"]["securitySchemes"]["SessionKey"] == {
        "type": "http",
        "scheme": "bearer",
        "description": "The `session_key` returned once by `POST /session`.",
    }
    for key, op in operations(spec).items():
        if key in PUBLIC_OPERATIONS:
            assert "security" not in op, key
        else:
            assert op["security"] == [{"SessionKey": []}], key


def test_error_responses_use_common_format(app: FastAPI) -> None:
    spec = app.openapi()
    assert "HTTPValidationError" not in spec["components"]["schemas"]
    for key, op in operations(spec).items():
        for status, response in op["responses"].items():
            if int(status) >= 400:
                schema = response["content"]["application/json"]["schema"]
                assert schema == {"$ref": ERROR_REF}, (key, status)


def test_key_schemas_are_present(app: FastAPI) -> None:
    schemas = app.openapi()["components"]["schemas"]
    for name in ("RunEvent", "RunDetail", "PaymentIntentDecision", "SessionInfo", "ErrorCode"):
        assert name in schemas
    variants = {ref["$ref"].rsplit("/", 1)[1] for ref in schemas["RunEvent"]["oneOf"]}
    assert len(variants) == 12
    assert schemas["RunEvent"]["discriminator"]["propertyName"] == "type"


def test_no_schema_exposes_a_payment_token_except_issuing_responses(app: FastAPI) -> None:
    schemas = app.openapi()["components"]["schemas"]
    holders = {name for name, s in schemas.items() if "payment_token" in s.get("properties", {})}
    # Issued by ALLOW decisions and approvals; consumed by /wallet/execute. Never in GET or SSE.
    assert holders == {"PaymentIntentDecision", "ApprovalResult", "WalletExecuteRequest"}


def test_committed_contract_matches_backend(app: FastAPI) -> None:
    assert CONTRACT_PATH.exists(), "Run `uv run python -m app.export_openapi`"
    committed = json.loads(CONTRACT_PATH.read_text(encoding="utf-8"))
    assert committed == json.loads(
        render_openapi(app)
    ), "contracts/openapi.json is stale: run `uv run python -m app.export_openapi`"
