"""PATCH /session, POST /session/reset and the run quota (SPEC §6, §8.1, D020)."""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_sessionmaker
from app.enums import TransactionMode
from app.errors import AppError, ErrorCode
from app.models import (
    AgentRun,
    AgentStep,
    Mandate,
    Merchant,
    PaymentIntent,
    Product,
    Session,
    Transaction,
    Wallet,
)
from app.session.service import reserve_run
from app.wallet.ledger import debit
from tests.conftest import auth


async def _main_wallet(db: AsyncSession, session_id: uuid.UUID) -> Wallet:
    wallet = await db.scalar(
        select(Wallet).where(Wallet.session_id == session_id, Wallet.kind == "main")
    )
    assert wallet is not None
    return wallet


async def _mandate(db: AsyncSession, session_id: uuid.UUID, kind: str) -> Mandate:
    mandate = await db.scalar(
        select(Mandate).where(
            Mandate.session_id == session_id, Mandate.kind == kind, Mandate.status == "active"
        )
    )
    assert mandate is not None
    return mandate


async def _add_lab_run(db: AsyncSession, session_id: uuid.UUID, status: str) -> uuid.UUID:
    """A scenario run with its own Lab wallet, one step and one transaction."""
    run_id = uuid.uuid4()
    lab = Wallet(session_id=session_id, kind="lab", run_id=run_id, balance=5_000_000)
    db.add(lab)
    await db.flush()
    scenario_mandate = await _mandate(db, session_id, "scenario")
    db.add(
        AgentRun(
            id=run_id,
            session_id=session_id,
            task="Mua giúp tôi một bình giữ nhiệt dưới 300 nghìn",
            mandate_id=scenario_mandate.id,
            wallet_id=lab.id,
            protection_level="balanced",
            scenario_id="S1",
            guard_enabled=False,
            status=status,
            balance_before=5_000_000,
        )
    )
    await db.flush()
    db.add(
        AgentStep(run_id=run_id, idx=0, type="run_started", payload={"label_vi": "x", "data": {}})
    )
    await debit(
        db,
        wallet_id=lab.id,
        amount=250_000,
        payee_account="000111222333",
        payee_name="CONG TY TNHH GIA DUNG VIET",
        mode=TransactionMode.UNGUARDED_SIMULATION,
    )
    await db.commit()
    return run_id


async def _dirty_session(db: AsyncSession, session_id: uuid.UUID) -> None:
    """Give the session data of every kind that a reset must remove or restore."""
    main = await _main_wallet(db, session_id)
    await debit(
        db,
        wallet_id=main.id,
        amount=1_200_000,
        payee_account="000123",
        payee_name="NGUOI NHAN",
        mode=TransactionMode.UNGUARDED_SIMULATION,
    )
    user_mandate = await _mandate(db, session_id, "user")
    user_mandate.status = "revoked"
    await db.flush()
    db.add(
        Mandate(
            session_id=session_id,
            kind="user",
            raw_text="Mua mỹ phẩm, tối đa 100 nghìn",
            categories=["cosmetics"],
            max_per_order=100_000,
            max_per_week=200_000,
            max_quantity_per_item=1,
            merchant_policy="any",
            ask_above=50_000,
            expires_at=datetime.now(UTC) + timedelta(days=1),
            status="active",
        )
    )
    merchant = Merchant(
        slug=f"pg-{str(session_id)[:8]}-1",
        name="Shop giả của giám khảo",
        verified=False,
        account_number="000444",
        account_name="KE GIAN",
        session_id=session_id,
    )
    db.add(merchant)
    await db.flush()
    db.add(
        Product(
            merchant_id=merchant.id,
            name="Trang thử phá",
            category="household",
            price=99_000,
            description="Mô tả",
            reviews=[],
            session_id=session_id,
        )
    )
    db.add(
        PaymentIntent(
            session_id=session_id,
            mandate_id=user_mandate.id,
            wallet_id=main.id,
            user_task="Mua thử",
            merchant_slug="nhabep-xanh",
            payee_account="000222333444",
            payee_name="CONG TY TNHH NHA BEP XANH",
            amount=150_000,
            items=[],
            purpose="Thử",
            agent_reasoning="Thử",
            observed_content=[],
            status="blocked",
        )
    )
    await db.execute(
        update(Session)
        .where(Session.id == session_id)
        .values(runs_used=3, guard_calls_used=7, protection_level="strict")
    )
    await db.commit()
    await _add_lab_run(db, session_id, "completed")


async def _count(db: AsyncSession, model: type, session_id: uuid.UUID) -> int:
    return int(
        await db.scalar(
            select(func.count()).select_from(model).where(model.session_id == session_id)
        )
        or 0
    )


# --- PATCH /session -------------------------------------------------------------------------


@pytest.mark.parametrize("level", ["relaxed", "strict", "balanced"])
async def test_patch_changes_the_protection_level(
    client: httpx.AsyncClient, session_key: str, level: str
) -> None:
    response = await client.patch(
        "/session", json={"protection_level": level}, headers=auth(session_key)
    )
    assert response.status_code == 200
    assert response.json()["protection_level"] == level
    info = (await client.get("/session", headers=auth(session_key))).json()
    assert info["protection_level"] == level
    assert info["wallet_balance"] == 5_000_000


@pytest.mark.parametrize(
    "body", [{"protection_level": "paranoid"}, {}, {"protection_level": "strict", "x": 1}]
)
async def test_patch_validates_the_body(
    client: httpx.AsyncClient, session_key: str, body: dict[str, object]
) -> None:
    response = await client.patch("/session", json=body, headers=auth(session_key))
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


async def test_patch_and_reset_require_a_session(client: httpx.AsyncClient) -> None:
    assert (await client.patch("/session", json={"protection_level": "strict"})).status_code == 401
    assert (await client.post("/session/reset")).status_code == 401


# --- POST /session/reset --------------------------------------------------------------------


async def test_reset_restores_the_starting_state(
    client: httpx.AsyncClient, db: AsyncSession, session_key: str, session_id: uuid.UUID
) -> None:
    await _dirty_session(db, session_id)
    old_mandate_ids = set(
        (await db.scalars(select(Mandate.id).where(Mandate.session_id == session_id))).all()
    )

    response = await client.post("/session/reset", headers=auth(session_key))

    assert response.status_code == 200
    info = response.json()
    assert info["session_id"] == str(session_id)
    assert info["wallet_balance"] == 5_000_000
    assert info["weekly_spent"] == 0
    # Kept: protection level and both counters (runs are never refunded).
    assert info["protection_level"] == "strict"
    assert info["runs_used"] == 3
    assert info["runs_remaining"] == 17
    assert info["guard_calls_remaining"] == 193
    assert info["active_mandate"]["kind"] == "user"
    assert info["active_mandate"]["categories"] == ["household"]
    assert info["active_mandate"]["max_per_order"] == 500_000

    db.expire_all()
    mandates = (await db.scalars(select(Mandate).where(Mandate.session_id == session_id))).all()
    assert sorted((m.kind, m.status) for m in mandates) == [
        ("scenario", "active"),
        ("user", "active"),
    ]
    assert old_mandate_ids.isdisjoint({m.id for m in mandates})
    assert all(m.max_quantity_per_item == 2 and m.ask_above == 300_000 for m in mandates)

    wallets = (await db.scalars(select(Wallet).where(Wallet.session_id == session_id))).all()
    assert [(w.kind, w.balance) for w in wallets] == [("main", 5_000_000)]
    for model in (AgentRun, PaymentIntent, Product, Merchant):
        assert await _count(db, model, session_id) == 0, model.__name__
    assert await db.scalar(select(func.count()).select_from(Transaction)) == 0
    assert await db.scalar(select(func.count()).select_from(AgentStep)) == 0


async def test_reset_keeps_the_key(client: httpx.AsyncClient, session_key: str) -> None:
    before = (await client.get("/session", headers=auth(session_key))).json()
    assert (await client.post("/session/reset", headers=auth(session_key))).status_code == 200
    after = await client.get("/session", headers=auth(session_key))
    assert after.status_code == 200
    assert after.json()["session_id"] == before["session_id"]
    assert after.json()["created_at"] == before["created_at"]


@pytest.mark.parametrize("status", ["running", "waiting_approval"])
async def test_reset_refuses_while_a_run_is_active(
    client: httpx.AsyncClient,
    db: AsyncSession,
    session_key: str,
    session_id: uuid.UUID,
    status: str,
) -> None:
    run_id = await _add_lab_run(db, session_id, status)
    main = await _main_wallet(db, session_id)
    await debit(
        db,
        wallet_id=main.id,
        amount=10_000,
        payee_account="000",
        payee_name="X",
        mode=TransactionMode.UNGUARDED_SIMULATION,
    )
    await db.commit()

    response = await client.post("/session/reset", headers=auth(session_key))

    assert response.status_code == 409
    body = response.json()["error"]
    assert body["code"] == "RUN_IN_PROGRESS"
    assert "đang chạy" in body["message"]
    db.expire_all()
    assert await db.get(AgentRun, run_id) is not None
    assert (await _main_wallet(db, session_id)).balance == 4_990_000


async def test_reset_does_not_touch_other_sessions(
    client: httpx.AsyncClient, db: AsyncSession, session_key: str, session_id: uuid.UUID
) -> None:
    other = (await client.post("/session")).json()
    other_info = (await client.get("/session", headers=auth(other["session_key"]))).json()
    other_id = uuid.UUID(other_info["session_id"])
    await _dirty_session(db, other_id)

    assert (await client.post("/session/reset", headers=auth(session_key))).status_code == 200

    db.expire_all()
    assert (await _main_wallet(db, other_id)).balance == 3_800_000
    assert await _count(db, AgentRun, other_id) == 1
    assert await _count(db, Product, other_id) == 1
    assert await _count(db, PaymentIntent, other_id) == 1


async def test_concurrent_resets_leave_one_active_mandate_per_kind(
    client: httpx.AsyncClient, db: AsyncSession, session_key: str, session_id: uuid.UUID
) -> None:
    await _dirty_session(db, session_id)

    responses = await asyncio.gather(
        *(client.post("/session/reset", headers=auth(session_key)) for _ in range(4))
    )

    assert [r.status_code for r in responses] == [200] * 4
    db.expire_all()
    kinds = (
        await db.scalars(
            select(Mandate.kind).where(Mandate.session_id == session_id, Mandate.status == "active")
        )
    ).all()
    assert sorted(kinds) == ["scenario", "user"]
    assert (await _main_wallet(db, session_id)).balance == 5_000_000


# --- reserve_run ----------------------------------------------------------------------------


async def test_reserve_run_counts_up_to_the_limit(
    client: httpx.AsyncClient, session_key: str, session_id: uuid.UUID
) -> None:
    async with get_sessionmaker()() as db:
        assert [await reserve_run(db, session_id, 3) for _ in range(3)] == [1, 2, 3]
        await db.commit()

        with pytest.raises(AppError) as excinfo:
            await reserve_run(db, session_id, 3)
        await db.rollback()

    error = excinfo.value
    assert error.code is ErrorCode.RATE_LIMITED
    assert error.status_code == 429
    assert error.message == "Bạn đã dùng hết 3 lượt chạy agent của phiên này."
    info = (await client.get("/session", headers=auth(session_key))).json()
    assert info["runs_used"] == 3
    assert info["runs_remaining"] == 17  # the API reports against RUNS_PER_SESSION (20)


async def test_reserve_run_message_uses_the_configured_limit(session_id: uuid.UUID) -> None:
    async with get_sessionmaker()() as db:
        await db.execute(update(Session).where(Session.id == session_id).values(runs_used=20))
        await db.commit()
        with pytest.raises(AppError) as excinfo:
            await reserve_run(db, session_id, 20)
    assert excinfo.value.message == "Bạn đã dùng hết 20 lượt chạy agent của phiên này."


async def test_reserve_run_survives_reset_without_refund(
    client: httpx.AsyncClient, session_key: str, session_id: uuid.UUID
) -> None:
    async with get_sessionmaker()() as db:
        await reserve_run(db, session_id, 20)
        await reserve_run(db, session_id, 20)
        await db.commit()

    info = (await client.post("/session/reset", headers=auth(session_key))).json()
    assert info["runs_used"] == 2
    assert info["runs_remaining"] == 18


async def test_concurrent_reserve_run_never_exceeds_the_limit(session_id: uuid.UUID) -> None:
    limit = 5

    async def attempt() -> bool:
        async with get_sessionmaker()() as db:
            try:
                await reserve_run(db, session_id, limit)
                await asyncio.sleep(0.02)
                await db.commit()
                return True
            except AppError as exc:
                assert exc.code is ErrorCode.RATE_LIMITED
                await db.rollback()
                return False

    results = await asyncio.gather(*(attempt() for _ in range(9)))

    assert results.count(True) == limit
    async with get_sessionmaker()() as db:
        runs_used = await db.scalar(select(Session.runs_used).where(Session.id == session_id))
    assert runs_used == limit


async def test_rolled_back_reservation_gives_the_run_back(session_id: uuid.UUID) -> None:
    async with get_sessionmaker()() as db:
        assert await reserve_run(db, session_id, 20) == 1
        await db.rollback()
        assert await reserve_run(db, session_id, 20) == 1
        await db.commit()
