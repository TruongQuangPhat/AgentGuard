"""Bearer authentication is required or not, as expected, for every route."""

import uuid

import httpx
import pytest
from fastapi import FastAPI

from tests.conftest import auth

PUBLIC = {("GET", "/health"), ("POST", "/session"), ("GET", "/docs"), ("GET", "/openapi.json")}


def protected_routes(app: FastAPI) -> list[tuple[str, str]]:
    """Every documented operation except the public ones (the OpenAPI spec lists all routes)."""
    routes = [
        (method.upper(), path.replace("{", "").replace("}", ""))
        for path, ops in app.openapi()["paths"].items()
        for method in ops
        if (method.upper(), path) not in PUBLIC
    ]
    return sorted(routes)


def concrete_path(path: str) -> str:
    """Replace path parameter names (already stripped of braces) with a UUID."""
    for name in ("intent_id", "run_id", "product_id"):
        path = path.replace(name, str(uuid.uuid4()))
    return path


def test_every_non_public_route_is_protected(app: FastAPI) -> None:
    # 20 operations of the v1 contract minus POST /session, plus nothing else.
    assert len(protected_routes(app)) == 19


@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Authorization": "Bearer "},
        {"Authorization": "Bearer not-a-real-session-key"},
        {"Authorization": "Basic dXNlcjpwYXNz"},
        {"Authorization": "Bearer " + "x" * 1000},
    ],
    ids=["missing", "empty", "unknown", "wrong-scheme", "oversized"],
)
async def test_protected_routes_reject_bad_credentials(
    app: FastAPI, client: httpx.AsyncClient, headers: dict[str, str]
) -> None:
    for method, path in protected_routes(app):
        response = await client.request(method, concrete_path(path), headers=headers, json={})
        assert response.status_code == 401, (method, path, response.text)
        error = response.json()["error"]
        assert error["code"] == "UNAUTHORIZED"
        assert "Phiên" in error["message"]


async def test_public_endpoints_need_no_key(client: httpx.AsyncClient) -> None:
    assert (await client.get("/health")).status_code == 200
    assert (await client.post("/session")).status_code == 201
    assert (await client.get("/openapi.json")).status_code == 200
    assert (await client.get("/docs")).status_code == 200


async def test_valid_key_passes_auth(
    app: FastAPI, client: httpx.AsyncClient, session_key: str
) -> None:
    """With a valid key every protected route gets past auth: implemented routes answer
    200/422 (the empty body is invalid) or 404 (random resource ID), stubs answer 501, all
    with the common error format."""
    for method, path in protected_routes(app):
        response = await client.request(
            method, concrete_path(path), headers=auth(session_key), json={}
        )
        assert response.status_code in (200, 404, 422, 501), (method, path, response.status_code)
        if response.status_code != 200:
            assert response.json()["error"]["code"] in (
                "NOT_FOUND",
                "VALIDATION_ERROR",
                "NOT_IMPLEMENTED",
            )


async def test_event_stream_of_an_unknown_run_is_a_json_404(
    client: httpx.AsyncClient, session_key: str
) -> None:
    response = await client.get(f"/agent/runs/{uuid.uuid4()}/events", headers=auth(session_key))
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


async def test_lowercase_bearer_scheme_is_accepted(
    client: httpx.AsyncClient, session_key: str
) -> None:
    response = await client.get("/session", headers={"Authorization": f"bearer {session_key}"})
    assert response.status_code == 200
