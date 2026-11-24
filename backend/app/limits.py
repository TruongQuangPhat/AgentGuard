"""System-wide daily caps that protect the LLM budget (SPEC §6, D025, D108).

- `DAILY_USD_CAP`: the day's total `llm_calls.cost_micro_usd`. `llm_calls` rows survive a
  session reset (their foreign keys are SET NULL), so the cap cannot be reset away.
- `GLOBAL_DAILY_RUN_CAP`: agent runs started per day, counted in `daily_run_counters` with one
  conditional upsert, so concurrent requests never go over the cap and a reset (which deletes
  runs) never gives runs back.

The day follows Asia/Ho_Chi_Minh (UTC+7 all year, no daylight saving time, so a fixed offset
avoids depending on the system tz database). Neither function commits: `POST /agent/runs`
calls them in the transaction that creates the run, so a later failure rolls everything back.
"""

from datetime import UTC, date, datetime, timedelta, timezone

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.errors import AppError, ErrorCode
from app.models import LLMCall

VIETNAM_TZ = timezone(timedelta(hours=7), "Asia/Ho_Chi_Minh")

USD_CAP_MESSAGE = (
    "Hệ thống đã dùng hết ngân sách AI của hôm nay nên tạm dừng nhận lượt chạy mới. "
    "Vui lòng quay lại vào ngày mai."
)


def runs_cap_message(limit: int) -> str:
    return (
        f"Hệ thống đã đạt giới hạn {limit} lượt chạy agent của hôm nay. "
        "Vui lòng quay lại vào ngày mai."
    )


def vietnam_day(now: datetime) -> date:
    return now.astimezone(VIETNAM_TZ).date()


def vietnam_day_start(now: datetime) -> datetime:
    """Midnight of the current Vietnam day, as an aware UTC datetime."""
    local = now.astimezone(VIETNAM_TZ)
    return local.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(UTC)


async def spent_today_micro_usd(db: AsyncSession, now: datetime) -> int:
    total = await db.scalar(
        select(func.coalesce(func.sum(LLMCall.cost_micro_usd), 0)).where(
            LLMCall.created_at >= vietnam_day_start(now)
        )
    )
    return int(total or 0)


async def check_daily_usd_cap(
    db: AsyncSession, settings: Settings, now: datetime | None = None
) -> None:
    """Raise `429 DAILY_CAP_REACHED` once the day's LLM cost has reached `DAILY_USD_CAP`.

    Runs already in progress keep going (SPEC §6), so the total can end slightly above the cap.
    """
    now = now or datetime.now(UTC)
    if await spent_today_micro_usd(db, now) >= settings.daily_cap_micro_usd:
        raise AppError(ErrorCode.DAILY_CAP_REACHED, USD_CAP_MESSAGE)


_RESERVE_RUN_SQL = text("""
    INSERT INTO daily_run_counters (day, runs) VALUES (:day, 1)
    ON CONFLICT (day) DO UPDATE SET runs = daily_run_counters.runs + 1
    WHERE daily_run_counters.runs < :cap
    RETURNING runs
    """)


async def reserve_global_run(
    db: AsyncSession, settings: Settings, now: datetime | None = None
) -> int:
    """Count one more run for today and return the new count, or raise `429
    DAILY_CAP_REACHED` when `GLOBAL_DAILY_RUN_CAP` is reached. Does not commit."""
    now = now or datetime.now(UTC)
    cap = settings.global_daily_run_cap
    if cap <= 0:
        raise AppError(ErrorCode.DAILY_CAP_REACHED, runs_cap_message(cap))
    runs = await db.scalar(_RESERVE_RUN_SQL, {"day": vietnam_day(now), "cap": cap})
    if runs is None:
        raise AppError(ErrorCode.DAILY_CAP_REACHED, runs_cap_message(cap))
    return int(runs)
