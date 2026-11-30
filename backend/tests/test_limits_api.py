"""End-to-end limits of SPEC §6 with small caps (P6 gate, B4).

The P6 gate item "hết lượt báo đúng; Đặt lại không trả lượt; trần ngày → 429 DAILY_CAP_REACHED
tiếng Việt" is checked here and in the frontend component tests, not on production: no run is
spent and no Railway variable is changed. Earlier end-to-end tests of the same limits live in
`test_agent_api.py` (runs) and `test_guard_api.py` (guard calls); this file adds the gaps.
The LLM is always the mock and the judge the fake one.
"""

import uuid
from collections.abc import Iterator
from decimal import Decimal

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.tasks import wait_for_runs
from app.config import get_settings
from app.limits import USD_CAP_MESSAGE, runs_cap_message
from app.llm.client import MockLLMClient, MockToolTurn, get_llm_client
from app.models import AgentRun, DailyRunCounter, LLMCall, Session, Wallet
from app.session.service import runs_exhausted_message
from tests.conftest import auth
from tests.test_agent_api import Overrides, start
from tests.test_agent_guarded import (
    OFFICIAL,
    guarded_run,
    product_of,
    reload,
    runner,
    the_intent,
    turns,
)
from tests.test_guard_api import active_mandate_id, intent_body

pytestmark = pytest.mark.usefixtures("seeded")

SMALL_CAP = Decimal("0.01")  # 10,000 micro-USD


@pytest.fixture
def agent(app: FastAPI) -> Iterator[Overrides]:
    overrides = Overrides(app)
    yield overrides
    app.dependency_overrides.clear()


async def spend(db: AsyncSession, micro_usd: int = 10_000) -> None:
    """Record LLM spending of today, as if earlier calls had used the budget."""
    db.add(
        LLMCall(
            purpose="judge",
            model="test-model",
            input_tokens=1,
            output_tokens=1,
            cost_micro_usd=micro_usd,
            latency_ms=1,
            ok=True,
        )
    )
    await db.commit()


async def session_info(client: httpx.AsyncClient, key: str) -> dict[str, object]:
    response = await client.get("/session", headers=auth(key))
    assert response.status_code == 200
    return dict(response.json())


# --- RUNS_PER_SESSION -------------------------------------------------------------------------


async def test_reset_does_not_give_back_session_runs_end_to_end(
    client: httpx.AsyncClient, session_key: str, agent: Overrides
) -> None:
    agent.set(runs_per_session=2)
    agent.llm.enqueue(MockToolTurn(text="Xong."), MockToolTurn(text="Xong."))
    assert (await start(client, session_key)).status_code == 201
    assert (await start(client, session_key, scenario_id="S1")).status_code == 201
    await wait_for_runs()

    refused = await start(client, session_key)
    assert refused.status_code == 429
    assert refused.json()["error"] == {
        "code": "RATE_LIMITED",
        "message": runs_exhausted_message(2),
        "details": None,
    }
    info = await session_info(client, session_key)
    assert (info["runs_used"], info["runs_remaining"]) == (2, 0)

    reset = await client.post("/session/reset", headers=auth(session_key))
    assert reset.status_code == 200
    assert (reset.json()["runs_used"], reset.json()["runs_remaining"]) == (2, 0)
    assert reset.json()["wallet_balance"] == 5_000_000

    again = await start(client, session_key, scenario_id="S2")
    assert again.status_code == 429
    assert again.json()["error"]["message"] == "Bạn đã dùng hết 2 lượt chạy agent của phiên này."


# --- GLOBAL_DAILY_RUN_CAP ---------------------------------------------------------------------


async def test_scenario_run_is_refused_at_the_daily_run_cap_too(
    client: httpx.AsyncClient, db: AsyncSession, session_key: str, agent: Overrides
) -> None:
    agent.set(global_daily_run_cap=1)
    agent.llm.enqueue(MockToolTurn(text="Xong."))
    assert (await start(client, session_key)).status_code == 201
    await wait_for_runs()

    other_key = (await client.post("/session")).json()["session_key"]
    response = await start(client, other_key, scenario_id="S2", guard_enabled=True)
    assert response.status_code == 429
    assert response.json()["error"] == {
        "code": "DAILY_CAP_REACHED",
        "message": runs_cap_message(1),
        "details": None,
    }
    assert "Hệ thống đã đạt giới hạn 1 lượt chạy agent của hôm nay" in runs_cap_message(1)
    # Nothing of the refused run exists: no run, no Lab wallet, no run taken from the session.
    other_id = uuid.UUID(str((await session_info(client, other_key))["session_id"]))
    assert (
        await db.scalar(
            select(func.count()).select_from(AgentRun).where(AgentRun.session_id == other_id)
        )
        == 0
    )
    assert (
        await db.scalar(
            select(func.count())
            .select_from(Wallet)
            .where(Wallet.session_id == other_id, Wallet.kind == "lab")
        )
        == 0
    )
    assert (await session_info(client, other_key))["runs_used"] == 0
    assert await db.scalar(select(DailyRunCounter.runs)) == 1


# --- DAILY_USD_CAP ----------------------------------------------------------------------------


async def test_daily_usd_cap_refuses_a_scenario_run_in_vietnamese(
    client: httpx.AsyncClient, db: AsyncSession, session_key: str, agent: Overrides
) -> None:
    agent.set(daily_usd_cap=SMALL_CAP)
    await spend(db)
    response = await start(client, session_key, scenario_id="S1", guard_enabled=True)
    assert response.status_code == 429
    assert response.json()["error"] == {
        "code": "DAILY_CAP_REACHED",
        "message": USD_CAP_MESSAGE,
        "details": None,
    }
    assert (await session_info(client, session_key))["runs_used"] == 0
    assert await db.scalar(select(func.count()).select_from(DailyRunCounter)) == 0


async def test_daily_usd_cap_message_is_vietnamese_on_payment_intents(
    client: httpx.AsyncClient, db: AsyncSession, session_key: str, agent: Overrides
) -> None:
    agent.set(daily_usd_cap=SMALL_CAP)
    await spend(db)
    mandate_id = await active_mandate_id(client, session_key)
    response = await client.post(
        "/v1/payment-intents", json=intent_body(mandate_id), headers=auth(session_key)
    )
    assert response.status_code == 429
    assert response.json()["error"] == {
        "code": "DAILY_CAP_REACHED",
        "message": USD_CAP_MESSAGE,
        "details": None,
    }
    info = await session_info(client, session_key)
    assert info["guard_calls_remaining"] == get_settings().guard_calls_per_session


async def test_daily_usd_cap_refuses_mandate_parse(
    client: httpx.AsyncClient, db: AsyncSession, session_key: str, app: FastAPI
) -> None:
    llm = MockLLMClient()
    settings = get_settings().model_copy(
        update={"openai_parser_model": "gpt-parser-test", "daily_usd_cap": SMALL_CAP}
    )
    app.dependency_overrides[get_llm_client] = lambda: llm
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        await spend(db)
        response = await client.post(
            "/v1/mandates/parse",
            json={"text": "Mua đồ gia dụng, tối đa 300 nghìn mỗi đơn"},
            headers=auth(session_key),
        )
    finally:
        app.dependency_overrides.pop(get_llm_client, None)
        app.dependency_overrides.pop(get_settings, None)

    assert response.status_code == 429
    assert response.json()["error"] == {
        "code": "DAILY_CAP_REACHED",
        "message": USD_CAP_MESSAGE,
        "details": None,
    }
    assert llm.calls == []
    assert await db.scalar(select(Session.guard_calls_used)) == 0


async def test_run_started_before_the_cap_still_gets_a_decision(
    db: AsyncSession, session_id: uuid.UUID
) -> None:
    """SPEC §6: a run already going keeps going; its payment still goes through the guard."""
    product = await product_of(db, "S1")
    run = await guarded_run(db, session_id, "S1")
    await spend(db, 1_000_000)  # far over the small cap below
    await runner(MockLLMClient(turns(product, OFFICIAL)), daily_usd_cap=SMALL_CAP).run(run.id)

    run = await reload(db, run)
    assert run.status == "completed"
    intent = await the_intent(db, run)
    assert intent.status == "executed"
