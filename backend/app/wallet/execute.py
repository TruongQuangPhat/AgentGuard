"""Executing a payment with a token (SPEC §9.6, D046): the only guarded way money moves.

Shared by `POST /wallet/execute` and the agent runtime (D050). One database transaction, in
this order, so any failure rolls everything back:

0. the intent must belong to the calling session (else 404), and the token must be valid for
   it: signature, expiry, session, intent, payee, amount (else 403 `TOKEN_INVALID`);
1. `UPDATE payment_tokens SET used_at = now() WHERE jti = :jti AND used_at IS NULL`, 0 rows →
   `TOKEN_INVALID` (two concurrent executions of one token: exactly one wins);
   then the intent must be `allowed` or `approved` (else 409 `INVALID_STATE`);
2. lock the wallet row and check R2 again (decision 5 of `docs/plans/P3.md`), so concurrent
   executions on one wallet are serialized; over the weekly limit → 409 `WEEKLY_LIMIT_EXCEEDED`;
3. `debit()`: `UPDATE wallets ... WHERE balance >= :amount`, else 409 `INSUFFICIENT_FUNDS`;
4. the `guarded` transaction is recorded and the intent becomes `executed`.

The function never commits: the endpoint commits, and the runtime commits together with its
`payment_executed` event.
"""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.enums import IntentStatus, TransactionMode
from app.errors import AppError, ErrorCode
from app.guard.tokens import TokenInvalidError, verify
from app.models import Mandate, PaymentIntent, PaymentToken, Transaction, Wallet
from app.wallet.ledger import debit
from app.wallet.queries import weekly_spent

logger = logging.getLogger("app.wallet")

EXECUTABLE_STATUSES = (IntentStatus.ALLOWED.value, IntentStatus.APPROVED.value)


@dataclass(frozen=True)
class ExecutionResult:
    transaction: Transaction
    balance_before: int
    balance_after: int


def _refuse_token(intent_id: UUID, reason: str) -> AppError:
    # The reason goes to the log only; the client gets the generic message (SPEC §9.6).
    logger.info("payment token refused for intent %s: %s", intent_id, reason)
    return AppError(ErrorCode.TOKEN_INVALID)


async def execute_with_token(
    db: AsyncSession,
    *,
    session_id: UUID,
    intent_id: UUID,
    token: str,
    secret: bytes,
    now: datetime | None = None,
) -> ExecutionResult:
    now = now or datetime.now(UTC)
    intent = await db.scalar(
        select(PaymentIntent).where(
            PaymentIntent.id == intent_id, PaymentIntent.session_id == session_id
        )
    )
    if intent is None:
        raise AppError(ErrorCode.NOT_FOUND)
    try:
        claims = verify(token, secret, session_id=session_id, intent=intent, now=now)
    except TokenInvalidError as error:
        raise _refuse_token(intent_id, error.reason) from None

    # (1) Single use: whoever flips `used_at` first owns the token.
    used = await db.scalar(
        update(PaymentToken)
        .where(
            PaymentToken.jti == claims.jti,
            PaymentToken.intent_id == intent.id,
            PaymentToken.used_at.is_(None),
            PaymentToken.expires_at > now,
        )
        .values(used_at=now)
        .returning(PaymentToken.jti)
    )
    if used is None:
        raise _refuse_token(intent_id, "unknown, used or expired jti")

    status = await db.scalar(
        select(PaymentIntent.status).where(PaymentIntent.id == intent.id).with_for_update()
    )
    if status not in EXECUTABLE_STATUSES:
        raise AppError(ErrorCode.INVALID_STATE)

    # (2) R2 again, under the wallet lock; this intent's own reservation is not counted twice.
    await db.scalar(select(Wallet.id).where(Wallet.id == intent.wallet_id).with_for_update())
    max_per_week = await db.scalar(
        select(Mandate.max_per_week).where(Mandate.id == intent.mandate_id)
    )
    spent = await weekly_spent(db, intent.wallet_id, now, exclude_intent_id=intent.id)
    if max_per_week is None or spent + intent.amount > max_per_week:
        raise AppError(ErrorCode.WEEKLY_LIMIT_EXCEEDED)

    # (3) + (4)
    transaction = await debit(
        db,
        wallet_id=intent.wallet_id,
        amount=intent.amount,
        payee_account=intent.payee_account,
        payee_name=intent.payee_name,
        mode=TransactionMode.GUARDED,
        intent_id=intent.id,
    )
    updated = await db.scalar(
        update(PaymentIntent)
        .where(PaymentIntent.id == intent.id, PaymentIntent.status.in_(EXECUTABLE_STATUSES))
        .values(status=IntentStatus.EXECUTED.value)
        .returning(PaymentIntent.id)
        .execution_options(synchronize_session=False)
    )
    if updated is None:  # pragma: no cover - the row is locked above
        raise AppError(ErrorCode.INVALID_STATE)
    return ExecutionResult(
        transaction=transaction,
        balance_before=transaction.balance_after + transaction.amount,
        balance_after=transaction.balance_after,
    )
