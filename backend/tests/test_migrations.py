"""The migration matches the models (the session fixture already ran it on an empty DB)."""

from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_engine
from tests.conftest import run_alembic

SPEC_TABLES = {
    "sessions",
    "wallets",
    "merchants",
    "products",
    "mandates",
    "agent_runs",
    "agent_steps",
    "payment_intents",
    "guard_decisions",
    "approvals",
    "payment_tokens",
    "transactions",
    "llm_calls",
    "daily_run_counters",
}


def test_models_and_migration_do_not_drift() -> None:
    result = run_alembic("check")
    assert result.returncode == 0, result.stdout + result.stderr


async def test_all_spec_tables_exist(db: AsyncSession) -> None:
    async with get_engine().connect() as conn:
        tables = await conn.run_sync(lambda sync_conn: set(inspect(sync_conn).get_table_names()))
    assert SPEC_TABLES <= tables


async def test_lab_wallet_fk_to_run_is_deferred() -> None:
    async with get_engine().connect() as conn:
        fks = await conn.run_sync(lambda c: inspect(c).get_foreign_keys("wallets"))
    run_fk = next(fk for fk in fks if fk["referred_table"] == "agent_runs")
    assert run_fk["options"].get("deferrable") is True
    assert run_fk["options"].get("initially") == "DEFERRED"
