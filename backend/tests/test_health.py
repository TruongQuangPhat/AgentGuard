"""GET /health queries the database and reports failure (SPEC §15)."""

from collections.abc import AsyncIterator

import httpx
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.db import create_engine, get_db


async def test_health_ok(client: httpx.AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "db": "ok"}


async def test_health_reports_unreachable_database(app: FastAPI, client: httpx.AsyncClient) -> None:
    # Port 1 on localhost: connection refused immediately.
    broken_engine = create_engine(
        "postgresql+asyncpg://nobody:nothing@127.0.0.1:1/none", pooled=False
    )
    broken_sessions = async_sessionmaker(broken_engine)

    async def broken_db() -> AsyncIterator[AsyncSession]:
        async with broken_sessions() as session:
            yield session

    app.dependency_overrides[get_db] = broken_db
    try:
        response = await client.get("/health")
    finally:
        app.dependency_overrides.pop(get_db, None)
        await broken_engine.dispose()

    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "SERVICE_UNAVAILABLE"
    assert "nothing" not in response.text  # no connection details leak
