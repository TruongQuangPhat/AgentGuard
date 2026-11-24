"""Read-only wallet queries shared by the session API and, later, rule R2 (SPEC §9.2)."""

from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import and_, exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.enums import IntentStatus, TransactionMode
from app.models import PaymentIntent, PaymentToken, Transaction

WEEK = timedelta(days=7)


async def weekly_spent(
    db: AsyncSession,
    wallet_id: UUID,
    now: datetime,
    *,
    exclude_intent_id: UUID | None = None,
) -> int:
    """Amount counted against `max_per_week` for one wallet (D023).

    = guarded transactions of the wallet in the last 7 days
    + `allowed`/`approved` intents of the same wallet that still hold an unused, unexpired token.
    Unguarded simulation transactions never count.
    """
    spent = await db.scalar(
        select(func.coalesce(func.sum(Transaction.amount), 0)).where(
            Transaction.wallet_id == wallet_id,
            Transaction.mode == TransactionMode.GUARDED.value,
            Transaction.created_at > now - WEEK,
        )
    )

    live_token = exists().where(
        and_(
            PaymentToken.intent_id == PaymentIntent.id,
            PaymentToken.used_at.is_(None),
            PaymentToken.expires_at > now,
        )
    )
    reserved_query = select(func.coalesce(func.sum(PaymentIntent.amount), 0)).where(
        PaymentIntent.wallet_id == wallet_id,
        PaymentIntent.status.in_([IntentStatus.ALLOWED.value, IntentStatus.APPROVED.value]),
        live_token,
    )
    if exclude_intent_id is not None:
        reserved_query = reserved_query.where(PaymentIntent.id != exclude_intent_id)
    reserved = await db.scalar(reserved_query)

    return int(spent or 0) + int(reserved or 0)


async def recent_transactions(
    db: AsyncSession, wallet_id: UUID, *, limit: int = 20
) -> list[Transaction]:
    """The most recent transactions of one wallet, newest first."""
    rows = await db.scalars(
        select(Transaction)
        .where(Transaction.wallet_id == wallet_id)
        .order_by(Transaction.created_at.desc(), Transaction.id.desc())
        .limit(limit)
    )
    return list(rows)
