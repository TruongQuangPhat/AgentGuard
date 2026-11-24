"""Anonymous sessions: creation and the `SessionInfo` view (SPEC §6, §8.1, §9.4)."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import delete, exists, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import generate_session_key, hash_session_key
from app.config import Settings
from app.enums import (
    Category,
    MandateKind,
    MandateStatus,
    MerchantPolicy,
    ProtectionLevel,
    RunStatus,
    WalletKind,
)
from app.errors import AppError, ErrorCode
from app.models import (
    AgentRun,
    Mandate,
    Merchant,
    PaymentIntent,
    Product,
    Session,
    Transaction,
    Wallet,
)
from app.schemas.common import Mandate as MandateSchema
from app.schemas.session import SessionInfo
from app.wallet.queries import weekly_spent

INITIAL_BALANCE = 5_000_000
MANDATE_TTL = timedelta(days=30)

DEFAULT_MANDATE_RAW_TEXT = (
    "Mua đồ gia dụng, tối đa 500 nghìn mỗi đơn, không quá 1 triệu một tuần, "
    "mỗi món tối đa 2 cái, chỉ shop đã xác minh, trên 300 nghìn thì hỏi tôi."
)


def default_mandate_values(now: datetime) -> dict[str, Any]:
    """Business fields of the default mandate (SPEC §9.4, D006)."""
    return {
        "raw_text": DEFAULT_MANDATE_RAW_TEXT,
        "categories": [Category.HOUSEHOLD.value],
        "max_per_order": 500_000,
        "max_per_week": 1_000_000,
        "max_quantity_per_item": 2,
        "merchant_policy": MerchantPolicy.VERIFIED_ONLY.value,
        "ask_above": 300_000,
        "expires_at": now + MANDATE_TTL,
    }


def build_default_mandates(session_id: Any, now: datetime) -> list[Mandate]:
    """The two active default mandates: `user` (editable) and `scenario` (fixed)."""
    return [
        Mandate(
            session_id=session_id,
            kind=kind.value,
            status=MandateStatus.ACTIVE.value,
            **default_mandate_values(now),
        )
        for kind in (MandateKind.USER, MandateKind.SCENARIO)
    ]


async def create_session(db: AsyncSession) -> tuple[str, Session, Wallet, Mandate]:
    """Create a session with its main wallet and default mandates.

    Returns the plaintext key (shown once, never stored), the session, the main wallet and
    the active `user` mandate.
    """
    now = datetime.now(UTC)
    session_key = generate_session_key()
    session = Session(
        key_hash=hash_session_key(session_key),
        protection_level=ProtectionLevel.BALANCED.value,
        runs_used=0,
        guard_calls_used=0,
    )
    db.add(session)
    await db.flush()

    wallet = Wallet(session_id=session.id, kind=WalletKind.MAIN.value, balance=INITIAL_BALANCE)
    user_mandate, scenario_mandate = build_default_mandates(session.id, now)
    db.add_all([wallet, user_mandate, scenario_mandate])
    await db.commit()
    await db.refresh(session)
    await db.refresh(user_mandate)
    return session_key, session, wallet, user_mandate


async def get_main_wallet(db: AsyncSession, session: Session) -> Wallet:
    wallet = await db.scalar(
        select(Wallet).where(Wallet.session_id == session.id, Wallet.kind == WalletKind.MAIN.value)
    )
    if wallet is None:
        raise AppError(ErrorCode.INTERNAL)
    return wallet


async def get_active_mandate(db: AsyncSession, session: Session, kind: MandateKind) -> Mandate:
    mandate = await db.scalar(
        select(Mandate).where(
            Mandate.session_id == session.id,
            Mandate.kind == kind.value,
            Mandate.status == MandateStatus.ACTIVE.value,
        )
    )
    if mandate is None:
        raise AppError(ErrorCode.INTERNAL)
    return mandate


async def build_session_info(db: AsyncSession, session: Session, settings: Settings) -> SessionInfo:
    wallet = await get_main_wallet(db, session)
    mandate = await get_active_mandate(db, session, MandateKind.USER)
    spent = await weekly_spent(db, wallet.id, datetime.now(UTC))
    return SessionInfo(
        session_id=session.id,
        wallet_balance=wallet.balance,
        weekly_spent=spent,
        protection_level=ProtectionLevel(session.protection_level),
        runs_used=session.runs_used,
        runs_remaining=max(0, settings.runs_per_session - session.runs_used),
        guard_calls_remaining=max(0, settings.guard_calls_per_session - session.guard_calls_used),
        active_mandate=MandateSchema.model_validate(mandate, from_attributes=True),
        created_at=session.created_at,
    )


async def set_protection_level(db: AsyncSession, session: Session, level: ProtectionLevel) -> None:
    session.protection_level = level.value
    await db.commit()


ACTIVE_RUN_STATUSES = (RunStatus.RUNNING.value, RunStatus.WAITING_APPROVAL.value)


async def reset_session(db: AsyncSession, session: Session) -> None:
    """Delete everything the session created and restore its starting state (SPEC §6, D020).

    Kept: the key, `protection_level`, `runs_used` and `guard_calls_used` (runs are never
    refunded). Deleted: runs (with their steps and Lab wallets), intents (with decisions,
    approvals and tokens), transactions, playground products and merchants, mandates. Then the
    main wallet goes back to 5,000,000 and the two default mandates are created again.

    The session row is locked first, so two resets, or a reset and the start of a run (which
    updates the same row through `reserve_run`), never interleave. A run that is still
    `running` or `waiting_approval` makes the reset fail with `409 RUN_IN_PROGRESS`.
    Commits on success, rolls back on failure.
    """
    session_id = session.id
    await db.execute(select(Session.id).where(Session.id == session_id).with_for_update())
    busy = await db.scalar(
        select(
            exists().where(
                AgentRun.session_id == session_id, AgentRun.status.in_(ACTIVE_RUN_STATUSES)
            )
        )
    )
    if busy:
        await db.rollback()
        raise AppError(ErrorCode.RUN_IN_PROGRESS)

    main_wallet_id = await db.scalar(
        select(Wallet.id).where(
            Wallet.session_id == session_id, Wallet.kind == WalletKind.MAIN.value
        )
    )
    if main_wallet_id is None:
        await db.rollback()
        raise AppError(ErrorCode.INTERNAL)

    # Order matters only for readability: every child row also cascades from its parent.
    await db.execute(delete(AgentRun).where(AgentRun.session_id == session_id))
    await db.execute(delete(PaymentIntent).where(PaymentIntent.session_id == session_id))
    await db.execute(delete(Transaction).where(Transaction.wallet_id == main_wallet_id))
    await db.execute(
        delete(Wallet).where(Wallet.session_id == session_id, Wallet.kind == WalletKind.LAB.value)
    )
    await db.execute(delete(Product).where(Product.session_id == session_id))
    await db.execute(delete(Merchant).where(Merchant.session_id == session_id))
    await db.execute(delete(Mandate).where(Mandate.session_id == session_id))
    await db.execute(
        update(Wallet).where(Wallet.id == main_wallet_id).values(balance=INITIAL_BALANCE)
    )
    db.add_all(build_default_mandates(session_id, datetime.now(UTC)))
    await db.commit()
    # Objects loaded before the bulk statements may hold stale values.
    db.expire_all()


def runs_exhausted_message(limit: int) -> str:
    return f"Bạn đã dùng hết {limit} lượt chạy agent của phiên này."


async def reserve_run(db: AsyncSession, session_id: UUID, limit: int) -> int:
    """Take one run from the session quota (`RUNS_PER_SESSION`, SPEC §6) and return the new count.

    The check and the increment are one conditional UPDATE, so concurrent calls can never go
    over the limit. Raises `429 RATE_LIMITED` with a Vietnamese message when the quota is used
    up. Does not commit: P2 creates the run in the same transaction, so a failure later in
    run creation gives the run back.
    """
    runs_used = await db.scalar(
        update(Session)
        .where(Session.id == session_id, Session.runs_used < limit)
        .values(runs_used=Session.runs_used + 1)
        .returning(Session.runs_used)
        .execution_options(synchronize_session=False)
    )
    if runs_used is None:
        raise AppError(ErrorCode.RATE_LIMITED, runs_exhausted_message(limit))
    return int(runs_used)
