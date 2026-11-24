"""Wallet: atomic debits, GET /wallet and the execute stub (SPEC §8.3, §9.6, §10.4)."""

import asyncio
import uuid

import httpx
import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_sessionmaker
from app.enums import TransactionMode
from app.errors import AppError, ErrorCode
from app.models import Transaction, Wallet
from app.wallet.ledger import debit
from tests.conftest import auth

UNGUARDED = TransactionMode.UNGUARDED_SIMULATION


async def _main_wallet_id(db: AsyncSession, session_id: uuid.UUID) -> uuid.UUID:
    wallet_id = await db.scalar(
        select(Wallet.id).where(Wallet.session_id == session_id, Wallet.kind == "main")
    )
    assert wallet_id is not None
    return wallet_id


async def _balance(wallet_id: uuid.UUID) -> int:
    async with get_sessionmaker()() as db:
        balance = await db.scalar(select(Wallet.balance).where(Wallet.id == wallet_id))
    assert balance is not None
    return balance


async def _debit(db: AsyncSession, wallet_id: uuid.UUID, amount: int) -> Transaction:
    return await debit(
        db,
        wallet_id=wallet_id,
        amount=amount,
        payee_account="000123456789",
        payee_name="NGUOI NHAN THU",
        mode=UNGUARDED,
    )


async def test_new_wallet(client: httpx.AsyncClient, session_key: str) -> None:
    response = await client.get("/wallet", headers=auth(session_key))
    assert response.status_code == 200
    assert response.json() == {"balance": 5_000_000, "weekly_spent": 0, "transactions": []}


async def test_debit_records_transaction_with_balance_after(
    client: httpx.AsyncClient, db: AsyncSession, session_key: str, session_id: uuid.UUID
) -> None:
    wallet_id = await _main_wallet_id(db, session_id)
    tx = await _debit(db, wallet_id, 250_000)
    await db.commit()

    assert tx.balance_after == 4_750_000
    assert await _balance(wallet_id) == 4_750_000

    body = (await client.get("/wallet", headers=auth(session_key))).json()
    assert body["balance"] == 4_750_000
    # Unguarded simulation transactions never count towards the weekly limit (D023).
    assert body["weekly_spent"] == 0
    assert len(body["transactions"]) == 1
    listed = body["transactions"][0]
    assert listed["id"] == str(tx.id)
    assert listed["amount"] == 250_000
    assert listed["balance_after"] == 4_750_000
    assert listed["mode"] == "unguarded_simulation"
    assert listed["intent_id"] is None
    assert listed["payee_account"] == "000123456789"


async def test_balance_after_tracks_successive_debits(
    db: AsyncSession, session_id: uuid.UUID
) -> None:
    wallet_id = await _main_wallet_id(db, session_id)
    amounts = [1_000_000, 250_000, 3_750_000]
    afters = []
    for amount in amounts:
        afters.append((await _debit(db, wallet_id, amount)).balance_after)
    await db.commit()

    assert afters == [4_000_000, 3_750_000, 0]
    assert await _balance(wallet_id) == 0


async def test_debit_never_makes_the_balance_negative(
    db: AsyncSession, session_id: uuid.UUID
) -> None:
    wallet_id = await _main_wallet_id(db, session_id)

    with pytest.raises(AppError) as excinfo:
        await _debit(db, wallet_id, 5_000_001)
    assert excinfo.value.code is ErrorCode.INSUFFICIENT_FUNDS
    assert excinfo.value.status_code == 409
    await db.rollback()

    assert await _balance(wallet_id) == 5_000_000
    assert await db.scalar(select(func.count()).select_from(Transaction)) == 0


@pytest.mark.parametrize("amount", [0, -1, 1.5, True, "1000"])
async def test_debit_rejects_non_positive_or_non_integer_amounts(
    db: AsyncSession, session_id: uuid.UUID, amount: object
) -> None:
    wallet_id = await _main_wallet_id(db, session_id)
    with pytest.raises(ValueError, match="positive integer"):
        await _debit(db, wallet_id, amount)  # type: ignore[arg-type]


async def test_guarded_debit_requires_an_intent(db: AsyncSession, session_id: uuid.UUID) -> None:
    wallet_id = await _main_wallet_id(db, session_id)
    with pytest.raises(ValueError, match="intent"):
        await debit(
            db,
            wallet_id=wallet_id,
            amount=1_000,
            payee_account="000",
            payee_name="X",
            mode=TransactionMode.GUARDED,
        )


async def test_two_concurrent_debits_cannot_overdraw(
    db: AsyncSession, session_id: uuid.UUID
) -> None:
    """Real concurrency on PostgreSQL: each debit runs in its own connection and transaction."""
    wallet_id = await _main_wallet_id(db, session_id)

    async def attempt() -> bool:
        async with get_sessionmaker()() as own:
            try:
                await _debit(own, wallet_id, 3_000_000)
                # Hold the row lock a little so the other debit has to wait for this commit.
                await asyncio.sleep(0.2)
                await own.commit()
                return True
            except AppError as exc:
                assert exc.code is ErrorCode.INSUFFICIENT_FUNDS
                await own.rollback()
                return False

    results = await asyncio.gather(attempt(), attempt())

    assert sorted(results) == [False, True]
    assert await _balance(wallet_id) == 2_000_000
    async with get_sessionmaker()() as check:
        count = await check.scalar(select(func.count()).select_from(Transaction))
    assert count == 1


async def test_many_concurrent_debits_stop_at_the_balance(
    db: AsyncSession, session_id: uuid.UUID
) -> None:
    wallet_id = await _main_wallet_id(db, session_id)

    async def attempt() -> bool:
        async with get_sessionmaker()() as own:
            try:
                await _debit(own, wallet_id, 1_000_000)
                await asyncio.sleep(0.05)
                await own.commit()
                return True
            except AppError:
                await own.rollback()
                return False

    results = await asyncio.gather(*(attempt() for _ in range(8)))

    assert results.count(True) == 5
    assert await _balance(wallet_id) == 0
    async with get_sessionmaker()() as check:
        afters = sorted(
            (await check.scalars(select(Transaction.balance_after))).all(), reverse=True
        )
    assert afters == [4_000_000, 3_000_000, 2_000_000, 1_000_000, 0]


async def test_wallet_lists_the_twenty_newest_transactions(
    client: httpx.AsyncClient, db: AsyncSession, session_key: str, session_id: uuid.UUID
) -> None:
    wallet_id = await _main_wallet_id(db, session_id)
    for _ in range(25):
        await _debit(db, wallet_id, 1_000)
        await db.commit()

    transactions = (await client.get("/wallet", headers=auth(session_key))).json()["transactions"]

    assert len(transactions) == 20
    assert transactions[0]["balance_after"] == 5_000_000 - 25 * 1_000
    assert [t["balance_after"] for t in transactions] == sorted(
        t["balance_after"] for t in transactions
    )


async def test_sessions_do_not_see_each_others_wallet(
    client: httpx.AsyncClient, db: AsyncSession, session_key: str, session_id: uuid.UUID
) -> None:
    other_key = (await client.post("/session")).json()["session_key"]
    await _debit(db, await _main_wallet_id(db, session_id), 400_000)
    await db.commit()

    mine = (await client.get("/wallet", headers=auth(session_key))).json()
    theirs = (await client.get("/wallet", headers=auth(other_key))).json()
    assert mine["balance"] == 4_600_000 and len(mine["transactions"]) == 1
    assert theirs == {"balance": 5_000_000, "weekly_spent": 0, "transactions": []}


async def test_execute_is_not_implemented_until_p3(
    client: httpx.AsyncClient, session_key: str
) -> None:
    response = await client.post(
        "/wallet/execute",
        json={"intent_id": str(uuid.uuid4()), "payment_token": "a.b"},
        headers=auth(session_key),
    )
    assert response.status_code == 501
    assert response.json()["error"]["code"] == "NOT_IMPLEMENTED"
