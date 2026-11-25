"""Real-LLM tests (L3, `@pytest.mark.llm`). Never collected by default (`testpaths = tests`)
and never run in CI. Run manually against a disposable local database:

    DATABASE_URL=postgresql+asyncpg://.../agentguard_p2llm OPENAI_AGENT_MODEL=... \\
    MODEL_PRICES_JSON=... uv run pytest tests_llm -m llm -s

The OpenAI key is read by `app/llm/client.py` from the environment or backend/.env.
"""

import os
from collections.abc import AsyncIterator

import pytest

from app.config import get_settings
from app.db import dispose_engine


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if "llm" not in item.keywords:
            raise pytest.UsageError(f"{item.nodeid}: tests_llm/ only holds @pytest.mark.llm tests")


@pytest.fixture(scope="session", autouse=True)
def guard_environment() -> None:
    url = os.environ.get("DATABASE_URL", "")
    if not url or "supabase" in url or "localhost" not in url:
        pytest.exit("Set DATABASE_URL to a local, disposable database (never production)")
    get_settings.cache_clear()
    if not get_settings().openai_agent_model:
        pytest.exit("Set OPENAI_AGENT_MODEL and MODEL_PRICES_JSON")


@pytest.fixture(scope="session", autouse=True)
async def dispose_engine_at_end() -> AsyncIterator[None]:
    yield
    await dispose_engine()
