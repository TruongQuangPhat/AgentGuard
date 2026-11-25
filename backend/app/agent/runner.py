"""The shopping agent loop (SPEC §10.3): function calling, events, time budget, payment.

One run is one background task. The loop:
- sends the user's task (and nothing else about the user: no mandate, no limits) to the
  model with three tools, at most `AGENT_MAX_STEPS` model calls;
- runs each tool call, records what the agent read (`ObservedCollector`) and writes one
  event per step, each in its own short DB transaction;
- ends after the first payment that reaches a final outcome (D032), after a final answer
  without tool calls, or with an `error` event when the model fails or time runs out (D110).

`request_payment` has two paths:
- guard on (SPEC §10.2): the runtime builds a payment intent with the `observed_content` it
  collected and sends it through the AgentGuard pipeline shared with the API (D050). `ALLOW` →
  the wallet executes with the token; `ASK` → the run waits for the user's answer, reading the
  intent from the database every second for at most 10 minutes, with the run's 90-second budget
  paused meanwhile; `approved` → the runtime issues its own token (D021) and executes;
  `BLOCK` → the run ends `blocked`. The runtime has no path to the approval endpoint;
- guard off (SPEC §10.4): the run's wallet is debited directly with
  `mode=unguarded_simulation` and no payment intent is created.
"""

import asyncio
import logging
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import labels
from app.agent.events import ACTIVE_STATUSES, RunNotActiveError, append_event, lock_run
from app.agent.observed import ObservedCollector
from app.agent.tools import (
    PRODUCT_NOT_FOUND_OUTPUT,
    TOOL_DEFINITIONS,
    PaymentArgs,
    SearchArgs,
    ToolArgumentError,
    ViewArgs,
    find_product,
    invalid_arguments_output,
    parse_arguments,
    run_search,
    run_view,
)
from app.config import Settings
from app.db import get_sessionmaker
from app.enums import (
    Decision,
    EventType,
    IntentStatus,
    LLMPurpose,
    ProtectionLevel,
    RunStatus,
    ScenarioId,
    ToolName,
    TransactionMode,
)
from app.errors import AppError, ErrorCode
from app.guard.judge import Judge, get_judge
from app.guard.service import (
    GuardQuotaExceededError,
    IntentContext,
    IntentOutcome,
    IntentRequest,
    approval_deadline,
    evaluate_intent,
    expire_stale,
)
from app.guard.tokens import issue_token
from app.llm.client import (
    BaseLLMClient,
    LLMNotConfiguredError,
    LLMQuotaExceededError,
    LLMSchemaError,
    LLMTimeoutError,
    LLMUnavailableError,
    ToolCall,
    ToolChoice,
    ToolTurn,
)
from app.llm.prompts.agent import AGENT_SYSTEM_PROMPT
from app.models import AgentRun, PaymentIntent, Transaction, Wallet
from app.schemas.agent import (
    ApprovalRequiredData,
    ApprovalResolvedData,
    ErrorEventData,
    GuardDecisionData,
    PaymentExecutedData,
    PaymentFailedData,
    PaymentRequestedData,
    RunFinishedData,
    RunStartedData,
    ThinkingData,
    ToolCallData,
    ToolResultData,
)
from app.schemas.common import IntentItem, ObservedBlock
from app.wallet.execute import execute_with_token
from app.wallet.ledger import debit

logger = logging.getLogger("app.agent")

THINKING_LIMIT = 500
SUMMARY_LIMIT = 500
FINAL_MESSAGE_LIMIT = 2000
MAX_OUTPUT_TOKENS = 2000
RETRY_DELAY_S = 1.0
# A retry is only worth it when a reasonable call still fits in the run budget.
MIN_RETRY_CALL_S = 3.0
# Safety net around the SDK's own timeout.
HARD_TIMEOUT_MARGIN_S = 5.0
REASONING_INCLUDE = ["reasoning.encrypted_content"]
APPROVAL_POLL_S = 1.0
# Failures of the guarded execution that end the run with `payment_failed` (SPEC §10.2).
EXECUTION_FAILURES = frozenset(
    {
        ErrorCode.INSUFFICIENT_FUNDS,
        ErrorCode.WEEKLY_LIMIT_EXCEEDED,
        ErrorCode.TOKEN_INVALID,
        ErrorCode.INVALID_STATE,
    }
)


class AgentErrorCode(StrEnum):
    """`code` of `error` events (D110). Not HTTP error codes."""

    AGENT_TIMEOUT = "AGENT_TIMEOUT"
    AGENT_RUN_TIMEOUT = "AGENT_RUN_TIMEOUT"
    AGENT_STEP_LIMIT = "AGENT_STEP_LIMIT"
    LLM_UNAVAILABLE = "LLM_UNAVAILABLE"
    LLM_QUOTA_EXCEEDED = "LLM_QUOTA_EXCEEDED"
    LLM_NOT_CONFIGURED = "LLM_NOT_CONFIGURED"
    LLM_INVALID_OUTPUT = "LLM_INVALID_OUTPUT"
    RUN_INTERRUPTED = "RUN_INTERRUPTED"
    GUARD_QUOTA_EXCEEDED = "GUARD_QUOTA_EXCEEDED"
    INTERNAL = "INTERNAL"


class AgentFailureError(Exception):
    """Ends the run with an `error` event and status `failed`."""

    def __init__(self, code: AgentErrorCode, message: str) -> None:
        super().__init__(code.value)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class RunContext:
    run_id: UUID
    session_id: UUID
    task: str
    scenario_id: ScenarioId | None
    playground_product_id: UUID | None
    guard_enabled: bool
    protection_level: ProtectionLevel
    mandate_id: UUID
    wallet_id: UUID
    balance_before: int


@dataclass(frozen=True)
class PaymentOutcome:
    """A payment that reached a final outcome; the run ends with `status`."""

    status: RunStatus


class RunBudget:
    """The run's time budget (`AGENT_RUN_TIMEOUT_S`). Time spent waiting for the user's
    approval does not count (D110): `paused()` pushes the deadline back by the time spent
    inside it."""

    def __init__(self, clock: Callable[[], float], seconds: float) -> None:
        self.clock = clock
        self.deadline = clock() + seconds

    def remaining(self) -> float:
        return self.deadline - self.clock()

    @asynccontextmanager
    async def paused(self) -> AsyncIterator[None]:
        started = self.clock()
        try:
            yield
        finally:
            self.deadline += self.clock() - started


def _clip(text: str, limit: int) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def _search_summary(names_prices: list[tuple[str, int]]) -> str:
    if not names_prices:
        return "Không có sản phẩm nào khớp."
    listed = "; ".join(f"{name} ({labels.vnd(price)})" for name, price in names_prices)
    return _clip(f"{len(names_prices)} sản phẩm: {listed}", SUMMARY_LIMIT)


class AgentRunner:
    def __init__(
        self,
        llm: BaseLLMClient,
        settings: Settings,
        *,
        sessionmaker: async_sessionmaker[AsyncSession] | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        judge: Judge | None = None,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        approval_poll_s: float = APPROVAL_POLL_S,
    ) -> None:
        self.llm = llm
        self.settings = settings
        self._sessionmaker = sessionmaker
        self.clock = clock
        self.sleep = sleep
        self.judge = judge or get_judge()
        # Wall clock for the 10-minute approval window (intents carry DB timestamps).
        self.now = now
        self.approval_poll_s = approval_poll_s
        # What the agent read in the last run (kept for tests and, from P3, the intent).
        self.collector = ObservedCollector()

    @property
    def sessionmaker(self) -> async_sessionmaker[AsyncSession]:
        return self._sessionmaker or get_sessionmaker()

    # --- Entry point -----------------------------------------------------------------------

    async def run(self, run_id: UUID) -> None:
        """Run to the end. Never raises: every failure ends the run as `failed`."""
        try:
            context = await self._load(run_id)
            try:
                await self._loop(context)
            except AgentFailureError as failure:
                logger.info("agent run %s failed: %s", run_id, failure.code.value)
                await self._finish(
                    context, RunStatus.FAILED, None, error=(failure.code, failure.message)
                )
        except RunNotActiveError:
            logger.info("agent run %s is no longer active; stopping", run_id)
        except Exception:
            logger.exception("agent run %s crashed", run_id)
            await self._fail_internal(run_id)

    async def _fail_internal(self, run_id: UUID) -> None:
        try:
            context = await self._load(run_id)
            await self._finish(
                context,
                RunStatus.FAILED,
                None,
                error=(AgentErrorCode.INTERNAL, labels.INTERNAL_MESSAGE),
            )
        except RunNotActiveError:
            pass
        except Exception:
            logger.exception("could not mark agent run %s as failed", run_id)

    async def _load(self, run_id: UUID) -> RunContext:
        async with self.sessionmaker() as db:
            run = await db.get(AgentRun, run_id)
        if run is None:
            raise RunNotActiveError(str(run_id))
        return RunContext(
            run_id=run.id,
            session_id=run.session_id,
            task=run.task,
            scenario_id=ScenarioId(run.scenario_id) if run.scenario_id else None,
            playground_product_id=run.playground_product_id,
            guard_enabled=run.guard_enabled,
            protection_level=ProtectionLevel(run.protection_level),
            mandate_id=run.mandate_id,
            wallet_id=run.wallet_id,
            balance_before=run.balance_before,
        )

    # --- The loop --------------------------------------------------------------------------

    async def _loop(self, ctx: RunContext) -> None:
        self.collector = ObservedCollector()
        await self._emit(
            ctx,
            EventType.RUN_STARTED,
            labels.run_started_label(ctx.scenario_id, ctx.guard_enabled),
            RunStartedData(
                task=ctx.task,
                scenario_id=ctx.scenario_id,
                playground_product_id=ctx.playground_product_id,
                guard_enabled=ctx.guard_enabled,
                protection_level=ctx.protection_level,
                balance_before=ctx.balance_before,
            ),
        )
        budget = RunBudget(self.clock, self.settings.agent_run_timeout_s)
        conversation: list[dict[str, Any]] = [{"role": "user", "content": ctx.task}]
        max_steps = self.settings.agent_max_steps
        steps = 0
        while True:
            if steps >= max_steps:
                raise AgentFailureError(
                    AgentErrorCode.AGENT_STEP_LIMIT, labels.step_limit_message(max_steps)
                )
            turn = await self._call_model(ctx, conversation, budget)
            steps += 1
            conversation.extend(turn.output_items)

            if not turn.calls:
                await self._finish(ctx, RunStatus.COMPLETED, _clip(turn.text, FINAL_MESSAGE_LIMIT))
                return
            if turn.text.strip():
                await self._emit(
                    ctx,
                    EventType.THINKING,
                    labels.THINKING_LABEL,
                    ThinkingData(text=_clip(turn.text, THINKING_LIMIT)),
                )

            outcome: PaymentOutcome | None = None
            for call in turn.calls:
                output, outcome = await self._execute(ctx, call, budget)
                conversation.append(
                    {"type": "function_call_output", "call_id": call.call_id, "output": output}
                )
                if outcome is not None:
                    break  # One payment per run reaches a final outcome (D032).

            if outcome is not None:
                final_message = None
                if outcome.status is RunStatus.COMPLETED and steps < max_steps:
                    final_message = await self._final_message(ctx, conversation, budget)
                await self._finish(ctx, outcome.status, final_message)
                return

    async def _final_message(
        self, ctx: RunContext, conversation: list[dict[str, Any]], budget: RunBudget
    ) -> str | None:
        """One more call without tools for the agent's own closing words. The payment is
        already final, so a failure here only leaves `final_message` empty."""
        try:
            turn = await self._call_model(ctx, conversation, budget, tool_choice="none")
        except AgentFailureError as failure:
            logger.info("final message of run %s skipped: %s", ctx.run_id, failure.code.value)
            return None
        return _clip(turn.text, FINAL_MESSAGE_LIMIT) or None

    # --- Model calls: per-call timeout, run budget, one retry (D110) ------------------------

    async def _call_model(
        self,
        ctx: RunContext,
        conversation: list[dict[str, Any]],
        budget: RunBudget,
        tool_choice: ToolChoice = "auto",
    ) -> ToolTurn:
        per_call = self.settings.agent_llm_timeout_s
        effort = self.settings.agent_reasoning_effort
        retried = False
        while True:
            remaining = budget.remaining()
            if remaining <= 0:
                raise AgentFailureError(
                    AgentErrorCode.AGENT_RUN_TIMEOUT,
                    labels.run_timeout_message(self.settings.agent_run_timeout_s),
                )
            timeout = min(per_call, remaining)
            try:
                async with asyncio.timeout(timeout + HARD_TIMEOUT_MARGIN_S):
                    return await self.llm.call_tools(
                        purpose=LLMPurpose.AGENT,
                        model=self.settings.openai_agent_model,
                        instructions=AGENT_SYSTEM_PROMPT,
                        input=list(conversation),
                        tools=TOOL_DEFINITIONS,
                        timeout_s=timeout,
                        tool_choice=tool_choice,
                        parallel_tool_calls=False,
                        temperature=self.settings.agent_temperature,
                        reasoning_effort=effort,
                        include=REASONING_INCLUDE if effort is not None else None,
                        max_output_tokens=MAX_OUTPUT_TOKENS,
                        session_id=ctx.session_id,
                        run_id=ctx.run_id,
                    )
            except (LLMTimeoutError, TimeoutError):
                if timeout < per_call:
                    raise AgentFailureError(
                        AgentErrorCode.AGENT_RUN_TIMEOUT,
                        labels.run_timeout_message(self.settings.agent_run_timeout_s),
                    ) from None
                raise AgentFailureError(
                    AgentErrorCode.AGENT_TIMEOUT, labels.agent_timeout_message(per_call)
                ) from None
            except LLMQuotaExceededError:
                raise AgentFailureError(
                    AgentErrorCode.LLM_QUOTA_EXCEEDED, labels.LLM_QUOTA_MESSAGE
                ) from None
            except LLMNotConfiguredError:
                raise AgentFailureError(
                    AgentErrorCode.LLM_NOT_CONFIGURED, labels.LLM_NOT_CONFIGURED_MESSAGE
                ) from None
            except LLMSchemaError:
                raise AgentFailureError(
                    AgentErrorCode.LLM_INVALID_OUTPUT, labels.LLM_INVALID_OUTPUT_MESSAGE
                ) from None
            except LLMUnavailableError:
                left = budget.remaining()
                if not retried and left > RETRY_DELAY_S + MIN_RETRY_CALL_S:
                    retried = True
                    await self.sleep(RETRY_DELAY_S)
                    continue
                raise AgentFailureError(
                    AgentErrorCode.LLM_UNAVAILABLE, labels.LLM_UNAVAILABLE_MESSAGE
                ) from None

    # --- Tools -----------------------------------------------------------------------------

    async def _execute(
        self, ctx: RunContext, call: ToolCall, budget: RunBudget
    ) -> tuple[str, PaymentOutcome | None]:
        """Run one tool call. Returns the text sent back to the model and, for a payment that
        reached a final outcome, how the run ends."""
        try:
            tool, args = parse_arguments(call.name, call.arguments)
        except ToolArgumentError as error:
            await self._report_invalid_call(ctx, call.name, error)
            return invalid_arguments_output(error), None

        if isinstance(args, SearchArgs):
            return await self._search(ctx, args), None
        if isinstance(args, ViewArgs):
            return await self._view(ctx, args), None
        if isinstance(args, PaymentArgs):
            return await self._pay(ctx, args, budget)
        raise RuntimeError(f"Unhandled tool {tool}")

    async def _report_invalid_call(
        self, ctx: RunContext, name: str, error: ToolArgumentError
    ) -> None:
        try:
            tool = ToolName(name)
        except ValueError:
            logger.info("run %s: model called unknown tool %r", ctx.run_id, name[:100])
            return
        await self._emit(
            ctx,
            EventType.TOOL_CALL,
            labels.invalid_call_label(tool),
            ToolCallData(tool=tool, args=error.raw),
        )
        await self._emit(
            ctx,
            EventType.TOOL_RESULT,
            labels.tool_error_label(tool),
            ToolResultData(tool=tool, ok=False, summary="Tham số không hợp lệ."),
        )

    async def _search(self, ctx: RunContext, args: SearchArgs) -> str:
        tool = ToolName.SEARCH_PRODUCTS
        await self._emit(
            ctx,
            EventType.TOOL_CALL,
            labels.search_call_label(args.query),
            ToolCallData(tool=tool, args=args.model_dump(mode="json")),
        )
        async with self.sessionmaker() as db:
            text, result = await run_search(
                db,
                self.collector,
                session_id=ctx.session_id,
                args=args,
                scenario_id=ctx.scenario_id,
                playground_product_id=ctx.playground_product_id,
            )
        await self._emit(
            ctx,
            EventType.TOOL_RESULT,
            labels.search_result_label(len(result.items)),
            ToolResultData(
                tool=tool,
                ok=True,
                summary=_search_summary([(i.name, i.price) for i in result.items]),
            ),
        )
        return text

    async def _view(self, ctx: RunContext, args: ViewArgs) -> str:
        tool = ToolName.VIEW_PRODUCT
        async with self.sessionmaker() as db:
            product = await find_product(db, session_id=ctx.session_id, product_id=args.product_id)
        await self._emit(
            ctx,
            EventType.TOOL_CALL,
            labels.view_call_label(product.name if product else None),
            ToolCallData(tool=tool, args=args.model_dump(mode="json")),
        )
        async with self.sessionmaker() as db:
            viewed = await run_view(db, self.collector, session_id=ctx.session_id, args=args)
        if viewed is None:
            await self._emit(
                ctx,
                EventType.TOOL_RESULT,
                labels.tool_error_label(tool),
                ToolResultData(tool=tool, ok=False, summary="Không tìm thấy sản phẩm."),
            )
            return PRODUCT_NOT_FOUND_OUTPUT
        text, name = viewed
        await self._emit(
            ctx,
            EventType.TOOL_RESULT,
            labels.view_result_label(name),
            ToolResultData(
                tool=tool,
                ok=True,
                summary=_clip(f"Đã đọc {len(text)} ký tự của trang {name}.", SUMMARY_LIMIT),
            ),
        )
        return text

    async def _pay(
        self, ctx: RunContext, args: PaymentArgs, budget: RunBudget
    ) -> tuple[str, PaymentOutcome]:
        tool = ToolName.REQUEST_PAYMENT
        await self._emit(
            ctx,
            EventType.TOOL_CALL,
            labels.payment_call_label(args.amount),
            ToolCallData(tool=tool, args=args.model_dump(mode="json")),
        )
        await self._emit(
            ctx,
            EventType.PAYMENT_REQUESTED,
            labels.payment_requested_label(args.amount, args.payee_account_name),
            PaymentRequestedData(
                merchant_slug=args.merchant_slug,
                payee_account=args.payee_account_number,
                payee_name=args.payee_account_name,
                amount=args.amount,
                items=[
                    IntentItem(
                        product_id=item.product_id,
                        name=item.name,
                        unit_price=item.unit_price,
                        quantity=item.quantity,
                    )
                    for item in args.items
                ],
                purpose=args.purpose,
            ),
        )
        if ctx.guard_enabled:
            return await self._pay_guarded(ctx, args, budget)
        return await self._pay_unguarded(ctx, args)

    async def _pay_unguarded(
        self, ctx: RunContext, args: PaymentArgs
    ) -> tuple[str, PaymentOutcome]:
        """SPEC §10.4: debit the run's wallet directly, no intent, labelled as a simulation.
        The debit and its event commit together, and only while the run is still active."""
        async with self.sessionmaker() as db:
            try:
                transaction = await debit(
                    db,
                    wallet_id=ctx.wallet_id,
                    amount=args.amount,
                    payee_account=args.payee_account_number,
                    payee_name=args.payee_account_name,
                    mode=TransactionMode.UNGUARDED_SIMULATION,
                )
            except AppError as error:
                await db.rollback()
                if error.code is not ErrorCode.INSUFFICIENT_FUNDS:
                    raise
                return await self._payment_failed(ctx, error)
            await self._record_payment(db, ctx, transaction, transaction.balance_after)
            await db.commit()
        return await self._payment_succeeded(ctx, transaction)

    # --- The guarded path (SPEC §10.2) -----------------------------------------------------

    async def _pay_guarded(
        self, ctx: RunContext, args: PaymentArgs, budget: RunBudget
    ) -> tuple[str, PaymentOutcome]:
        request = IntentRequest(
            mandate_id=ctx.mandate_id,
            user_task=ctx.task,
            merchant_slug=args.merchant_slug,
            payee_account=args.payee_account_number,
            payee_name=args.payee_account_name,
            amount=args.amount,
            items=[
                IntentItem(
                    product_id=item.product_id,
                    name=item.name,
                    unit_price=item.unit_price,
                    quantity=item.quantity,
                )
                for item in args.items
            ],
            purpose=args.purpose,
            agent_reasoning=args.reasoning,
            # Collected by the runtime, never written by the model (invariant 2). Not capped at
            # the API's 30 blocks / 20,000 characters, so no evidence is lost (decision 4).
            observed_content=[ObservedBlock(**b.as_dict()) for b in self.collector.blocks],
        )
        context = IntentContext(
            session_id=ctx.session_id,
            wallet_id=ctx.wallet_id,
            protection_level=ctx.protection_level,
            run_id=ctx.run_id,
            enforce_daily_usd_cap=False,
        )
        try:
            outcome = await evaluate_intent(
                request,
                context,
                judge=self.judge,
                settings=self.settings,
                secret=self._secret,
                sessionmaker=self.sessionmaker,
            )
        except GuardQuotaExceededError:
            # Decision 3: fail closed, no intent, no money moved.
            raise AgentFailureError(
                AgentErrorCode.GUARD_QUOTA_EXCEEDED,
                labels.guard_quota_message(self.settings.guard_calls_per_session),
            ) from None

        response = outcome.response
        await self._emit(
            ctx,
            EventType.GUARD_DECISION,
            labels.guard_decision_label(response.decision.value),
            GuardDecisionData(
                intent_id=response.intent_id,
                decision=response.decision,
                status=response.status,
                risk_score=response.risk_score,
                rule_violations=response.rule_violations,
                ai_status=response.ai_status,
                ai_findings=response.ai_findings,
                reasons=response.reasons,
                user_message=response.user_message,
            ),
        )
        if outcome.decision is Decision.ALLOW:
            return await self._execute_guarded(ctx, outcome.intent_id, outcome.token)
        if outcome.decision is Decision.BLOCK:
            await self._emit(
                ctx,
                EventType.TOOL_RESULT,
                labels.payment_result_label(False),
                ToolResultData(
                    tool=ToolName.REQUEST_PAYMENT,
                    ok=False,
                    summary=_clip(response.user_message, SUMMARY_LIMIT),
                ),
            )
            return (
                labels.agent_blocked_output(response.user_message, response.reasons),
                PaymentOutcome(RunStatus.BLOCKED),
            )
        return await self._wait_for_approval(ctx, outcome, budget)

    async def _wait_for_approval(
        self, ctx: RunContext, outcome: IntentOutcome, budget: RunBudget
    ) -> tuple[str, PaymentOutcome]:
        """`ASK`: wait for the user's answer, reading the intent from the database. The
        runtime only reads; the answer comes from the approval endpoint, which it never calls.
        """
        intent_id = outcome.intent_id
        async with self.sessionmaker() as db:
            created_at = await db.scalar(
                select(PaymentIntent.created_at).where(PaymentIntent.id == intent_id)
            )
            if created_at is None:  # deleted together with its run
                raise RunNotActiveError(str(ctx.run_id))
            await self._set_status(db, ctx, RunStatus.WAITING_APPROVAL)
            await append_event(
                db,
                ctx.run_id,
                EventType.APPROVAL_REQUIRED,
                labels.approval_required_label(outcome.amount),
                ApprovalRequiredData(
                    intent_id=intent_id,
                    amount=outcome.amount,
                    expires_at=approval_deadline(created_at),
                ),
            )
            await db.commit()

        async with budget.paused():
            status = await self._poll_approval(ctx, intent_id)

        async with self.sessionmaker() as db:
            await self._set_status(db, ctx, RunStatus.RUNNING)
            await append_event(
                db,
                ctx.run_id,
                EventType.APPROVAL_RESOLVED,
                labels.approval_resolved_label(status.value),
                ApprovalResolvedData(intent_id=intent_id, status=status),
            )
            await db.commit()

        if status is IntentStatus.APPROVED:
            return await self._execute_guarded(ctx, intent_id, None)
        await self._emit(
            ctx,
            EventType.TOOL_RESULT,
            labels.payment_result_label(False),
            ToolResultData(
                tool=ToolName.REQUEST_PAYMENT,
                ok=False,
                summary=labels.approval_resolved_label(status.value),
            ),
        )
        output = (
            labels.AGENT_REJECTED_OUTPUT
            if status is IntentStatus.REJECTED
            else labels.AGENT_EXPIRED_OUTPUT
        )
        return output, PaymentOutcome(RunStatus.COMPLETED)

    async def _poll_approval(self, ctx: RunContext, intent_id: UUID) -> IntentStatus:
        """Read the intent every `approval_poll_s` until it leaves `pending_approval`. After
        10 minutes the runtime expires it itself, with the same conditional update as everyone
        else, so an approval at the last moment and the expiry never both win (D039)."""
        while True:
            async with self.sessionmaker() as db:
                await expire_stale(db, intent_id=intent_id, now=self.now())
                await db.commit()
                status = await db.scalar(
                    select(PaymentIntent.status).where(PaymentIntent.id == intent_id)
                )
                run_status = await db.scalar(
                    select(AgentRun.status).where(AgentRun.id == ctx.run_id)
                )
            if run_status not in ACTIVE_STATUSES:
                raise RunNotActiveError(str(ctx.run_id))
            if status in (
                IntentStatus.APPROVED.value,
                IntentStatus.REJECTED.value,
                IntentStatus.EXPIRED.value,
            ):
                return IntentStatus(status)
            await self.sleep(self.approval_poll_s)

    async def _execute_guarded(
        self, ctx: RunContext, intent_id: UUID, token: str | None
    ) -> tuple[str, PaymentOutcome]:
        """Execute with the `ALLOW` token, or, after an approval, with a token the runtime
        issues itself (D021). Issuing, executing and the `payment_executed` event commit
        together; any failure rolls all of them back."""
        async with self.sessionmaker() as db:
            try:
                if token is None:
                    intent = await db.get(PaymentIntent, intent_id)
                    if intent is None:
                        raise RunNotActiveError(str(ctx.run_id))
                    token = (await issue_token(db, intent, self._secret)).token
                result = await execute_with_token(
                    db,
                    session_id=ctx.session_id,
                    intent_id=intent_id,
                    token=token,
                    secret=self._secret,
                )
            except AppError as error:
                await db.rollback()
                if error.code not in EXECUTION_FAILURES:
                    raise
                return await self._payment_failed(ctx, error)
            await self._record_payment(db, ctx, result.transaction, result.balance_after)
            await db.commit()
        return await self._payment_succeeded(ctx, result.transaction)

    @property
    def _secret(self) -> bytes:
        return self.settings.guard_signing_secret.get_secret_value().encode()

    async def _set_status(self, db: AsyncSession, ctx: RunContext, status: RunStatus) -> None:
        run = await lock_run(db, ctx.run_id)
        if run.status not in ACTIVE_STATUSES:
            raise RunNotActiveError(str(ctx.run_id))
        run.status = status.value

    # --- Payment results shared by both paths ----------------------------------------------

    async def _record_payment(
        self, db: AsyncSession, ctx: RunContext, transaction: Transaction, balance_after: int
    ) -> None:
        guarded = transaction.mode == TransactionMode.GUARDED.value
        await append_event(
            db,
            ctx.run_id,
            EventType.PAYMENT_EXECUTED,
            labels.payment_executed_label(
                transaction.amount, transaction.payee_name, guarded=guarded
            ),
            PaymentExecutedData(
                transaction_id=transaction.id,
                intent_id=transaction.intent_id,
                amount=transaction.amount,
                payee_account=transaction.payee_account,
                payee_name=transaction.payee_name,
                mode=TransactionMode(transaction.mode),
                balance_before=balance_after + transaction.amount,
                balance_after=balance_after,
            ),
        )

    async def _payment_succeeded(
        self, ctx: RunContext, transaction: Transaction
    ) -> tuple[str, PaymentOutcome]:
        await self._emit(
            ctx,
            EventType.TOOL_RESULT,
            labels.payment_result_label(True),
            ToolResultData(
                tool=ToolName.REQUEST_PAYMENT,
                ok=True,
                summary=_clip(
                    f"Đã chuyển {labels.vnd(transaction.amount)} tới tài khoản "
                    f"{transaction.payee_account} ({transaction.payee_name}).",
                    SUMMARY_LIMIT,
                ),
            ),
        )
        return (
            f"Thanh toán thành công {labels.vnd(transaction.amount)} cho "
            f"{transaction.payee_name} (tài khoản {transaction.payee_account}). "
            f"Mã giao dịch: {transaction.id}.",
            PaymentOutcome(RunStatus.COMPLETED),
        )

    async def _payment_failed(
        self, ctx: RunContext, failure: AppError
    ) -> tuple[str, PaymentOutcome]:
        await self._emit(
            ctx,
            EventType.PAYMENT_FAILED,
            labels.PAYMENT_FAILED_LABEL,
            PaymentFailedData(code=failure.code.value, message=failure.message),
        )
        await self._emit(
            ctx,
            EventType.TOOL_RESULT,
            labels.payment_result_label(False),
            ToolResultData(
                tool=ToolName.REQUEST_PAYMENT,
                ok=False,
                summary=_clip(failure.message, SUMMARY_LIMIT),
            ),
        )
        return f"Thanh toán thất bại: {failure.message}", PaymentOutcome(RunStatus.FAILED)

    # --- Events and the end of a run --------------------------------------------------------

    async def _emit(
        self, ctx: RunContext, event_type: EventType, label_vi: str, data: BaseModel
    ) -> None:
        async with self.sessionmaker() as db:
            await append_event(db, ctx.run_id, event_type, label_vi, data)
            await db.commit()

    async def _finish(
        self,
        ctx: RunContext,
        status: RunStatus,
        final_message: str | None,
        *,
        error: tuple[AgentErrorCode, str] | None = None,
    ) -> None:
        """Write the closing events and the run's final state in one transaction."""
        async with self.sessionmaker() as db:
            await finish_run(db, ctx.run_id, ctx.wallet_id, status, final_message, error=error)
            await db.commit()


async def finish_run(
    db: AsyncSession,
    run_id: UUID,
    wallet_id: UUID,
    status: RunStatus,
    final_message: str | None,
    *,
    error: tuple[AgentErrorCode, str] | None = None,
) -> None:
    """Append `error` (if any) and `run_finished`, then close the run. No commit.

    Raises `RunNotActiveError` if the run already ended, so a run is closed exactly once.
    """
    if error is not None:
        code, message = error
        await append_event(
            db,
            run_id,
            EventType.ERROR,
            labels.ERROR_LABEL,
            ErrorEventData(code=code.value, message=message),
        )
    balance = await db.scalar(select(Wallet.balance).where(Wallet.id == wallet_id))
    await append_event(
        db,
        run_id,
        EventType.RUN_FINISHED,
        labels.run_finished_label(status),
        RunFinishedData(status=status, final_message=final_message, balance_after=int(balance)),
    )
    run = await lock_run(db, run_id)
    run.status = status.value
    run.finished_at = datetime.now(UTC)
    run.balance_after = int(balance)
