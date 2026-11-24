"""Async database engine and sessions.

Production connects to Supabase through the Supavisor pooler (SPEC §15). Session mode
(port 5432) is preferred; if transaction mode (port 6543) is used, prepared statement
caches must be disabled, which is done automatically here.
"""

from collections.abc import AsyncIterator
from uuid import uuid4

from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool

from app.config import get_database_url

SUPAVISOR_TRANSACTION_PORT = 6543

_engine: AsyncEngine | None = None
_sessionmaker: async_sessionmaker[AsyncSession] | None = None


def engine_kwargs(database_url: str, *, pooled: bool = True) -> dict[str, object]:
    kwargs: dict[str, object] = (
        {"pool_size": 5, "max_overflow": 5, "pool_pre_ping": True, "pool_recycle": 300}
        if pooled
        else {"poolclass": NullPool}
    )
    if make_url(database_url).port == SUPAVISOR_TRANSACTION_PORT:
        kwargs["connect_args"] = {
            "statement_cache_size": 0,
            "prepared_statement_name_func": lambda: f"__asyncpg_{uuid4()}__",
        }
        kwargs["execution_options"] = {"compiled_cache": None}
    return kwargs


def create_engine(database_url: str, *, pooled: bool = True) -> AsyncEngine:
    url = make_url(database_url)
    if url.port == SUPAVISOR_TRANSACTION_PORT:
        url = url.update_query_dict({"prepared_statement_cache_size": "0"})
    return create_async_engine(url, **engine_kwargs(database_url, pooled=pooled))  # type: ignore[arg-type]


def get_engine() -> AsyncEngine:
    global _engine
    if _engine is None:
        _engine = create_engine(get_database_url())
    return _engine


def get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    global _sessionmaker
    if _sessionmaker is None:
        _sessionmaker = async_sessionmaker(get_engine(), expire_on_commit=False)
    return _sessionmaker


async def dispose_engine() -> None:
    global _engine, _sessionmaker
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _sessionmaker = None


async def get_db() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one short-lived session per request."""
    async with get_sessionmaker()() as session:
        yield session
