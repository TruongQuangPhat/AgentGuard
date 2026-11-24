"""GET /health queries the database and reports failure (SPEC §15)."""

import httpx
import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.db import create_engine
from app.routers import health as health_module


async def test_health_ok(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "db": "ok"}


def assert_unavailable(response: httpx.Response) -> None:
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "SERVICE_UNAVAILABLE"
    assert "nothing" not in response.text  # no connection details leak


async def test_health_reports_unreachable_database(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Port 1 on localhost: connection refused.
    broken_engine = create_engine(
        "postgresql+asyncpg://nobody:nothing@127.0.0.1:1/none", pooled=False
    )
    monkeypatch.setattr(
        health_module, "get_sessionmaker", lambda: async_sessionmaker(broken_engine)
    )
    try:
        assert_unavailable(await client.get("/health"))
    finally:
        await broken_engine.dispose()


async def test_health_reports_misconfigured_database(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def failing_sessionmaker() -> async_sessionmaker:  # type: ignore[type-arg]
        raise ModuleNotFoundError("No module named 'psycopg'")

    monkeypatch.setattr(health_module, "get_sessionmaker", failing_sessionmaker)
    assert_unavailable(await client.get("/health"))
