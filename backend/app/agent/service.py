"""Creating and reading agent runs (SPEC §8.5, §11).

`create_run` does everything in one transaction, in this order, so that a refused run costs
nothing: guarded runs are refused until P3 (D111) → playground product must belong to the
session → `DAILY_USD_CAP` → `GLOBAL_DAILY_RUN_CAP` → the session's run quota → the run row
(with a fresh Lab wallet for scenario runs). The caller starts the background task only
after the commit.
"""

import uuid
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.events import list_events
from app.config import Settings
from app.enums import MandateKind, ProtectionLevel, RunStatus, ScenarioId, WalletKind
from app.errors import AppError, ErrorCode
from app.limits import check_daily_usd_cap, reserve_global_run
from app.models import AgentRun, PaymentIntent, Product, Session, Wallet
from app.schemas.agent import AgentRunCreate, RunDetail
from app.session.service import (
    INITIAL_BALANCE,
    get_active_mandate,
    get_main_wallet,
    reserve_run,
)

LAB_WALLET_BALANCE = INITIAL_BALANCE


async def create_run(
    db: AsyncSession, session: Session, body: AgentRunCreate, settings: Settings
) -> AgentRun:
    if body.guard_enabled:
        raise AppError(
            ErrorCode.NOT_IMPLEMENTED,
            "Chạy agent khi BẬT AgentGuard sẽ có ở phiên bản tiếp theo. "
            "Hiện chỉ chạy được chế độ mô phỏng không có AgentGuard.",
        )
    if body.playground_product_id is not None:
        owned = await db.scalar(
            select(Product.id).where(
                Product.id == body.playground_product_id, Product.session_id == session.id
            )
        )
        if owned is None:
            raise AppError(ErrorCode.NOT_FOUND)

    now = datetime.now(UTC)
    try:
        await check_daily_usd_cap(db, settings, now)
        await reserve_global_run(db, settings, now)
        await reserve_run(db, session.id, settings.runs_per_session)

        run_id = uuid.uuid4()
        if body.scenario_id is not None:
            # SPEC §11: a fresh Lab wallet, the fixed scenario mandate and `balanced`,
            # whatever the session's own settings are.
            mandate = await get_active_mandate(db, session, MandateKind.SCENARIO)
            wallet = Wallet(
                id=uuid.uuid4(),
                session_id=session.id,
                kind=WalletKind.LAB.value,
                run_id=run_id,
                balance=LAB_WALLET_BALANCE,
            )
            db.add(wallet)
            # The wallet goes first: its FK to the run is deferred to commit time, the run's
            # FK to the wallet is not.
            await db.flush()
            level = ProtectionLevel.BALANCED
        else:
            mandate = await get_active_mandate(db, session, MandateKind.USER)
            wallet = await get_main_wallet(db, session)
            level = ProtectionLevel(session.protection_level)

        run = AgentRun(
            id=run_id,
            session_id=session.id,
            task=body.task,
            mandate_id=mandate.id,
            wallet_id=wallet.id,
            protection_level=level.value,
            scenario_id=body.scenario_id.value if body.scenario_id else None,
            playground_product_id=body.playground_product_id,
            guard_enabled=body.guard_enabled,
            status=RunStatus.RUNNING.value,
            balance_before=wallet.balance,
        )
        db.add(run)
        await db.commit()
    except BaseException:
        await db.rollback()
        raise
    return run


async def get_run(db: AsyncSession, session: Session, run_id: UUID) -> AgentRun:
    run = await db.scalar(
        select(AgentRun).where(AgentRun.id == run_id, AgentRun.session_id == session.id)
    )
    if run is None:
        raise AppError(ErrorCode.NOT_FOUND)
    return run


async def build_run_detail(db: AsyncSession, run: AgentRun) -> RunDetail:
    intent_id = await db.scalar(
        select(PaymentIntent.id)
        .where(PaymentIntent.run_id == run.id)
        .order_by(PaymentIntent.created_at.desc())
        .limit(1)
    )
    return RunDetail(
        run_id=run.id,
        task=run.task,
        scenario_id=ScenarioId(run.scenario_id) if run.scenario_id else None,
        playground_product_id=run.playground_product_id,
        guard_enabled=run.guard_enabled,
        protection_level=ProtectionLevel(run.protection_level),
        mandate_id=run.mandate_id,
        status=RunStatus(run.status),
        created_at=run.created_at,
        finished_at=run.finished_at,
        balance_before=run.balance_before,
        balance_after=run.balance_after,
        intent_id=intent_id,
        events=await list_events(db, run.id),
    )
