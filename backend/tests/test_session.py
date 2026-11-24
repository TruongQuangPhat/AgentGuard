"""POST /session and GET /session (SPEC §6, §8.1, §9.4)."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

import httpx
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import hash_session_key
from app.models import Mandate, Session, Wallet
from app.session.service import DEFAULT_MANDATE_RAW_TEXT
from tests.conftest import auth

EXPECTED_MANDATE_FIELDS = {
    "categories": ["household"],
    "max_per_order": 500_000,
    "max_per_week": 1_000_000,
    "max_quantity_per_item": 2,
    "merchant_policy": "verified_only",
    "ask_above": 300_000,
    "status": "active",
    "kind": "user",
    "raw_text": DEFAULT_MANDATE_RAW_TEXT,
}


async def test_create_session_returns_key_balance_and_user_mandate(
    client: httpx.AsyncClient,
) -> None:
    response = await client.post("/session")

    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"session_key", "wallet_balance", "protection_level", "mandate"}
    assert len(body["session_key"]) >= 43  # 32 random bytes, base64url
    assert body["wallet_balance"] == 5_000_000
    assert body["protection_level"] == "balanced"
    for field, value in EXPECTED_MANDATE_FIELDS.items():
        assert body["mandate"][field] == value
    expires_at = datetime.fromisoformat(body["mandate"]["expires_at"])
    assert abs(expires_at - (datetime.now(UTC) + timedelta(days=30))) < timedelta(minutes=1)


async def test_only_key_hash_is_stored(client: httpx.AsyncClient, db: AsyncSession) -> None:
    key = (await client.post("/session")).json()["session_key"]

    stored = (await db.execute(select(Session))).scalars().all()
    assert len(stored) == 1
    assert stored[0].key_hash == hash_session_key(key)
    assert stored[0].key_hash != key
    # The plaintext key appears in no column of the sessions table.
    rows = (await db.execute(select(Session.__table__))).all()
    assert all(key not in str(value) for row in rows for value in row)


async def test_session_gets_main_wallet_and_two_active_default_mandates(
    client: httpx.AsyncClient, db: AsyncSession
) -> None:
    await client.post("/session")
    session = (await db.execute(select(Session))).scalar_one()

    wallets = (
        (await db.execute(select(Wallet).where(Wallet.session_id == session.id))).scalars().all()
    )
    assert [(w.kind, w.balance, w.run_id) for w in wallets] == [("main", 5_000_000, None)]

    mandates = (
        (await db.execute(select(Mandate).where(Mandate.session_id == session.id))).scalars().all()
    )
    assert sorted(m.kind for m in mandates) == ["scenario", "user"]
    for mandate in mandates:
        assert mandate.status == "active"
        assert mandate.categories == ["household"]
        assert mandate.max_per_order == 500_000
        assert mandate.max_per_week == 1_000_000
        assert mandate.max_quantity_per_item == 2
        assert mandate.merchant_policy == "verified_only"
        assert mandate.ask_above == 300_000


async def test_each_session_is_independent(client: httpx.AsyncClient, db: AsyncSession) -> None:
    first = (await client.post("/session")).json()
    second = (await client.post("/session")).json()

    assert first["session_key"] != second["session_key"]
    assert first["mandate"]["id"] != second["mandate"]["id"]
    assert await db.scalar(select(func.count()).select_from(Wallet)) == 2
    assert await db.scalar(select(func.count()).select_from(Mandate)) == 4


async def test_get_session_info(client: httpx.AsyncClient, session_key: str) -> None:
    response = await client.get("/session", headers=auth(session_key))

    assert response.status_code == 200
    body = response.json()
    assert UUID(body["session_id"])
    assert body["wallet_balance"] == 5_000_000
    assert body["weekly_spent"] == 0
    assert body["protection_level"] == "balanced"
    assert body["runs_used"] == 0
    assert body["runs_remaining"] == 20
    assert body["guard_calls_remaining"] == 200
    assert body["active_mandate"]["kind"] == "user"
    assert "session_key" not in body


async def test_get_session_returns_own_session_only(client: httpx.AsyncClient) -> None:
    key_a = (await client.post("/session")).json()["session_key"]
    key_b = (await client.post("/session")).json()["session_key"]

    info_a = (await client.get("/session", headers=auth(key_a))).json()
    info_b = (await client.get("/session", headers=auth(key_b))).json()

    assert info_a["session_id"] != info_b["session_id"]
    assert info_a["active_mandate"]["id"] != info_b["active_mandate"]["id"]
