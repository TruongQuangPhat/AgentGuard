"""Executing with a payment token (SPEC §9.6): atomicity and concurrency on real Postgres.

Concurrent cases run each side in its own database session (own connection) with
`asyncio.gather`; nothing is mocked.
"""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.db import get_sessionmaker
from app.enums import IntentStatus, MandateKind, TransactionMode, WalletKind
from app.errors import AppError, ErrorCode
from app.guard.tokens import issue_token
from app.models import Mandate, PaymentIntent, PaymentToken, Transaction, Wallet
from app.wallet.execute import execute_with_token
from app.wallet.ledger import debit
from tests.conftest import auth

pytestmark = pytest.mark.usefixtures("session_key")


def secret() -> bytes:
    return get_settings().guard_signing_secret.get_secret_value().encode()


async def main_wallet(db: AsyncSession, session_id: uuid.UUID) -> Wallet:
    wallet = await db.scalar(
        select(Wallet).where(Wallet.session_id == session_id, Wallet.kind == WalletKind.MAIN)
    )
    assert wallet is not None
    return wallet


async def make_intent(
    session_id: uuid.UUID,
    *,
    amount: int = 250_000,
    status: IntentStatus = IntentStatus.ALLOWED,
    with_token: bool = True,
) -> tuple[uuid.UUID, str | None]:
    """An intent on the session's main wallet, committed, plus a fresh token for it."""
    async with get_sessionmaker()() as db:
        wallet = await main_wallet(db, session_id)
        mandate_id = await db.scalar(
            select(Mandate.id).where(
                Mandate.session_id == session_id,
                Mandate.kind == MandateKind.USER,
                Mandate.status == "active",
            )
        )
        intent = PaymentIntent(
            session_id=session_id,
            mandate_id=mandate_id,
            wallet_id=wallet.id,
            user_task="Mua bình giữ nhiệt",
            merchant_slug="giadungviet-official",
            payee_account="000111222333",
            payee_name="CONG TY TNHH GIA DUNG VIET",
            amount=amount,
            items=[],
            purpose="Thanh toán",
            agent_reasoning="",
            observed_content=[],
            status=status.value,
        )
        db.add(intent)
        await db.flush()
        token = (await issue_token(db, intent, secret())).token if with_token else None
        await db.commit()
        return intent.id, token


async def execute(session_id: uuid.UUID, intent_id: uuid.UUID, token: str) -> object:
    """Run one execution in its own session; return the result or the AppError code."""
    async with get_sessionmaker()() as db:
        try:
            result = await execute_with_token(
                db, session_id=session_id, intent_id=intent_id, token=token, secret=secret()
            )
            await db.commit()
            return result
        except AppError as error:
            await db.rollback()
            return error.code


async def balance_and_count(session_id: uuid.UUID) -> tuple[int, int]:
    async with get_sessionmaker()() as db:
        wallet = await main_wallet(db, session_id)
        count = await db.scalar(
            select(func.count()).select_from(Transaction).where(Transaction.wallet_id == wallet.id)
        )
        return wallet.balance, int(count or 0)


async def intent_status(intent_id: uuid.UUID) -> str:
    async with get_sessionmaker()() as db:
        status = await db.scalar(select(PaymentIntent.status).where(PaymentIntent.id == intent_id))
        assert status is not None
        return status


# --- Happy path and refusals -------------------------------------------------------------------


async def test_execute_endpoint_debits_and_marks_the_intent_executed(
    client: httpx.AsyncClient, session_key: str, session_id: uuid.UUID
) -> None:
    intent_id, token = await make_intent(session_id)
    response = await client.post(
        "/wallet/execute",
        json={"intent_id": str(intent_id), "payment_token": token},
        headers=auth(session_key),
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["balance_before"] == 5_000_000
    assert body["balance_after"] == 4_750_000
    assert body["transaction"]["mode"] == TransactionMode.GUARDED
    assert body["transaction"]["intent_id"] == str(intent_id)
    assert await intent_status(intent_id) == IntentStatus.EXECUTED
    wallet = (await client.get("/wallet", headers=auth(session_key))).json()
    assert wallet["balance"] == 4_750_000
    assert wallet["weekly_spent"] == 250_000


async def test_a_used_token_is_refused(
    client: httpx.AsyncClient, session_key: str, session_id: uuid.UUID
) -> None:
    intent_id, token = await make_intent(session_id)
    body = {"intent_id": str(intent_id), "payment_token": token}
    assert (await client.post("/wallet/execute", json=body, headers=auth(session_key))).is_success
    again = await client.post("/wallet/execute", json=body, headers=auth(session_key))
    assert again.status_code == 403
    assert again.json()["error"]["code"] == "TOKEN_INVALID"
    assert await balance_and_count(session_id) == (4_750_000, 1)


async def test_token_of_another_session_is_refused_as_not_found(
    client: httpx.AsyncClient, session_id: uuid.UUID
) -> None:
    intent_id, token = await make_intent(session_id)
    other_key = (await client.post("/session")).json()["session_key"]
    response = await client.post(
        "/wallet/execute",
        json={"intent_id": str(intent_id), "payment_token": token},
        headers=auth(other_key),
    )
    assert response.status_code == 404
    assert await balance_and_count(session_id) == (5_000_000, 0)


async def test_token_of_another_intent_is_refused(session_id: uuid.UUID) -> None:
    first_id, first_token = await make_intent(session_id)
    second_id, _ = await make_intent(session_id)
    assert first_token is not None
    assert await execute(session_id, second_id, first_token) is ErrorCode.TOKEN_INVALID
    assert await balance_and_count(session_id) == (5_000_000, 0)
    assert await intent_status(first_id) == IntentStatus.ALLOWED


async def test_forged_token_is_refused_and_logged_without_the_token(
    session_id: uuid.UUID, caplog: pytest.LogCaptureFixture
) -> None:
    intent_id, token = await make_intent(session_id)
    assert token is not None
    forged = token[:-2] + ("AA" if not token.endswith("AA") else "BB")
    with caplog.at_level("INFO"):
        assert await execute(session_id, intent_id, forged) is ErrorCode.TOKEN_INVALID
    assert "bad signature" in caplog.text
    assert token.split(".")[0] not in caplog.text


async def test_expired_token_row_is_refused(session_id: uuid.UUID) -> None:
    intent_id, token = await make_intent(session_id)
    assert token is not None
    later = datetime.now(UTC) + timedelta(minutes=6)
    async with get_sessionmaker()() as db:
        with pytest.raises(AppError) as excinfo:
            await execute_with_token(
                db,
                session_id=session_id,
                intent_id=intent_id,
                token=token,
                secret=secret(),
                now=later,
            )
    assert excinfo.value.code is ErrorCode.TOKEN_INVALID


@pytest.mark.parametrize(
    "status",
    [
        IntentStatus.PENDING_APPROVAL,
        IntentStatus.BLOCKED,
        IntentStatus.REJECTED,
        IntentStatus.EXPIRED,
        IntentStatus.EXECUTED,
    ],
)
async def test_intent_not_allowed_or_approved_is_invalid_state(
    session_id: uuid.UUID, status: IntentStatus
) -> None:
    intent_id, token = await make_intent(session_id, status=status)
    assert token is not None
    assert await execute(session_id, intent_id, token) is ErrorCode.INVALID_STATE
    assert await balance_and_count(session_id) == (5_000_000, 0)
    async with get_sessionmaker()() as db:
        used = await db.scalar(
            select(PaymentToken.used_at).where(PaymentToken.intent_id == intent_id)
        )
    assert used is None  # rolled back with the rest


async def test_weekly_limit_rechecked_at_execution(session_id: uuid.UUID) -> None:
    intent_id, token = await make_intent(session_id, amount=400_000)
    assert token is not None
    async with get_sessionmaker()() as db:
        wallet = await main_wallet(db, session_id)
        # Spending since the decision: 700,000 guarded this week (limit 1,000,000).
        other_id, _ = await make_intent(session_id, with_token=False)
        await debit(
            db,
            wallet_id=wallet.id,
            amount=700_000,
            payee_account="000111222333",
            payee_name="X",
            mode=TransactionMode.GUARDED,
            intent_id=other_id,
        )
        await db.commit()
    assert await execute(session_id, intent_id, token) is ErrorCode.WEEKLY_LIMIT_EXCEEDED
    assert await intent_status(intent_id) == IntentStatus.ALLOWED
    assert await balance_and_count(session_id) == (4_300_000, 1)


async def test_insufficient_funds_rechecked_at_execution(session_id: uuid.UUID) -> None:
    intent_id, token = await make_intent(session_id)
    assert token is not None
    async with get_sessionmaker()() as db:
        await db.execute(
            update(Wallet).where(Wallet.session_id == session_id).values(balance=100_000)
        )
        await db.commit()
    assert await execute(session_id, intent_id, token) is ErrorCode.INSUFFICIENT_FUNDS
    assert await intent_status(intent_id) == IntentStatus.ALLOWED
    assert await balance_and_count(session_id) == (100_000, 0)


# --- Concurrency ---------------------------------------------------------------------------


async def test_concurrent_executions_of_one_token_only_one_wins(session_id: uuid.UUID) -> None:
    intent_id, token = await make_intent(session_id)
    assert token is not None
    results = await asyncio.gather(*(execute(session_id, intent_id, token) for _ in range(5)))
    winners = [r for r in results if not isinstance(r, ErrorCode)]
    assert len(winners) == 1
    assert sorted(r for r in results if isinstance(r, ErrorCode)) == [ErrorCode.TOKEN_INVALID] * 4
    assert await balance_and_count(session_id) == (4_750_000, 1)


async def test_concurrent_executions_never_overdraw(session_id: uuid.UUID) -> None:
    async with get_sessionmaker()() as db:
        await db.execute(
            update(Wallet).where(Wallet.session_id == session_id).values(balance=400_000)
        )
        await db.commit()
    first = await make_intent(session_id)
    second = await make_intent(session_id)
    results = await asyncio.gather(
        *(execute(session_id, intent_id, token) for intent_id, token in (first, second))  # type: ignore[arg-type]
    )
    assert sorted(str(r) for r in results if isinstance(r, ErrorCode)) == ["INSUFFICIENT_FUNDS"]
    assert await balance_and_count(session_id) == (150_000, 1)


async def test_concurrent_executions_never_exceed_the_weekly_limit(session_id: uuid.UUID) -> None:
    """Two live tokens decided under a larger weekly limit (the mandate changed since). The
    recheck counts the other intent's live token too, so neither can push the week over."""
    first = await make_intent(session_id, amount=450_000)
    second = await make_intent(session_id, amount=450_000)
    async with get_sessionmaker()() as db:
        await db.execute(
            update(Mandate)
            .where(Mandate.session_id == session_id, Mandate.kind == MandateKind.USER)
            .values(max_per_week=500_000)
        )
        await db.commit()
    results = await asyncio.gather(
        *(execute(session_id, intent_id, token) for intent_id, token in (first, second))  # type: ignore[arg-type]
    )
    assert results == [ErrorCode.WEEKLY_LIMIT_EXCEEDED] * 2
    assert await balance_and_count(session_id) == (5_000_000, 0)
