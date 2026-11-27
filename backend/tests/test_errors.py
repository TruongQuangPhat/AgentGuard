"""Common error format (SPEC §8.0), including FastAPI's own validation errors."""

from collections.abc import Iterator

import httpx
import pytest
from fastapi import APIRouter, FastAPI

from app.errors import DEFAULT_MESSAGES, HTTP_STATUS, AppError, ErrorCode
from app.main import create_app
from tests.conftest import auth


def assert_error(response: httpx.Response, status: int, code: str) -> dict[str, object]:
    assert response.status_code == status, response.text
    body = response.json()
    assert set(body) == {"error"}
    assert set(body["error"]) == {"code", "message", "details"}
    assert body["error"]["code"] == code
    assert body["error"]["message"]
    return body["error"]


def test_every_error_code_has_status_and_vietnamese_message() -> None:
    for code in ErrorCode:
        assert code in HTTP_STATUS
        message = DEFAULT_MESSAGES[code]
        # Vietnamese messages contain at least one non-ASCII letter.
        assert any(ord(ch) > 127 for ch in message), code


async def test_invalid_body_returns_validation_error(
    client: httpx.AsyncClient, session_key: str
) -> None:
    response = await client.patch(
        "/session", headers=auth(session_key), json={"protection_level": "paranoid"}
    )
    error = assert_error(response, 422, "VALIDATION_ERROR")
    assert error["message"] == DEFAULT_MESSAGES[ErrorCode.VALIDATION_ERROR]
    assert error["details"] == {"fields": [{"field": "body.protection_level", "type": "enum"}]}


async def test_validation_error_does_not_echo_input(
    client: httpx.AsyncClient, session_key: str
) -> None:
    secret_looking = "sk-should-never-be-echoed-1234567890"
    response = await client.patch(
        "/session", headers=auth(session_key), json={"protection_level": secret_looking}
    )
    assert_error(response, 422, "VALIDATION_ERROR")
    assert secret_looking not in response.text


async def test_malformed_json_returns_validation_error(
    client: httpx.AsyncClient, session_key: str
) -> None:
    response = await client.patch(
        "/session",
        headers={**auth(session_key), "Content-Type": "application/json"},
        content=b"{not json",
    )
    assert_error(response, 422, "VALIDATION_ERROR")


async def test_money_must_be_a_strict_integer(client: httpx.AsyncClient, session_key: str) -> None:
    payload = {
        "raw_text": "x",
        "categories": ["household"],
        "max_per_order": "500000",  # string, not integer
        "max_per_week": 1_000_000.0,  # float, not integer
        "max_quantity_per_item": 1,
        "merchant_policy": "any",
        "ask_above": 100_000,
        "expires_at": "2099-01-01T00:00:00Z",
    }
    response = await client.post("/v1/mandates", headers=auth(session_key), json=payload)
    error = assert_error(response, 422, "VALIDATION_ERROR")
    fields = {f["field"] for f in error["details"]["fields"]}  # type: ignore[index]
    assert {"body.max_per_order", "body.max_per_week"} <= fields


async def test_unknown_route_returns_not_found(client: httpx.AsyncClient) -> None:
    assert_error(await client.get("/does-not-exist"), 404, "NOT_FOUND")


async def test_wrong_method_returns_method_not_allowed(client: httpx.AsyncClient) -> None:
    assert_error(await client.delete("/health"), 405, "METHOD_NOT_ALLOWED")


async def test_not_implemented_error_format(app_with_failing_routes: FastAPI) -> None:
    # No endpoint returns 501 any more (D078); the code stays in the contract's enum.
    transport = httpx.ASGITransport(app=app_with_failing_routes)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/not-implemented")

    error = assert_error(response, 501, "NOT_IMPLEMENTED")
    assert error["message"] == DEFAULT_MESSAGES[ErrorCode.NOT_IMPLEMENTED]


@pytest.fixture
def app_with_failing_routes() -> Iterator[FastAPI]:
    app = create_app()
    router = APIRouter()

    @router.get("/boom")
    async def boom() -> None:
        raise RuntimeError("secret internals: /etc/passwd")

    @router.get("/app-error")
    async def app_error() -> None:
        raise AppError(ErrorCode.INVALID_STATE, details={"intent_status": "executed"})

    @router.get("/not-implemented")
    async def not_implemented_route() -> None:
        raise AppError(ErrorCode.NOT_IMPLEMENTED)

    app.include_router(router)
    yield app


async def test_unexpected_exception_returns_internal_without_stack_trace(
    app_with_failing_routes: FastAPI,
) -> None:
    transport = httpx.ASGITransport(app=app_with_failing_routes, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get(
            "/boom", headers={"Origin": "https://agentguard-test.vercel.app"}
        )

    assert_error(response, 500, "INTERNAL")
    assert "secret internals" not in response.text
    assert "Traceback" not in response.text
    # CORS headers are present even on 500, so the browser can read the error.
    assert response.headers["access-control-allow-origin"] == "https://agentguard-test.vercel.app"


async def test_app_error_keeps_details(app_with_failing_routes: FastAPI) -> None:
    transport = httpx.ASGITransport(app=app_with_failing_routes)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.get("/app-error")

    error = assert_error(response, 409, "INVALID_STATE")
    assert error["details"] == {"intent_status": "executed"}
