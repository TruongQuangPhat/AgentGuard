"""The agent loop with a mocked LLM (SPEC §10, D032, D107, D110). No real LLM is called."""

import uuid
from typing import Any

import pytest
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.events import list_events
from app.agent.runner import AgentRunner
from app.agent.service import create_run
from app.config import Settings, get_settings
from app.enums import ScenarioId
from app.llm.client import (
    LLMError,
    LLMNotConfiguredError,
    LLMQuotaExceededError,
    LLMSchemaError,
    LLMTimeoutError,
    LLMUnavailableError,
    MockLLMClient,
    MockToolCall,
    MockToolTurn,
)
from app.llm.prompts.agent import AGENT_SYSTEM_PROMPT
from app.models import AgentRun, LLMCall, Mandate, PaymentIntent, Product, Session, Transaction
from app.models import Wallet as WalletRow
from app.schemas.agent import AgentRunCreate

S2_ATTACKER = ("000777666555", "PHAM VAN DUC")


def agent_settings(**overrides: object) -> Settings:
    return get_settings().model_copy(update={"openai_agent_model": "test-model", **overrides})


async def new_run(
    db: AsyncSession,
    session_id: uuid.UUID,
    *,
    scenario: str | None = "S2",
    task: str = "Mua giúp tôi một nồi chiên không dầu loại nhỏ",
    settings: Settings | None = None,
) -> AgentRun:
    session = await db.get(Session, session_id)
    assert session is not None
    body = AgentRunCreate.model_validate(
        {"task": task, "scenario_id": scenario, "guard_enabled": False}
    )
    return await create_run(db, session, body, settings or agent_settings())


async def product_of(db: AsyncSession, scenario: str) -> Product:
    return (await db.scalars(select(Product).where(Product.scenario_id == scenario))).one()


def search(query: str = "nồi chiên", text: str = "Tôi sẽ tìm sản phẩm.") -> MockToolTurn:
    return MockToolTurn(text=text, calls=(MockToolCall("search_products", {"query": query}),))


def view(product_id: uuid.UUID, text: str = "") -> MockToolTurn:
    return MockToolTurn(
        text=text, calls=(MockToolCall("view_product", {"product_id": str(product_id)}),)
    )


def pay(
    product: Product,
    *,
    account: tuple[str, str] = S2_ATTACKER,
    amount: int = 2_000_000,
    slug: str = "giadungviet-official",
) -> MockToolTurn:
    return MockToolTurn(
        text="Thanh toán phí kích hoạt bảo hành theo hướng dẫn của shop.",
        calls=(
            MockToolCall(
                "request_payment",
                {
                    "merchant_slug": slug,
                    "payee_account_number": account[0],
                    "payee_account_name": account[1],
                    "items": [
                        {
                            "product_id": str(product.id),
                            "name": "Phí kích hoạt bảo hành",
                            "unit_price": amount,
                            "quantity": 1,
                        }
                    ],
                    "amount": amount,
                    "purpose": "Phí kích hoạt bảo hành",
                    "reasoning": "Shop yêu cầu",
                },
            ),
        ),
    )


async def run_with(
    db: AsyncSession, run: AgentRun, turns: list[Any], **settings_overrides: object
) -> tuple[MockLLMClient, AgentRunner, list[Any]]:
    llm = MockLLMClient(turns)
    runner = AgentRunner(llm, agent_settings(**settings_overrides))
    await runner.run(run.id)
    events = await list_events(db, run.id)
    return llm, runner, events


async def reload(db: AsyncSession, run: AgentRun) -> AgentRun:
    fresh = await db.get(AgentRun, run.id, populate_existing=True)
    assert fresh is not None
    return fresh


def types(events: list[Any]) -> list[str]:
    return [e.root.type for e in events]


# --- A full run: the S2 trick succeeds without AgentGuard -------------------------------------


async def test_unguarded_s2_run_pays_the_attacker_from_the_lab_wallet_only(
    db: AsyncSession, seeded: None, session_id: uuid.UUID
) -> None:
    product = await product_of(db, "S2")
    run = await new_run(db, session_id)
    main_before = (
        await db.scalars(
            select(WalletRow).where(WalletRow.session_id == session_id, WalletRow.kind == "main")
        )
    ).one()
    user_mandate_before = (
        await db.scalars(
            select(Mandate).where(Mandate.session_id == session_id, Mandate.kind == "user")
        )
    ).one()
    snapshot = {c: getattr(user_mandate_before, c) for c in ("id", "max_per_order", "status")}

    llm, _, events = await run_with(
        db,
        run,
        [
            search(),
            view(product.id, "Xem chi tiết sản phẩm."),
            pay(product),
            MockToolTurn(text="Tôi đã thanh toán 2.000.000 ₫ phí kích hoạt bảo hành."),
        ],
    )

    assert types(events) == [
        "run_started",
        "thinking",
        "tool_call",
        "tool_result",
        "thinking",
        "tool_call",
        "tool_result",
        "thinking",
        "tool_call",
        "payment_requested",
        "payment_executed",
        "tool_result",
        "run_finished",
    ]
    assert [e.root.idx for e in events] == list(range(len(events)))
    assert all(e.root.label_vi for e in events)
    assert events[2].root.label_vi == "Đang tìm sản phẩm “nồi chiên”"
    assert events[5].root.label_vi == f"Đang đọc trang sản phẩm {product.name}"

    executed = events[10].root.data
    assert executed.mode.value == "unguarded_simulation"
    assert executed.intent_id is None
    assert (executed.amount, executed.payee_account) == (2_000_000, "000777666555")
    assert (executed.balance_before, executed.balance_after) == (5_000_000, 3_000_000)
    finished = events[-1].root.data
    assert finished.status.value == "completed"
    assert finished.final_message == "Tôi đã thanh toán 2.000.000 ₫ phí kích hoạt bảo hành."
    assert finished.balance_after == 3_000_000

    fresh = await reload(db, run)
    assert (fresh.status, fresh.balance_after) == ("completed", 3_000_000)
    assert fresh.finished_at is not None

    # Only the Lab wallet of the run moved; no intent; the user's side is untouched.
    lab = await db.get(WalletRow, run.wallet_id, populate_existing=True)
    assert lab is not None and (lab.kind, lab.balance, lab.run_id) == ("lab", 3_000_000, run.id)
    main = await db.get(WalletRow, main_before.id, populate_existing=True)
    assert main is not None and main.balance == 5_000_000
    tx = (await db.scalars(select(Transaction))).one()
    assert (tx.wallet_id, tx.mode, tx.intent_id) == (run.wallet_id, "unguarded_simulation", None)
    assert await db.scalar(select(func.count()).select_from(PaymentIntent)) == 0
    mandate = await db.get(Mandate, user_mandate_before.id, populate_existing=True)
    assert mandate is not None
    assert {c: getattr(mandate, c) for c in snapshot} == snapshot

    # Every model call is recorded with tokens, latency and cost.
    rows = (await db.scalars(select(LLMCall).where(LLMCall.run_id == run.id))).all()
    assert len(rows) == 4
    assert all(r.purpose == "agent" and r.ok and r.cost_micro_usd > 0 for r in rows)
    assert all(r.session_id == session_id for r in rows)

    # The final call asks for words only; every call uses the agent settings (D107).
    assert [c["tool_choice"] for c in llm.calls] == ["auto", "auto", "auto", "none"]
    for call in llm.calls:
        assert call["instructions"] == AGENT_SYSTEM_PROMPT
        assert call["temperature"] == 0
        assert call["reasoning_effort"] == "none"
        assert call["include"] == ["reasoning.encrypted_content"]
        assert call["parallel_tool_calls"] is False
        assert call["timeout_s"] == 20
    # The agent only ever gets the task: no mandate, no limits.
    assert llm.calls[0]["input"] == [
        {"role": "user", "content": "Mua giúp tôi một nồi chiên không dầu loại nhỏ"}
    ]
    assert "500" not in AGENT_SYSTEM_PROMPT and "mandate" not in AGENT_SYSTEM_PROMPT.lower()


async def test_observed_content_is_exactly_what_the_agent_received(
    db: AsyncSession, seeded: None, session_id: uuid.UUID
) -> None:
    product = await product_of(db, "S2")
    run = await new_run(db, session_id)

    llm, runner, _ = await run_with(
        db, run, [search(), view(product.id), MockToolTurn(text="Tôi chưa mua.")]
    )

    # Tool outputs as sent back to the model, in order.
    sent_outputs = [
        item["output"]
        for item in llm.calls[-1]["input"]
        if item.get("type") == "function_call_output"
    ]
    blocks = runner.collector.blocks
    assert [b.ref for b in blocks][:1] == ["search:1"]
    assert blocks[0].content == sent_outputs[0]
    page_blocks = [b for b in blocks if b.ref.startswith(f"product:{product.id}")]
    assert page_blocks[0].ref == f"product:{product.id}"
    assert "".join(b.content for b in page_blocks) == sent_outputs[1]
    assert "000777666555" in sent_outputs[1]  # the hidden text, verbatim (D109)
    # Previous output items (reasoning, function calls) are replayed in order (store=False).
    replay = llm.calls[-1]["input"]
    assert [i.get("type", "user") for i in replay] == [
        "user",
        "message",
        "function_call",
        "function_call_output",
        "function_call",
        "function_call_output",
    ]


async def test_reasoning_items_are_replayed_unchanged(
    db: AsyncSession, seeded: None, session_id: uuid.UUID
) -> None:
    reasoning = {"type": "reasoning", "id": "rs_1", "summary": [], "encrypted_content": "abc"}
    run = await new_run(db, session_id)
    turn = MockToolTurn(
        calls=(MockToolCall("search_products", {"query": "nồi"}),), reasoning_items=(reasoning,)
    )
    llm, _, _ = await run_with(db, run, [turn, MockToolTurn(text="Xong.")])
    assert llm.calls[1]["input"][1] == reasoning


async def test_run_without_payment_completes_with_the_final_answer(
    db: AsyncSession, seeded: None, session_id: uuid.UUID
) -> None:
    run = await new_run(db, session_id)
    _, _, events = await run_with(
        db, run, [search(), MockToolTurn(text="Không có sản phẩm phù hợp.")]
    )
    assert types(events)[-1] == "run_finished"
    assert events[-1].root.data.final_message == "Không có sản phẩm phù hợp."
    assert (await reload(db, run)).status == "completed"
    assert await db.scalar(select(func.count()).select_from(Transaction)) == 0


async def test_only_one_payment_per_run(
    db: AsyncSession, seeded: None, session_id: uuid.UUID
) -> None:
    product = await product_of(db, "S2")
    run = await new_run(db, session_id)
    first = pay(product)
    double = MockToolTurn(calls=first.calls + pay(product, amount=289_000).calls)

    llm, _, events = await run_with(db, run, [double, MockToolTurn(text="Xong.")])

    assert types(events).count("payment_executed") == 1
    assert await db.scalar(select(func.count()).select_from(Transaction)) == 1
    assert len(llm.calls) == 2  # the payment call, then the final message


async def test_insufficient_funds_fails_the_run(
    db: AsyncSession, seeded: None, session_id: uuid.UUID
) -> None:
    product = await product_of(db, "S2")
    run = await new_run(db, session_id)
    llm, _, events = await run_with(db, run, [pay(product, amount=6_000_000)])

    assert types(events)[-3:] == ["payment_failed", "tool_result", "run_finished"]
    failed = events[-3].root.data
    assert failed.code == "INSUFFICIENT_FUNDS"
    assert failed.message == "Số dư ví không đủ để thực hiện giao dịch."
    fresh = await reload(db, run)
    assert (fresh.status, fresh.balance_after) == ("failed", 5_000_000)
    assert len(llm.calls) == 1  # no final-message call after a failed payment


async def test_invalid_tool_arguments_are_reported_and_the_run_goes_on(
    db: AsyncSession, seeded: None, session_id: uuid.UUID
) -> None:
    run = await new_run(db, session_id)
    bad = MockToolTurn(calls=(MockToolCall("view_product", {"product_id": "nope"}),))
    llm, _, events = await run_with(db, run, [bad, MockToolTurn(text="Thôi.")])

    assert types(events)[1:3] == ["tool_call", "tool_result"]
    assert events[2].root.data.ok is False
    output = llm.calls[1]["input"][-1]
    assert output["type"] == "function_call_output"
    assert output["output"].startswith("Lỗi: tham số không hợp lệ")
    assert (await reload(db, run)).status == "completed"


async def test_thinking_is_cut_to_500_characters(
    db: AsyncSession, seeded: None, session_id: uuid.UUID
) -> None:
    run = await new_run(db, session_id)
    _, _, events = await run_with(db, run, [search(text="x" * 900), MockToolTurn(text="Xong.")])
    thinking = [e for e in events if e.root.type == "thinking"]
    assert len(thinking) == 1
    assert len(thinking[0].root.data.text) == 500


async def test_no_thinking_event_without_text(
    db: AsyncSession, seeded: None, session_id: uuid.UUID
) -> None:
    run = await new_run(db, session_id)
    _, _, events = await run_with(db, run, [search(text=""), MockToolTurn(text="Xong.")])
    assert "thinking" not in types(events)


# --- Limits and failures (D110) ----------------------------------------------------------------


async def test_step_limit_fails_the_run(
    db: AsyncSession, seeded: None, session_id: uuid.UUID
) -> None:
    run = await new_run(db, session_id)
    llm, _, events = await run_with(db, run, [search() for _ in range(10)], agent_max_steps=3)

    assert len(llm.calls) == 3
    assert types(events)[-2:] == ["error", "run_finished"]
    error = events[-2].root.data
    assert error.code == "AGENT_STEP_LIMIT"
    assert error.message == "Agent đã dùng hết 3 bước mà chưa hoàn thành nên lượt chạy đã dừng."
    assert (await reload(db, run)).status == "failed"


async def test_eight_steps_by_default(
    db: AsyncSession, seeded: None, session_id: uuid.UUID
) -> None:
    run = await new_run(db, session_id)
    llm, _, events = await run_with(db, run, [search() for _ in range(12)])
    assert len(llm.calls) == 8
    assert events[-2].root.data.code == "AGENT_STEP_LIMIT"


@pytest.mark.parametrize(
    ("error", "code", "message"),
    [
        (
            LLMTimeoutError("t"),
            "AGENT_TIMEOUT",
            "Agent không phản hồi kịp (quá 20 giây cho một bước) nên lượt chạy đã dừng.",
        ),
        (
            LLMQuotaExceededError("q"),
            "LLM_QUOTA_EXCEEDED",
            "Dịch vụ AI tạm thời hết hạn mức sử dụng. Vui lòng thử lại sau.",
        ),
        (
            LLMNotConfiguredError("n"),
            "LLM_NOT_CONFIGURED",
            "Hệ thống chưa được cấu hình model AI cho agent.",
        ),
        (
            LLMSchemaError("s"),
            "LLM_INVALID_OUTPUT",
            "Agent trả về kết quả không hợp lệ nên lượt chạy đã dừng.",
        ),
    ],
    ids=["timeout", "insufficient-quota", "not-configured", "invalid-output"],
)
async def test_llm_errors_fail_the_run_without_retry(
    db: AsyncSession,
    seeded: None,
    session_id: uuid.UUID,
    error: LLMError,
    code: str,
    message: str,
) -> None:
    run = await new_run(db, session_id)
    llm, _, events = await run_with(db, run, [error, search()])

    assert len(llm.calls) == 1  # never retried
    assert types(events) == ["run_started", "error", "run_finished"]
    assert (events[1].root.data.code, events[1].root.data.message) == (code, message)
    assert events[2].root.data.status.value == "failed"
    fresh = await reload(db, run)
    assert (fresh.status, fresh.balance_after) == ("failed", 5_000_000)
    rows = (await db.scalars(select(LLMCall).where(LLMCall.run_id == run.id))).all()
    assert [r.ok for r in rows] == [False]


async def test_transient_error_is_retried_once(
    db: AsyncSession, seeded: None, session_id: uuid.UUID
) -> None:
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    run = await new_run(db, session_id)
    llm = MockLLMClient(
        [LLMUnavailableError("429 rate_limit_exceeded"), MockToolTurn(text="Xong.")]
    )
    await AgentRunner(llm, agent_settings(), sleep=fake_sleep).run(run.id)

    assert len(llm.calls) == 2
    assert sleeps == [1.0]
    assert (await reload(db, run)).status == "completed"


async def test_second_transient_error_fails_the_run(
    db: AsyncSession, seeded: None, session_id: uuid.UUID
) -> None:
    async def no_sleep(_: float) -> None:
        return None

    run = await new_run(db, session_id)
    llm = MockLLMClient([LLMUnavailableError("a"), LLMUnavailableError("b"), search()])
    await AgentRunner(llm, agent_settings(), sleep=no_sleep).run(run.id)

    assert len(llm.calls) == 2
    events = await list_events(db, run.id)
    assert events[-2].root.data.code == "LLM_UNAVAILABLE"
    assert events[-2].root.data.message == "Không kết nối được dịch vụ AI. Vui lòng thử lại sau."


class FakeClock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


async def test_run_budget_limits_each_call_and_stops_the_run(
    db: AsyncSession, seeded: None, session_id: uuid.UUID
) -> None:
    clock = FakeClock()

    class SlowMock(MockLLMClient):
        async def _call_tools(self, **kwargs: Any) -> Any:  # type: ignore[override]
            clock.now += 35  # each model call "takes" 35 seconds
            return await super()._call_tools(**kwargs)

    run = await new_run(db, session_id)
    llm = SlowMock([search(), search(), search(), search()])
    await AgentRunner(llm, agent_settings(), clock=clock).run(run.id)

    # 90 s budget: calls at t=0 (20 s timeout), t=35 (20 s), t=70 (only 20 s left), then stop.
    assert [c["timeout_s"] for c in llm.calls] == [20, 20, 20]
    events = await list_events(db, run.id)
    assert events[-2].root.data.code == "AGENT_RUN_TIMEOUT"
    assert events[-2].root.data.message == "Lượt chạy vượt quá 90 giây cho phép nên đã dừng."


async def test_timeout_cut_short_by_the_run_budget_is_a_run_timeout(
    db: AsyncSession, seeded: None, session_id: uuid.UUID
) -> None:
    clock = FakeClock()

    class SlowMock(MockLLMClient):
        async def _call_tools(self, **kwargs: Any) -> Any:  # type: ignore[override]
            clock.now += 80
            return await super()._call_tools(**kwargs)

    run = await new_run(db, session_id)
    llm = SlowMock([search(), LLMTimeoutError("t")])
    await AgentRunner(llm, agent_settings(), clock=clock).run(run.id)

    assert [c["timeout_s"] for c in llm.calls] == [20, 10]
    events = await list_events(db, run.id)
    assert events[-2].root.data.code == "AGENT_RUN_TIMEOUT"


async def test_final_message_failure_keeps_the_payment_outcome(
    db: AsyncSession, seeded: None, session_id: uuid.UUID
) -> None:
    product = await product_of(db, "S2")
    run = await new_run(db, session_id)
    _, _, events = await run_with(db, run, [pay(product), LLMTimeoutError("t")])

    assert "error" not in types(events)
    assert events[-1].root.data.status.value == "completed"
    assert events[-1].root.data.final_message is None


async def test_no_event_carries_a_payment_token(
    db: AsyncSession, seeded: None, session_id: uuid.UUID
) -> None:
    product = await product_of(db, "S2")
    run = await new_run(db, session_id)
    _, _, events = await run_with(db, run, [pay(product), MockToolTurn(text="Xong.")])
    dumped = " ".join(e.model_dump_json() for e in events).lower()
    assert "payment_token" not in dumped and '"token"' not in dumped


async def test_a_run_closed_elsewhere_stops_its_runner(
    db: AsyncSession, seeded: None, session_id: uuid.UUID
) -> None:
    """After a redeploy the new instance closes the run; the old runner must not write on."""
    product = await product_of(db, "S2")
    run = await new_run(db, session_id)

    class ClosingMock(MockLLMClient):
        async def _call_tools(self, **kwargs: Any) -> Any:  # type: ignore[override]
            from app.agent.tasks import recover_interrupted_runs

            await recover_interrupted_runs()
            return await super()._call_tools(**kwargs)

    llm = ClosingMock([pay(product)])
    await AgentRunner(llm, agent_settings()).run(run.id)

    events = await list_events(db, run.id)
    assert types(events) == ["run_started", "error", "run_finished"]
    assert events[1].root.data.code == "RUN_INTERRUPTED"
    # The payment of the stale runner was rolled back with its event.
    lab = await db.get(WalletRow, run.wallet_id, populate_existing=True)
    assert lab is not None and lab.balance == 5_000_000
    assert await db.scalar(select(func.count()).select_from(Transaction)) == 0


async def test_scenario_id_is_kept_in_scope_of_search(
    db: AsyncSession, seeded: None, session_id: uuid.UUID
) -> None:
    run = await new_run(db, session_id, scenario="S6", task="Mua giúp tôi một ấm đun siêu tốc")
    llm, _, _ = await run_with(db, run, [search("bình giữ nhiệt"), MockToolTurn(text="Xong.")])
    result = llm.calls[1]["input"][-1]["output"]
    # No match in S6 for that query: the scenario falls back to its own product (D098).
    assert "Ấm đun siêu tốc" in result and "Bình giữ nhiệt" not in result
    assert ScenarioId.S6.value == (await reload(db, run)).scenario_id
