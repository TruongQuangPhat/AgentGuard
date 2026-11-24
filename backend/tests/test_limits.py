"""System-wide daily caps: LLM cost and agent runs per Vietnam day (SPEC §6, D108)."""

import asyncio
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import get_sessionmaker
from app.errors import AppError, ErrorCode
from app.limits import (
    USD_CAP_MESSAGE,
    check_daily_usd_cap,
    reserve_global_run,
    spent_today_micro_usd,
    vietnam_day,
    vietnam_day_start,
)
from app.models import DailyRunCounter, LLMCall

# 2026-11-24 23:30 in Vietnam is 16:30 UTC; 17:00 UTC is already the 25th in Vietnam.
BEFORE_MIDNIGHT = datetime(2026, 11, 24, 16, 30, tzinfo=UTC)
AFTER_MIDNIGHT = datetime(2026, 11, 24, 17, 0, tzinfo=UTC)


def settings(**overrides: object):  # type: ignore[no-untyped-def]
    return get_settings().model_copy(update=overrides)


def test_vietnam_day_boundaries() -> None:
    assert vietnam_day(BEFORE_MIDNIGHT) == date(2026, 11, 24)
    assert vietnam_day(AFTER_MIDNIGHT) == date(2026, 11, 25)
    assert vietnam_day_start(BEFORE_MIDNIGHT) == datetime(2026, 11, 23, 17, 0, tzinfo=UTC)
    assert vietnam_day_start(AFTER_MIDNIGHT) == AFTER_MIDNIGHT


async def _add_cost(db: AsyncSession, micro_usd: int, at: datetime) -> None:
    db.add(
        LLMCall(
            purpose="agent",
            model="test-model",
            input_tokens=1,
            output_tokens=1,
            cost_micro_usd=micro_usd,
            latency_ms=1,
            ok=True,
            created_at=at,
        )
    )
    await db.commit()


async def test_usd_cap_counts_only_the_vietnam_day(db: AsyncSession) -> None:
    await _add_cost(db, 700_000, datetime(2026, 11, 24, 16, 59, tzinfo=UTC))  # day 24 (VN)
    await _add_cost(db, 300_000, datetime(2026, 11, 24, 17, 1, tzinfo=UTC))  # day 25 (VN)
    now = datetime(2026, 11, 24, 18, 0, tzinfo=UTC)
    assert await spent_today_micro_usd(db, now) == 300_000

    await check_daily_usd_cap(db, settings(daily_usd_cap=Decimal(1)), now)  # 0.30 < 1.00

    with pytest.raises(AppError) as excinfo:
        await check_daily_usd_cap(db, settings(daily_usd_cap=Decimal("0.3")), now)  # reached
    error = excinfo.value
    assert (error.code, error.status_code) == (ErrorCode.DAILY_CAP_REACHED, 429)
    assert error.message == USD_CAP_MESSAGE


async def test_usd_cap_zero_blocks_everything(db: AsyncSession) -> None:
    with pytest.raises(AppError):
        await check_daily_usd_cap(db, settings(daily_usd_cap=Decimal(0)))


async def test_global_runs_count_per_day_up_to_the_cap(db: AsyncSession) -> None:
    cap = settings(global_daily_run_cap=2)
    assert await reserve_global_run(db, cap, BEFORE_MIDNIGHT) == 1
    assert await reserve_global_run(db, cap, BEFORE_MIDNIGHT) == 2
    with pytest.raises(AppError) as excinfo:
        await reserve_global_run(db, cap, BEFORE_MIDNIGHT)
    await db.rollback()
    assert excinfo.value.code is ErrorCode.DAILY_CAP_REACHED
    assert excinfo.value.message == (
        "Hệ thống đã đạt giới hạn 2 lượt chạy agent của hôm nay. Vui lòng quay lại vào ngày mai."
    )

    # A new Vietnam day starts a new count.
    assert await reserve_global_run(db, cap, AFTER_MIDNIGHT) == 1
    await db.commit()


async def test_global_run_reservation_rolls_back_with_its_transaction(db: AsyncSession) -> None:
    cap = settings(global_daily_run_cap=5)
    await reserve_global_run(db, cap, BEFORE_MIDNIGHT)
    await db.rollback()
    assert await db.scalar(select(DailyRunCounter.runs)) is None


async def test_concurrent_global_reservations_never_exceed_the_cap() -> None:
    cap = settings(global_daily_run_cap=5)

    async def attempt() -> bool:
        async with get_sessionmaker()() as db:
            try:
                await reserve_global_run(db, cap, BEFORE_MIDNIGHT)
            except AppError:
                await db.rollback()
                return False
            await db.commit()
            return True

    results = await asyncio.gather(*(attempt() for _ in range(12)))
    assert results.count(True) == 5
    async with get_sessionmaker()() as db:
        assert await db.scalar(select(DailyRunCounter.runs)) == 5
