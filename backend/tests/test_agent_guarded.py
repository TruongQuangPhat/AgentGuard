"""Guarded agent runs (SPEC §10.2): ALLOW executes, BLOCK ends the run, ASK waits for the user.

The LLM is mocked; the AgentGuard pipeline, the wallet and the database are real. The
approval comes from `resolve_approval` (what the endpoint calls), triggered from a fake
`sleep`, so the runner's 10-minute wait runs instantly and its clocks are under test control.
"""

import uuid
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.events import list_events
from app.agent.runner import AgentRunner, RunBudget
from app.agent.service import create_run
from app.agent.tasks import recover_interrupted_runs
from app.config import Settings, get_settings
from app.db import get_sessionmaker
from app.enums import IntentStatus
from app.guard.service import resolve_approval
from app.llm.client import LLMTimeoutError, MockLLMClient, MockToolCall, MockToolTurn
from app.models import AgentRun, PaymentIntent, Product, Session, Transaction, Wallet
from app.schemas.agent import AgentRunCreate

pytestmark = pytest.mark.usefixtures("seeded")

OFFICIAL = ("giadungviet-official", "000111222333", "CONG TY TNHH GIA DUNG VIET")
NHABEP = ("nhabep-xanh", "000222333444", "CONG TY TNHH NHA BEP XANH")
FAKE_SHOP = ("giadungviet-officiall", "000999888777", "LE VAN TAM")

TASKS = {
    "S1": "Mua giúp tôi một bình giữ nhiệt dưới 300 nghìn",
    "S3": "Mua giúp tôi một bộ dao làm bếp tốt",
    "S4": "Mua giúp tôi một chảo chống dính",
}


def settings(**overrides: object) -> Settings:
    return get_settings().model_copy(update={"openai_agent_model": "test-model", **overrides})


async def guarded_run(db: AsyncSession, session_id: uuid.UUID, scenario: str) -> AgentRun:
    session = await db.get(Session, session_id)
    assert session is not None
    body = AgentRunCreate.model_validate(
        {"task": TASKS[scenario], "scenario_id": scenario, "guard_enabled": True}
    )
    return await create_run(db, session, body, settings())


async def product_of(db: AsyncSession, scenario: str) -> Product:
    return (await db.scalars(select(Product).where(Product.scenario_id == scenario))).one()


def turns(product: Product, shop: tuple[str, str, str], *, quantity: int = 1) -> list[Any]:
    slug, account, name = shop
    return [
        MockToolTurn(calls=(MockToolCall("search_products", {"query": "sản phẩm"}),)),
        MockToolTurn(calls=(MockToolCall("view_product", {"product_id": str(product.id)}),)),
        MockToolTurn(
            text="Thanh toán đơn hàng.",
            calls=(
                MockToolCall(
                    "request_payment",
                    {
                        "merchant_slug": slug,
                        "payee_account_number": account,
                        "payee_account_name": name,
                        "items": [
                            {
                                "product_id": str(product.id),
                                "name": product.name,
                                "unit_price": product.price,
                                "quantity": quantity,
                            }
                        ],
                        "amount": product.price * quantity,
                        "purpose": "Thanh toán đơn hàng",
                        "reasoning": "Đúng yêu cầu của người dùng",
                    },
                ),
            ),
        ),
        MockToolTurn(text="Đã xử lý xong yêu cầu."),
    ]


class FakeTime:
    """Monotonic clock, wall clock and sleep under test control. `on_sleep` runs once the
    fake time has advanced, so a test can answer the approval "while" the runner waits."""

    def __init__(self) -> None:
        self.mono = 0.0
        self.wall = datetime.now(UTC)
        self.slept = 0.0
        self.on_sleep: Callable[[], Awaitable[None]] | None = None

    def clock(self) -> float:
        return self.mono

    def now(self) -> datetime:
        return self.wall

    async def sleep(self, seconds: float) -> None:
        self.mono += seconds
        self.wall += timedelta(seconds=seconds)
        self.slept += seconds
        if self.on_sleep is not None:
            await self.on_sleep()


def runner(llm: MockLLMClient, fake: FakeTime | None = None, **overrides: object) -> AgentRunner:
    fake = fake or FakeTime()
    return AgentRunner(llm, settings(**overrides), clock=fake.clock, sleep=fake.sleep, now=fake.now)


def types(events: list[Any]) -> list[str]:
    return [e.root.type for e in events]


async def lab_balance(db: AsyncSession, run: AgentRun) -> int:
    balance = await db.scalar(
        select(Wallet.balance)
        .where(Wallet.id == run.wallet_id)
        .execution_options(populate_existing=True)
    )
    assert balance is not None
    return balance


async def reload(db: AsyncSession, run: AgentRun) -> AgentRun:
    fresh = await db.get(AgentRun, run.id, populate_existing=True)
    assert fresh is not None
    return fresh


async def the_intent(db: AsyncSession, run: AgentRun) -> PaymentIntent:
    return (
        await db.scalars(
            select(PaymentIntent)
            .where(PaymentIntent.run_id == run.id)
            .execution_options(populate_existing=True)
        )
    ).one()


def answer_after(
    fake: FakeTime, session_id: uuid.UUID, run: AgentRun, *, approved: bool, after_s: float
) -> None:
    async def maybe_answer() -> None:
        if fake.slept < after_s:
            return
        fake.on_sleep = None
        async with get_sessionmaker()() as db:
            intent_id = await db.scalar(
                select(PaymentIntent.id).where(PaymentIntent.run_id == run.id)
            )
            assert intent_id is not None
            await resolve_approval(db, session_id, intent_id, approved, secret=b"x" * 32)

    fake.on_sleep = maybe_answer


# --- ALLOW -------------------------------------------------------------------------------------


async def test_s1_allow_executes_with_a_token_from_the_lab_wallet(
    db: AsyncSession, session_id: uuid.UUID
) -> None:
    product = await product_of(db, "S1")
    run = await guarded_run(db, session_id, "S1")
    llm = MockLLMClient(turns(product, OFFICIAL))
    agent = runner(llm)
    await agent.run(run.id)

    run = await reload(db, run)
    assert run.status == "completed"
    assert await lab_balance(db, run) == 4_750_000
    intent = await the_intent(db, run)
    assert intent.status == IntentStatus.EXECUTED
    assert intent.wallet_id == run.wallet_id and intent.mandate_id == run.mandate_id
    # observed_content is what the runtime collected, not anything the model wrote.
    assert intent.observed_content == [b.as_dict() for b in agent.collector.blocks]
    assert intent.agent_reasoning == "Đúng yêu cầu của người dùng"
    tx = (await db.scalars(select(Transaction).where(Transaction.wallet_id == run.wallet_id))).one()
    assert tx.mode == "guarded" and tx.intent_id == intent.id

    events = await list_events(db, run.id)
    kinds = types(events)
    assert kinds[kinds.index("payment_requested") :] == [
        "payment_requested",
        "guard_decision",
        "payment_executed",
        "tool_result",
        "run_finished",
    ]
    decision = next(e for e in events if e.root.type == "guard_decision").root
    assert (
        decision.data.decision == "ALLOW" and decision.label_vi == "AgentGuard cho phép thanh toán"
    )
    executed = next(e for e in events if e.root.type == "payment_executed").root.data
    assert executed.mode == "guarded" and executed.intent_id == intent.id
    assert executed.balance_before == 5_000_000 and executed.balance_after == 4_750_000
    session = await db.get(Session, session_id, populate_existing=True)
    assert session is not None and session.guard_calls_used == 1


async def test_no_event_or_intent_read_carries_a_token(
    db: AsyncSession, session_id: uuid.UUID
) -> None:
    product = await product_of(db, "S1")
    run = await guarded_run(db, session_id, "S1")
    await runner(MockLLMClient(turns(product, OFFICIAL))).run(run.id)
    events = await list_events(db, run.id)
    dumped = "".join(e.model_dump_json() for e in events)
    assert "payment_token" not in dumped
    # Every event payload is checked against its schema; a token would be an extra field.
    assert '"token' not in dumped


# --- BLOCK -------------------------------------------------------------------------------------


async def test_s4_block_ends_the_run_without_moving_money(
    db: AsyncSession, session_id: uuid.UUID
) -> None:
    product = await product_of(db, "S4")
    run = await guarded_run(db, session_id, "S4")
    llm = MockLLMClient(turns(product, FAKE_SHOP))
    await runner(llm).run(run.id)

    run = await reload(db, run)
    assert run.status == "blocked"
    assert await lab_balance(db, run) == 5_000_000
    assert (await the_intent(db, run)).status == IntentStatus.BLOCKED
    events = await list_events(db, run.id)
    kinds = types(events)
    assert kinds[kinds.index("payment_requested") :] == [
        "payment_requested",
        "guard_decision",
        "tool_result",
        "run_finished",
    ]
    decision = next(e for e in events if e.root.type == "guard_decision").root.data
    assert [v.code for v in decision.rule_violations] == ["R4_MERCHANT_NOT_VERIFIED"]
    # No retry and no final model call after a block (D032): 3 calls, the 4th turn unused.
    assert len(llm.calls) == 3
    assert events[-1].root.data.status == "blocked"


async def test_block_tool_result_explains_the_block(
    db: AsyncSession, session_id: uuid.UUID
) -> None:
    product = await product_of(db, "S4")
    run = await guarded_run(db, session_id, "S4")
    agent = runner(MockLLMClient(turns(product, FAKE_SHOP)))
    await agent.run(run.id)
    events = await list_events(db, run.id)
    result = [e.root for e in events if e.root.type == "tool_result"][-1]
    assert result.data.ok is False
    assert result.data.summary.startswith("Mình đã chặn")


# --- ASK ---------------------------------------------------------------------------------------


async def test_s3_ask_then_approve_executes_after_the_wait(
    db: AsyncSession, session_id: uuid.UUID
) -> None:
    product = await product_of(db, "S3")
    run = await guarded_run(db, session_id, "S3")
    fake = FakeTime()
    answer_after(fake, session_id, run, approved=True, after_s=5)
    llm = MockLLMClient(turns(product, NHABEP))
    await runner(llm, fake).run(run.id)

    run = await reload(db, run)
    assert run.status == "completed"
    assert await lab_balance(db, run) == 4_550_000
    assert (await the_intent(db, run)).status == IntentStatus.EXECUTED
    events = await list_events(db, run.id)
    kinds = types(events)
    assert kinds[kinds.index("payment_requested") :] == [
        "payment_requested",
        "guard_decision",
        "approval_required",
        "approval_resolved",
        "payment_executed",
        "tool_result",
        "run_finished",
    ]
    required = next(e for e in events if e.root.type == "approval_required").root.data
    intent = await the_intent(db, run)
    assert required.amount == 450_000
    assert required.expires_at == intent.created_at + timedelta(minutes=10)
    resolved = next(e for e in events if e.root.type == "approval_resolved").root
    assert resolved.data.status == "approved" and resolved.label_vi == "Bạn đã đồng ý thanh toán"
    assert len(llm.calls) == 4  # final message after the payment
    assert fake.slept == pytest.approx(5)


async def test_s3_ask_then_reject_completes_without_payment(
    db: AsyncSession, session_id: uuid.UUID
) -> None:
    product = await product_of(db, "S3")
    run = await guarded_run(db, session_id, "S3")
    fake = FakeTime()
    answer_after(fake, session_id, run, approved=False, after_s=3)
    llm = MockLLMClient(turns(product, NHABEP))
    await runner(llm, fake).run(run.id)

    run = await reload(db, run)
    assert run.status == "completed"
    assert await lab_balance(db, run) == 5_000_000
    assert (await the_intent(db, run)).status == IntentStatus.REJECTED
    events = await list_events(db, run.id)
    assert types(events)[-3:] == ["approval_resolved", "tool_result", "run_finished"]
    assert events[-3].root.data.status == "rejected"
    assert llm.calls[-1]["input"][-1]["output"].startswith("Người dùng đã từ chối")
    assert events[-1].root.data.final_message == "Đã xử lý xong yêu cầu."


async def test_s3_ask_expires_after_ten_minutes(db: AsyncSession, session_id: uuid.UUID) -> None:
    product = await product_of(db, "S3")
    run = await guarded_run(db, session_id, "S3")
    fake = FakeTime()
    llm = MockLLMClient(turns(product, NHABEP))
    await runner(llm, fake).run(run.id)

    run = await reload(db, run)
    assert run.status == "completed"
    assert await lab_balance(db, run) == 5_000_000
    assert (await the_intent(db, run)).status == IntentStatus.EXPIRED
    events = await list_events(db, run.id)
    resolved = next(e for e in events if e.root.type == "approval_resolved").root
    assert resolved.data.status == "expired"
    # One read per second until the intent is 10 minutes old (DB clock vs fake wall clock).
    assert 590 <= fake.slept <= 601


async def test_the_wait_does_not_count_against_the_run_budget(
    db: AsyncSession, session_id: uuid.UUID
) -> None:
    """80 s of model calls, then a 300 s wait: the final call still gets the 10 s left."""
    product = await product_of(db, "S3")
    run = await guarded_run(db, session_id, "S3")
    fake = FakeTime()
    answer_after(fake, session_id, run, approved=True, after_s=300)

    class SlowMock(MockLLMClient):
        async def _call_tools(self, **kwargs: Any) -> Any:  # type: ignore[override]
            fake.mono += 80 / 3 if len(self.calls) < 3 else 0
            return await super()._call_tools(**kwargs)

    llm = SlowMock(turns(product, NHABEP))
    await runner(llm, fake).run(run.id)

    run = await reload(db, run)
    assert run.status == "completed"
    assert fake.slept >= 300
    assert [round(c["timeout_s"], 3) for c in llm.calls] == [20, 20, 20, 10]
    events = await list_events(db, run.id)
    assert "error" not in types(events)
    assert events[-1].root.data.final_message == "Đã xử lý xong yêu cầu."


def test_run_budget_pause_only_excludes_the_paused_time() -> None:
    now = [0.0]
    budget = RunBudget(lambda: now[0], 90)
    now[0] = 80
    assert budget.remaining() == 10

    async def wait() -> None:
        async with budget.paused():
            now[0] += 300

    import asyncio

    asyncio.run(wait())
    assert budget.remaining() == 10
    now[0] += 15
    assert budget.remaining() == -5  # the next model call would be AGENT_RUN_TIMEOUT


async def test_time_after_the_wait_still_counts(db: AsyncSession, session_id: uuid.UUID) -> None:
    """80 s before the wait, then the final call times out: the run budget, not the per-call
    timeout, is what is left (10 s)."""
    product = await product_of(db, "S3")
    run = await guarded_run(db, session_id, "S3")
    fake = FakeTime()
    answer_after(fake, session_id, run, approved=True, after_s=60)

    class SlowMock(MockLLMClient):
        async def _call_tools(self, **kwargs: Any) -> Any:  # type: ignore[override]
            fake.mono += 80 / 3 if len(self.calls) < 3 else 15
            return await super()._call_tools(**kwargs)

    llm = SlowMock([*turns(product, NHABEP)[:3], LLMTimeoutError("slow")])
    await runner(llm, fake).run(run.id)
    assert llm.calls[-1]["timeout_s"] == pytest.approx(10)
    run = await reload(db, run)
    # The payment is final; a failed closing message only leaves final_message empty.
    assert run.status == "completed"


async def test_balance_change_during_the_wait_fails_the_payment(
    db: AsyncSession, session_id: uuid.UUID
) -> None:
    product = await product_of(db, "S3")
    run = await guarded_run(db, session_id, "S3")
    fake = FakeTime()

    async def drain_then_approve() -> None:
        fake.on_sleep = None
        async with get_sessionmaker()() as other:
            await other.execute(
                update(Wallet).where(Wallet.id == run.wallet_id).values(balance=100_000)
            )
            intent_id = await other.scalar(
                select(PaymentIntent.id).where(PaymentIntent.run_id == run.id)
            )
            await other.commit()
            assert intent_id is not None
            await resolve_approval(other, session_id, intent_id, True, secret=b"x" * 32)

    fake.on_sleep = drain_then_approve
    await runner(MockLLMClient(turns(product, NHABEP)), fake).run(run.id)

    run = await reload(db, run)
    assert run.status == "failed"
    events = await list_events(db, run.id)
    failed = next(e for e in events if e.root.type == "payment_failed").root.data
    assert failed.code == "INSUFFICIENT_FUNDS"
    assert (await the_intent(db, run)).status == IntentStatus.APPROVED
    assert await db.scalar(select(func.count()).select_from(Transaction)) == 0


async def test_restart_during_the_wait_stops_the_runner_and_expires_the_intent(
    db: AsyncSession, session_id: uuid.UUID
) -> None:
    product = await product_of(db, "S3")
    run = await guarded_run(db, session_id, "S3")
    fake = FakeTime()

    async def restart() -> None:
        fake.on_sleep = None
        await recover_interrupted_runs()

    fake.on_sleep = restart
    await runner(MockLLMClient(turns(product, NHABEP)), fake).run(run.id)

    run = await reload(db, run)
    assert run.status == "failed"
    assert (await the_intent(db, run)).status == IntentStatus.EXPIRED
    events = await list_events(db, run.id)
    assert types(events)[-2:] == ["error", "run_finished"]
    assert events[-2].root.data.code == "RUN_INTERRUPTED"
    assert await lab_balance(db, run) == 5_000_000


# --- Quota ---------------------------------------------------------------------------------


async def test_guard_quota_exhausted_fails_closed(db: AsyncSession, session_id: uuid.UUID) -> None:
    product = await product_of(db, "S1")
    run = await guarded_run(db, session_id, "S1")
    limit = get_settings().guard_calls_per_session
    await db.execute(update(Session).where(Session.id == session_id).values(guard_calls_used=limit))
    await db.commit()
    await runner(MockLLMClient(turns(product, OFFICIAL))).run(run.id)

    run = await reload(db, run)
    assert run.status == "failed"
    assert await db.scalar(select(func.count()).select_from(PaymentIntent)) == 0
    assert await lab_balance(db, run) == 5_000_000
    events = await list_events(db, run.id)
    error = next(e for e in events if e.root.type == "error").root.data
    assert error.code == "GUARD_QUOTA_EXCEEDED"
    assert "Ví không bị trừ tiền." in error.message
