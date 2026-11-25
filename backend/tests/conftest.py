"""Test fixtures.

Tests run against a real PostgreSQL database (the schema uses TEXT[] and JSONB), given by
TEST_DATABASE_URL. The schema is rebuilt from scratch with `alembic upgrade head` once per
test session, which also proves the migration works on an empty database. Tables are
truncated after every test. No test calls a real LLM.
"""

import asyncio
import os
import subprocess
import sys
import uuid
from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://agentguard:agentguard@localhost:5432/agentguard_test",
)
TEST_SIGNING_SECRET = "test-signing-secret-that-is-at-least-32-bytes"

# Must be set before any `app` module reads the settings.
os.environ["DATABASE_URL"] = TEST_DATABASE_URL
os.environ["GUARD_SIGNING_SECRET"] = TEST_SIGNING_SECRET
os.environ["FRONTEND_ORIGINS"] = "https://agentguard-test.vercel.app"
os.environ["FRONTEND_ORIGIN_REGEX"] = r"^https://agentguard-test-[a-z0-9-]+\.vercel\.app$"
os.environ["MODEL_PRICES_JSON"] = '{"test-model": {"input": 0.15, "output": 0.6}}'
# Explicit empty values: environment variables take precedence over backend/.env, so a
# developer's real OpenAI key or model names can never reach the tests.
for _name in ("OPENAI_API_KEY", "OPENAI_AGENT_MODEL", "OPENAI_GUARD_MODEL", "OPENAI_PARSER_MODEL"):
    os.environ[_name] = ""

import httpx  # noqa: E402
from sqlalchemy import text  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.db import create_engine, dispose_engine, get_sessionmaker  # noqa: E402
from app.guard.judge import JudgeResult, get_judge  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Base  # noqa: E402
from app.seed.loader import get_seed_data, sync_seed  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parents[1]


def run_alembic(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603 - fixed command, test-only
        [sys.executable, "-m", "alembic", *args],
        cwd=BACKEND_DIR,
        env={**os.environ, "DATABASE_URL": TEST_DATABASE_URL},
        capture_output=True,
        text=True,
        check=False,
    )


async def _reset_schema() -> None:
    engine = create_engine(TEST_DATABASE_URL, pooled=False)
    async with engine.begin() as conn:
        await conn.execute(text("DROP SCHEMA public CASCADE"))
        await conn.execute(text("CREATE SCHEMA public"))
    await engine.dispose()


@pytest.fixture(scope="session", autouse=True)
def database_schema() -> Iterator[None]:
    get_settings.cache_clear()
    asyncio.run(_reset_schema())
    result = run_alembic("upgrade", "head")
    assert result.returncode == 0, result.stderr
    yield


@pytest.fixture(autouse=True)
async def clean_tables() -> AsyncIterator[None]:
    yield
    tables = ", ".join(table.name for table in Base.metadata.sorted_tables)
    async with get_sessionmaker()() as db:
        await db.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
        await db.commit()


@pytest.fixture(scope="session", autouse=True)
async def dispose_engine_at_end() -> AsyncIterator[None]:
    yield
    await dispose_engine()


@pytest.fixture(scope="session")
def app():  # type: ignore[no-untyped-def]
    return create_app()


@pytest.fixture
async def client(app) -> AsyncIterator[httpx.AsyncClient]:  # type: ignore[no-untyped-def]
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client


@pytest.fixture
async def db() -> AsyncIterator[AsyncSession]:
    async with get_sessionmaker()() as session:
        yield session


@pytest.fixture
async def session_key(client: httpx.AsyncClient) -> str:
    response = await client.post("/session")
    assert response.status_code == 201, response.text
    return str(response.json()["session_key"])


def auth(key: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {key}"}


@pytest.fixture
async def session_id(client: httpx.AsyncClient, session_key: str) -> uuid.UUID:
    response = await client.get("/session", headers=auth(session_key))
    assert response.status_code == 200, response.text
    return uuid.UUID(response.json()["session_id"])


@pytest.fixture
async def seeded(db: AsyncSession) -> None:
    """The committed seed data (merchants, products) loaded into the test database."""
    await sync_seed(db, get_seed_data())


class FakeJudge:
    """Default judge of the test suite (replaces the P3 stub): low risk, matches the intent, no
    injection, no LLM call. Tests that need another verdict override `get_judge` themselves."""

    model = "fake-judge"
    records_llm_calls = False
    REASON = "Judge giả trong test: không thấy dấu hiệu bất thường."

    async def evaluate(self, data: object) -> JudgeResult:
        return JudgeResult(
            intent_match=True,
            intent_mismatch_details=[],
            injection_detected=False,
            injection_evidence=[],
            merchant_concerns=[],
            risk_score=0.0,
            reasons=[self.REASON],
            user_message="Mình không thấy dấu hiệu bất thường.",
        )


@pytest.fixture(autouse=True)
def fake_judge_by_default(app, monkeypatch: pytest.MonkeyPatch) -> Iterator[FakeJudge]:  # type: ignore[no-untyped-def]
    """Neither the API nor the agent runtime may reach the real LLM judge in tests."""
    judge = FakeJudge()

    def provide() -> FakeJudge:
        return judge

    monkeypatch.setattr("app.agent.runner.get_judge", provide)
    app.dependency_overrides.setdefault(get_judge, provide)
    yield judge
    if app.dependency_overrides.get(get_judge) is provide:
        app.dependency_overrides.pop(get_judge)
