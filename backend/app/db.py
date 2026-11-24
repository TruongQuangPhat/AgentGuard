"""Async database engine and sessions.

Production connects to Supabase through the Supavisor session pooler (SPEC §15, port 5432).
- TLS (D083) is configured through `connect_args`, never `sslmode` in the URL, and is fully
  verified (certificate chain and hostname, i.e. verify-full) for every non-local host:
  Supabase hosts trust only Supabase's public root CA committed in `certs/prod-ca-2021.crt`;
  any other remote host is verified against the system CA store. Local Docker and CI connect
  without TLS.
- If transaction mode (port 6543) is ever used, prepared statement caches are disabled.
"""

import ssl
from collections.abc import AsyncIterator
from functools import lru_cache
from pathlib import Path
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
LOCAL_DB_HOSTS = frozenset({"localhost", "127.0.0.1", "::1", "host.docker.internal"})
CONNECT_TIMEOUT_S = 10
SUPABASE_CA_FILE = Path(__file__).resolve().parents[1] / "certs" / "prod-ca-2021.crt"
SUPABASE_HOST_SUFFIXES = (".supabase.com", ".supabase.co")

_engine: AsyncEngine | None = None
_sessionmaker: async_sessionmaker[AsyncSession] | None = None


def requires_ssl(database_url: str) -> bool:
    """TLS for every database that is not on this machine or the local Docker host."""
    host = make_url(database_url).host or "localhost"
    return host.lower() not in LOCAL_DB_HOSTS


def is_supabase_host(host: str) -> bool:
    return host.lower().endswith(SUPABASE_HOST_SUFFIXES)


@lru_cache
def supabase_ssl_context() -> ssl.SSLContext:
    """verify-full against Supabase's root CA only (not the system store)."""
    context = ssl.create_default_context(cafile=str(SUPABASE_CA_FILE))
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    return context


@lru_cache
def system_ssl_context() -> ssl.SSLContext:
    """verify-full against the system CA store, for non-Supabase remote databases."""
    context = ssl.create_default_context()
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    return context


def ssl_context_for(database_url: str) -> ssl.SSLContext | None:
    if not requires_ssl(database_url):
        return None
    host = make_url(database_url).host or ""
    return supabase_ssl_context() if is_supabase_host(host) else system_ssl_context()


def engine_kwargs(database_url: str, *, pooled: bool = True) -> dict[str, object]:
    kwargs: dict[str, object] = (
        {"pool_size": 5, "max_overflow": 5, "pool_pre_ping": True, "pool_recycle": 300}
        if pooled
        else {"poolclass": NullPool}
    )
    connect_args: dict[str, object] = {"timeout": CONNECT_TIMEOUT_S}
    ssl_context = ssl_context_for(database_url)
    if ssl_context is not None:
        connect_args["ssl"] = ssl_context
    if make_url(database_url).port == SUPAVISOR_TRANSACTION_PORT:
        connect_args["statement_cache_size"] = 0
        connect_args["prepared_statement_name_func"] = lambda: f"__asyncpg_{uuid4()}__"
        kwargs["execution_options"] = {"compiled_cache": None}
    kwargs["connect_args"] = connect_args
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
