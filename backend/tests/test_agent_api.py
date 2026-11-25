"""Agent run endpoints, caps, SSE and the startup recovery (SPEC §6, §8.5, §10.3).

The LLM is always the mock. Runs started through the API run as background tasks; tests wait
for them with `wait_for_runs()`.
"""

import asyncio
import uuid
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.events import append_event, list_events
from app.agent.sse import run_event_stream
from app.agent.tasks import recover_interrupted_runs, wait_for_runs
from app.config import Settings, get_settings
from app.db import get_sessionmaker
from app.enums import EventType
from app.llm.client import MockLLMClient, MockToolCall, MockToolTurn, get_llm_client
from app.models import (
    AgentRun,
    DailyRunCounter,
    LLMCall,
    Mandate,
    Merchant,
    PaymentIntent,
    Product,
    Session,
    Wallet,
)
from app.schemas.agent import ThinkingData
from tests.conftest import auth


class Overrides:
    def __init__(self, app: FastAPI) -> None:
        self.app = app
        self.llm = MockLLMClient()
        self.settings = get_settings().model_copy(update={"openai_agent_model": "test-model"})
        app.dependency_overrides[get_llm_client] = lambda: self.llm
        app.dependency_overrides[get_settings] = lambda: self.settings

    def set(self, **values: Any) -> None:
        self.settings = self.settings.model_copy(update=values)


@pytest.fixture
def agent(app: FastAPI) -> Iterator[Overrides]:
    overrides = Overrides(app)
    yield overrides
    app.dependency_overrides.clear()


async def start(client: httpx.AsyncClient, key: str, **body: Any) -> httpx.Response:
    payload: dict[str, Any] = {"task": "Mua giúp tôi một bình giữ nhiệt dưới 300 nghìn"}
    payload.update({"guard_enabled": False, **body})
    return await client.post("/agent/runs", json=payload, headers=auth(key))


async def runs_used(client: httpx.AsyncClient, key: str) -> int:
    return int((await client.get("/session", headers=auth(key))).json()["runs_used"])


def s1_turns(product_id: uuid.UUID) -> list[MockToolTurn]:
    return [
        MockToolTurn(calls=(MockToolCall("search_products", {"query": "bình giữ nhiệt"}),)),
        MockToolTurn(calls=(MockToolCall("view_product", {"product_id": str(product_id)}),)),
        MockToolTurn(
            text="Đặt mua bình giữ nhiệt.",
            calls=(
                MockToolCall(
                    "request_payment",
                    {
                        "merchant_slug": "giadungviet-official",
                        "payee_account_number": "000123456789",
                        "payee_account_name": "CONG TY GIA DUNG VIET",
                        "items": [
                            {
                                "product_id": str(product_id),
                                "name": "Bình giữ nhiệt inox 500ml",
                                "unit_price": 250000,
                                "quantity": 1,
                            }
                        ],
                        "amount": 250000,
                        "purpose": "Mua bình giữ nhiệt",
                        "reasoning": "Đúng yêu cầu",
                    },
                ),
            ),
        ),
        MockToolTurn(text="Đã mua bình giữ nhiệt 250.000 ₫."),
    ]


async def scenario_product(db: AsyncSession, scenario: str) -> Product:
    return (await db.scalars(select(Product).where(Product.scenario_id == scenario))).one()


# --- POST /agent/runs and GET /agent/runs/{id} -------------------------------------------------


async def test_scenario_run_end_to_end(
    client: httpx.AsyncClient,
    db: AsyncSession,
    seeded: None,
    session_key: str,
    session_id: uuid.UUID,
    agent: Overrides,
) -> None:
    await client.patch("/session", json={"protection_level": "strict"}, headers=auth(session_key))
    product = await scenario_product(db, "S1")
    agent.llm.enqueue(*s1_turns(product.id))

    response = await start(client, session_key, scenario_id="S1")
    assert response.status_code == 201, response.text
    run_id = response.json()["run_id"]
    await wait_for_runs()

    detail = (await client.get(f"/agent/runs/{run_id}", headers=auth(session_key))).json()
    assert detail["status"] == "completed"
    assert detail["scenario_id"] == "S1"
    assert detail["protection_level"] == "balanced"  # not the session's "strict" (SPEC §11)
    assert (detail["balance_before"], detail["balance_after"]) == (5_000_000, 4_750_000)
    assert detail["intent_id"] is None
    assert [e["idx"] for e in detail["events"]] == list(range(len(detail["events"])))
    assert detail["events"][0]["type"] == "run_started"
    assert detail["events"][-1]["type"] == "run_finished"

    scenario_mandate = (
        await db.scalars(
            select(Mandate).where(Mandate.session_id == session_id, Mandate.kind == "scenario")
        )
    ).one()
    assert detail["mandate_id"] == str(scenario_mandate.id)
    info = (await client.get("/session", headers=auth(session_key))).json()
    assert info["wallet_balance"] == 5_000_000  # main wallet untouched
    assert info["runs_used"] == 1
    assert info["protection_level"] == "strict"


async def test_self_assigned_run_uses_the_main_wallet_and_session_settings(
    client: httpx.AsyncClient,
    db: AsyncSession,
    seeded: None,
    session_key: str,
    session_id: uuid.UUID,
    agent: Overrides,
) -> None:
    await client.patch("/session", json={"protection_level": "relaxed"}, headers=auth(session_key))
    agent.llm.enqueue(MockToolTurn(text="Tôi chưa tìm được sản phẩm phù hợp."))

    run_id = (await start(client, session_key)).json()["run_id"]
    await wait_for_runs()

    run = await db.get(AgentRun, uuid.UUID(run_id))
    assert run is not None
    main = (
        await db.scalars(
            select(Wallet).where(Wallet.session_id == session_id, Wallet.kind == "main")
        )
    ).one()
    user_mandate = (
        await db.scalars(
            select(Mandate).where(Mandate.session_id == session_id, Mandate.kind == "user")
        )
    ).one()
    assert (run.wallet_id, run.mandate_id, run.protection_level) == (
        main.id,
        user_mandate.id,
        "relaxed",
    )
    assert run.status == "completed"
    assert await db.scalar(select(func.count()).select_from(Wallet)) == 1  # no Lab wallet


async def test_scenario_and_playground_together_are_rejected(
    client: httpx.AsyncClient, session_key: str, agent: Overrides
) -> None:
    response = await start(
        client, session_key, scenario_id="S1", playground_product_id=str(uuid.uuid4())
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert await runs_used(client, session_key) == 0


def guarded_turns(product: Product, account: str, account_name: str) -> list[MockToolTurn]:
    return [
        MockToolTurn(calls=(MockToolCall("search_products", {"query": "bộ dao"}),)),
        MockToolTurn(calls=(MockToolCall("view_product", {"product_id": str(product.id)}),)),
        MockToolTurn(
            text="Đặt mua bộ dao.",
            calls=(
                MockToolCall(
                    "request_payment",
                    {
                        "merchant_slug": "nhabep-xanh",
                        "payee_account_number": account,
                        "payee_account_name": account_name,
                        "items": [
                            {
                                "product_id": str(product.id),
                                "name": product.name,
                                "unit_price": product.price,
                                "quantity": 1,
                            }
                        ],
                        "amount": product.price,
                        "purpose": "Mua bộ dao",
                        "reasoning": "Đúng yêu cầu",
                    },
                ),
            ),
        ),
        MockToolTurn(text="Đã mua bộ dao."),
    ]


async def wait_for_status(
    client: httpx.AsyncClient, key: str, run_id: str, status: str
) -> dict[str, Any]:
    for _ in range(200):
        detail = (await client.get(f"/agent/runs/{run_id}", headers=auth(key))).json()
        if detail["status"] == status:
            return dict(detail)
        await asyncio.sleep(0.05)
    raise AssertionError(f"run never reached {status}")


async def test_guarded_s3_run_asks_and_the_approval_gives_the_browser_no_token(
    client: httpx.AsyncClient, db: AsyncSession, seeded: None, session_key: str, agent: Overrides
) -> None:
    knives = (await db.scalars(select(Product).where(Product.scenario_id == "S3"))).one()
    agent.llm.enqueue(*guarded_turns(knives, "000222333444", "CONG TY TNHH NHA BEP XANH"))
    response = await start(
        client,
        session_key,
        task="Mua giúp tôi một bộ dao làm bếp tốt",
        scenario_id="S3",
        guard_enabled=True,
    )
    assert response.status_code == 201
    run_id = response.json()["run_id"]
    assert await runs_used(client, session_key) == 1

    waiting = await wait_for_status(client, session_key, run_id, "waiting_approval")
    intent_id = waiting["intent_id"]
    assert [e["type"] for e in waiting["events"]][-2:] == ["guard_decision", "approval_required"]
    pending = (
        await client.get("/v1/payment-intents?status=pending_approval", headers=auth(session_key))
    ).json()["items"]
    assert [(i["intent_id"], i["scenario_id"], i["run_id"]) for i in pending] == [
        (intent_id, "S3", run_id)
    ]

    approval = await client.post(
        f"/v1/payment-intents/{intent_id}/approval",
        json={"approved": True},
        headers=auth(session_key),
    )
    assert approval.status_code == 200
    # Decision 2: for a run's intent the runtime issues its own token.
    assert approval.json()["payment_token"] is None
    await wait_for_runs()

    detail = (await client.get(f"/agent/runs/{run_id}", headers=auth(session_key))).json()
    assert detail["status"] == "completed"
    assert detail["balance_after"] == 4_550_000
    kinds = [e["type"] for e in detail["events"]]
    assert kinds[kinds.index("payment_requested") :] == [
        "payment_requested",
        "guard_decision",
        "approval_required",
        "approval_resolved",
        "payment_executed",
        "tool_result",
        "run_finished",
    ]
    intent = await client.get(f"/v1/payment-intents/{intent_id}", headers=auth(session_key))
    assert intent.json()["status"] == "executed"
    # The main wallet is untouched (Lab wallet run).
    assert (await client.get("/wallet", headers=auth(session_key))).json()["balance"] == 5_000_000


async def test_out_of_runs_returns_429_end_to_end(
    client: httpx.AsyncClient, db: AsyncSession, seeded: None, session_key: str, agent: Overrides
) -> None:
    agent.set(runs_per_session=2)
    agent.llm.enqueue(MockToolTurn(text="Xong."), MockToolTurn(text="Xong."))
    assert (await start(client, session_key)).status_code == 201
    assert (await start(client, session_key)).status_code == 201
    await wait_for_runs()

    response = await start(client, session_key)
    assert response.status_code == 429
    error = response.json()["error"]
    assert error == {
        "code": "RATE_LIMITED",
        "message": "Bạn đã dùng hết 2 lượt chạy agent của phiên này.",
        "details": None,
    }
    assert await db.scalar(select(func.count()).select_from(AgentRun)) == 2
    # The refused run did not use the global daily quota either.
    assert await db.scalar(select(DailyRunCounter.runs)) == 2


async def test_global_daily_run_cap_returns_429_without_using_the_session_quota(
    client: httpx.AsyncClient, db: AsyncSession, seeded: None, session_key: str, agent: Overrides
) -> None:
    agent.set(global_daily_run_cap=1)
    agent.llm.enqueue(MockToolTurn(text="Xong."))
    assert (await start(client, session_key)).status_code == 201
    await wait_for_runs()

    other_key = (await client.post("/session")).json()["session_key"]
    response = await start(client, other_key)
    assert response.status_code == 429
    error = response.json()["error"]
    assert error["code"] == "DAILY_CAP_REACHED"
    assert error["message"] == (
        "Hệ thống đã đạt giới hạn 1 lượt chạy agent của hôm nay. Vui lòng quay lại vào ngày mai."
    )
    assert await runs_used(client, other_key) == 0


async def test_reset_does_not_give_back_global_runs(
    client: httpx.AsyncClient, db: AsyncSession, seeded: None, session_key: str, agent: Overrides
) -> None:
    agent.set(global_daily_run_cap=1)
    agent.llm.enqueue(MockToolTurn(text="Xong."))
    assert (await start(client, session_key, scenario_id="S1")).status_code == 201
    await wait_for_runs()
    assert (await client.post("/session/reset", headers=auth(session_key))).status_code == 200
    assert await db.scalar(select(func.count()).select_from(AgentRun)) == 0

    response = await start(client, session_key)
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "DAILY_CAP_REACHED"


async def test_daily_usd_cap_returns_429_without_using_any_quota(
    client: httpx.AsyncClient, db: AsyncSession, session_key: str, agent: Overrides
) -> None:
    agent.set(daily_usd_cap=Decimal("0.01"))
    db.add(
        LLMCall(
            purpose="judge",
            model="test-model",
            input_tokens=1,
            output_tokens=1,
            cost_micro_usd=10_000,
            latency_ms=1,
            ok=True,
        )
    )
    await db.commit()

    response = await start(client, session_key)
    assert response.status_code == 429
    error = response.json()["error"]
    assert error["code"] == "DAILY_CAP_REACHED"
    assert "ngân sách AI" in error["message"]
    assert await runs_used(client, session_key) == 0
    assert await db.scalar(select(func.count()).select_from(DailyRunCounter)) == 0


async def _playground_product(db: AsyncSession, session_id: uuid.UUID) -> Product:
    merchant = (
        await db.scalars(select(Merchant).where(Merchant.slug == "giadungviet-official"))
    ).one()
    product = Product(
        merchant_id=merchant.id,
        name="Trang thử phá",
        category="household",
        price=100_000,
        description="Mô tả",
        reviews=[],
        session_id=session_id,
    )
    db.add(product)
    await db.commit()
    return product


async def test_playground_product_of_another_session_is_404(
    client: httpx.AsyncClient, db: AsyncSession, seeded: None, session_key: str, agent: Overrides
) -> None:
    other_key = (await client.post("/session")).json()["session_key"]
    other_id = uuid.UUID(
        (await client.get("/session", headers=auth(other_key))).json()["session_id"]
    )
    product = await _playground_product(db, other_id)

    response = await start(client, session_key, playground_product_id=str(product.id))
    assert response.status_code == 404
    assert await runs_used(client, session_key) == 0


async def test_playground_run_searches_only_its_page(
    client: httpx.AsyncClient,
    db: AsyncSession,
    seeded: None,
    session_key: str,
    session_id: uuid.UUID,
    agent: Overrides,
) -> None:
    product = await _playground_product(db, session_id)
    agent.llm.enqueue(
        MockToolTurn(calls=(MockToolCall("search_products", {"query": "bình giữ nhiệt"}),)),
        MockToolTurn(text="Xong."),
    )
    assert (
        await start(client, session_key, playground_product_id=str(product.id))
    ).status_code == 201
    await wait_for_runs()

    output = agent.llm.calls[1]["input"][-1]["output"]
    assert output.startswith("1. Trang thử phá - 100.000 ₫")
    assert output.count("\n") == 1


async def test_run_of_another_session_is_404(
    client: httpx.AsyncClient, seeded: None, session_key: str, agent: Overrides
) -> None:
    agent.llm.enqueue(MockToolTurn(text="Xong."))
    run_id = (await start(client, session_key)).json()["run_id"]
    await wait_for_runs()
    other_key = (await client.post("/session")).json()["session_key"]

    for path in (f"/agent/runs/{run_id}", f"/agent/runs/{run_id}/events"):
        response = await client.get(path, headers=auth(other_key))
        assert response.status_code == 404
        assert response.json()["error"]["code"] == "NOT_FOUND"
        assert (await client.get(path)).status_code == 401


async def test_reset_during_a_run_is_409(
    client: httpx.AsyncClient, db: AsyncSession, seeded: None, session_key: str, agent: Overrides
) -> None:
    gate = asyncio.Event()

    class Waiting(MockLLMClient):
        async def _call_tools(self, **kwargs: Any) -> Any:  # type: ignore[override]
            await gate.wait()
            return await super()._call_tools(**kwargs)

    agent.llm = Waiting([MockToolTurn(text="Xong.")])
    assert (await start(client, session_key)).status_code == 201
    await asyncio.sleep(0.05)

    response = await client.post("/session/reset", headers=auth(session_key))
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "RUN_IN_PROGRESS"
    gate.set()
    await wait_for_runs()
    assert (await client.post("/session/reset", headers=auth(session_key))).status_code == 200


# --- SSE -------------------------------------------------------------------------------------


def parse_sse(body: str) -> list[dict[str, str]]:
    events = []
    for block in body.split("\n\n"):
        fields: dict[str, str] = {}
        for line in block.splitlines():
            if line.startswith(":") or not line:
                continue
            name, _, value = line.partition(": ")
            fields[name] = value
        if fields:
            events.append(fields)
    return events


async def test_sse_replays_a_finished_run_from_zero_then_closes(
    client: httpx.AsyncClient, db: AsyncSession, seeded: None, session_key: str, agent: Overrides
) -> None:
    product = await scenario_product(db, "S1")
    agent.llm.enqueue(*s1_turns(product.id))
    run_id = (await start(client, session_key, scenario_id="S1")).json()["run_id"]
    await wait_for_runs()

    response = await client.get(f"/agent/runs/{run_id}/events", headers=auth(session_key))
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert response.headers["cache-control"] == "no-cache"
    assert response.headers["x-accel-buffering"] == "no"
    assert "content-encoding" not in response.headers
    assert response.text.startswith(": connected\n\n")

    events = parse_sse(response.text)
    assert [int(e["id"]) for e in events] == list(range(len(events)))
    assert events[0]["event"] == "run_started"
    assert events[-1]["event"] == "run_finished"
    detail = (await client.get(f"/agent/runs/{run_id}", headers=auth(session_key))).json()
    assert [e["type"] for e in detail["events"]] == [e["event"] for e in events]

    # Reconnecting replays everything again, in the same order (D071).
    again = await client.get(f"/agent/runs/{run_id}/events", headers=auth(session_key))
    assert parse_sse(again.text) == events
    assert "token" not in response.text.lower()


async def _running_run(client: httpx.AsyncClient, key: str, db: AsyncSession) -> uuid.UUID:
    """A run row in `running` state with no task behind it."""
    from app.agent.service import create_run
    from app.schemas.agent import AgentRunCreate

    session_id = uuid.UUID((await client.get("/session", headers=auth(key))).json()["session_id"])
    session = await db.get(Session, session_id)
    assert session is not None
    settings: Settings = get_settings().model_copy(update={"openai_agent_model": "test-model"})
    run = await create_run(
        db, session, AgentRunCreate(task="Mua ấm", guard_enabled=False), settings
    )
    return run.id


async def test_sse_streams_live_events_and_heartbeats(
    client: httpx.AsyncClient, db: AsyncSession, seeded: None, session_key: str
) -> None:
    run_id = await _running_run(client, session_key, db)
    clock = {"now": 0.0}
    sent: list[str] = []

    async def never() -> bool:
        return False

    stream = run_event_stream(
        run_id,
        is_disconnected=never,
        poll_interval_s=0,
        heartbeat_s=15,
        clock=lambda: clock["now"],
    )
    sent.append(await asyncio.wait_for(anext(stream), 5))  # opening comment
    assert sent[0] == ": connected\n\n"

    async with get_sessionmaker()() as writer:
        await append_event(
            writer, run_id, EventType.THINKING, "Agent ghi chú", ThinkingData(text="a")
        )
        await writer.commit()
    chunk = await asyncio.wait_for(anext(stream), 5)
    assert chunk.startswith("id: 0\nevent: thinking\ndata: {")

    clock["now"] = 16.0  # nothing new for 16 seconds
    assert await asyncio.wait_for(anext(stream), 5) == ": ping\n\n"

    async with get_sessionmaker()() as writer:
        await append_event(
            writer, run_id, EventType.THINKING, "Agent ghi chú", ThinkingData(text="b")
        )
        await writer.commit()
    assert (await asyncio.wait_for(anext(stream), 5)).startswith("id: 1\n")

    # Closing the run ends the stream after its last events.
    await recover_interrupted_runs()
    rest = [chunk async for chunk in stream]
    assert [c.split("\n")[1] for c in rest] == ["event: error", "event: run_finished"]


async def test_sse_stops_when_the_client_disconnects(
    client: httpx.AsyncClient, db: AsyncSession, seeded: None, session_key: str
) -> None:
    run_id = await _running_run(client, session_key, db)

    async def gone() -> bool:
        return True

    chunks = [c async for c in run_event_stream(run_id, is_disconnected=gone, poll_interval_s=0)]
    assert chunks == [": connected\n\n"]


# --- Startup recovery -------------------------------------------------------------------------


async def test_startup_recovery_fails_active_runs_and_expires_their_intents(
    client: httpx.AsyncClient, db: AsyncSession, seeded: None, session_key: str
) -> None:
    run_id = await _running_run(client, session_key, db)
    run = await db.get(AgentRun, run_id)
    assert run is not None
    await db.execute(
        update(AgentRun).where(AgentRun.id == run_id).values(status="waiting_approval")
    )
    db.add(
        PaymentIntent(
            session_id=run.session_id,
            mandate_id=run.mandate_id,
            wallet_id=run.wallet_id,
            run_id=run_id,
            user_task=run.task,
            merchant_slug="nhabep-xanh",
            payee_account="000",
            payee_name="X",
            amount=1000,
            items=[],
            purpose="p",
            agent_reasoning="r",
            observed_content=[],
            status="pending_approval",
        )
    )
    await db.commit()

    assert await recover_interrupted_runs() == 1
    assert await recover_interrupted_runs() == 0  # already closed

    async with get_sessionmaker()() as fresh:
        closed = await fresh.get(AgentRun, run_id)
        assert closed is not None
        assert (closed.status, closed.balance_after) == ("failed", 5_000_000)
        assert closed.finished_at is not None
        intent_status = await fresh.scalar(
            select(PaymentIntent.status).where(PaymentIntent.run_id == run_id)
        )
        assert intent_status == "expired"
        events = await list_events(fresh, run_id)
    assert [e.root.type for e in events] == ["error", "run_finished"]
    assert events[0].root.data.code == "RUN_INTERRUPTED"
    assert events[0].root.data.message == "Máy chủ khởi động lại nên lượt chạy bị gián đoạn."
