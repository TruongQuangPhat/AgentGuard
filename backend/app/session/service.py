"""Anonymous sessions: creation and the `SessionInfo` view (SPEC §6, §8.1, §9.4)."""

from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import generate_session_key, hash_session_key
from app.config import Settings
from app.enums import (
    Category,
    MandateKind,
    MandateStatus,
    MerchantPolicy,
    ProtectionLevel,
    WalletKind,
)
from app.errors import AppError, ErrorCode
from app.models import Mandate, Session, Wallet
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
