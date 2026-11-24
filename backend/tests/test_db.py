"""Database connection options (SPEC §15, D083)."""

import ssl

import pytest

from app.config import normalize_database_url
from app.db import SUPABASE_CA_FILE, engine_kwargs, requires_ssl

SUPABASE_SESSION = (
    "postgresql+asyncpg://user:pw@aws-1-ap-southeast-1.pooler.supabase.com:5432/postgres"
)
SUPABASE_TRANSACTION = (
    "postgresql+asyncpg://user:pw@aws-1-ap-southeast-1.pooler.supabase.com:6543/postgres"
)


@pytest.mark.parametrize(
    "url",
    [
        "postgresql+asyncpg://agentguard:agentguard@localhost:5432/agentguard",
        "postgresql+asyncpg://agentguard:agentguard@127.0.0.1:5432/agentguard",
        "postgresql+asyncpg://agentguard:agentguard@host.docker.internal:5432/agentguard",
    ],
)
def test_local_databases_do_not_use_tls(url: str) -> None:
    assert not requires_ssl(url)
    assert "ssl" not in engine_kwargs(url)["connect_args"]  # type: ignore[operator]


def _assert_verify_full(context: object) -> ssl.SSLContext:
    assert isinstance(context, ssl.SSLContext)
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname is True
    assert context.minimum_version >= ssl.TLSVersion.TLSv1_2
    return context


def _ca_common_names(context: ssl.SSLContext) -> set[str]:
    return {
        value
        for cert in context.get_ca_certs()
        for rdn in cert["subject"]
        for key, value in rdn
        if key == "commonName"
    }


def test_supabase_uses_verify_full_with_only_the_supabase_ca() -> None:
    kwargs = engine_kwargs(SUPABASE_SESSION)
    context = _assert_verify_full(kwargs["connect_args"]["ssl"])  # type: ignore[index]
    assert _ca_common_names(context) == {"Supabase Root 2021 CA"}
    assert "statement_cache_size" not in kwargs["connect_args"]  # type: ignore[operator]
    assert kwargs["pool_size"] == 5


def test_other_remote_hosts_use_verify_full_with_system_cas() -> None:
    url = "postgresql+asyncpg://u:p@db.example.com:5432/app"
    context = _assert_verify_full(engine_kwargs(url)["connect_args"]["ssl"])  # type: ignore[index]
    assert context is not engine_kwargs(SUPABASE_SESSION)["connect_args"]["ssl"]  # type: ignore[index]


def test_supabase_ca_file_is_the_public_root_ca() -> None:
    assert SUPABASE_CA_FILE.is_file()
    pem = SUPABASE_CA_FILE.read_text(encoding="ascii")
    assert pem.count("BEGIN CERTIFICATE") == 1
    assert "PRIVATE KEY" not in pem


def test_transaction_pooler_disables_statement_caches() -> None:
    kwargs = engine_kwargs(SUPABASE_TRANSACTION, pooled=False)
    connect_args = kwargs["connect_args"]
    _assert_verify_full(connect_args["ssl"])  # type: ignore[index]
    assert connect_args["statement_cache_size"] == 0  # type: ignore[index]
    assert kwargs["execution_options"] == {"compiled_cache": None}


def test_every_connection_has_a_timeout() -> None:
    assert engine_kwargs(SUPABASE_SESSION)["connect_args"]["timeout"] == 10  # type: ignore[index]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (
            "postgresql://u:p%40ss@aws-1-ap-southeast-1.pooler.supabase.com:5432/postgres",
            "postgresql+asyncpg://u:p%40ss@aws-1-ap-southeast-1.pooler.supabase.com:5432/postgres",
        ),
        (
            "postgres://u:p@db.example:5432/postgres",
            "postgresql+asyncpg://u:p@db.example:5432/postgres",
        ),
        (
            "postgresql+asyncpg://u:p@db.example:5432/postgres?sslmode=require",
            "postgresql+asyncpg://u:p@db.example:5432/postgres",
        ),
        (
            " postgresql+asyncpg://agentguard:agentguard@localhost:5432/agentguard ",
            "postgresql+asyncpg://agentguard:agentguard@localhost:5432/agentguard",
        ),
    ],
    ids=["supabase-plain", "postgres-scheme", "drop-sslmode", "already-asyncpg"],
)
def test_database_url_is_normalized_to_asyncpg(raw: str, expected: str) -> None:
    assert normalize_database_url(raw) == expected


@pytest.mark.parametrize(
    "raw",
    ["postgresql+psycopg://u:secretpw@db.example/postgres", "mysql://u:secretpw@db/x", "nonsense"],
)
def test_unsupported_database_url_is_rejected_without_leaking_it(raw: str) -> None:
    with pytest.raises(ValueError) as excinfo:
        normalize_database_url(raw)
    assert "secretpw" not in str(excinfo.value)
