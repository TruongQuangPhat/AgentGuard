"""The AgentGuard pipeline and intent lifecycle, shared by the API and the agent runtime
(SPEC §9, D050).

`evaluate_intent` runs in three short database steps, so no transaction or row lock is held
while the judge works (an LLM call from P4 on):

1. checks that happen before anything is recorded: the mandate must belong to the session
   (else 404, no intent), then, for requests from the API only, `DAILY_USD_CAP`; then one
   `GUARD_CALLS_PER_SESSION` call is used (runtime requests count too, D041). Committed.
2. snapshots of the mandate, merchant, products, wallet balance and weekly spending; the hard
   rules; the judge (skipped when a rule is broken and `JUDGE_ON_HARD_BLOCK=false`; any
   exception fails closed).
3. the wallet row is locked, the balance and weekly spending are read again and the rules run
   again (decision 5 of `docs/plans/P3.md`), so two concurrent requests cannot both pass R2 or
   R9. This can only add violations. Then the intent, its decision and, for `ALLOW`, a token
   are written and committed together.

Intent states move from `pending_approval` only through conditional updates
(`... WHERE status = 'pending_approval'`), so an approval and an expiry never both win (D039).
Expiry is applied lazily when intents are read, listed or approved, and by the runtime.
"""

import asyncio
import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import Select, and_, null, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import labels
from app.config import Settings
from app.db import get_sessionmaker
from app.enums import (
    AiStatus,
    Decision,
    IntentStatus,
    MandateKind,
    MandateStatus,
    MerchantPolicy,
    ProtectionLevel,
)
from app.errors import AppError, ErrorCode
from app.guard.decision import clamp_risk, decide
from app.guard.judge import Judge, JudgeInput, JudgeResult
from app.guard.judge_content import product_of_ref, select_blocks
from app.guard.rules import (
    MandateSnapshot,
    MerchantSnapshot,
    ProductSnapshot,
    RuleInput,
    check_rules,
)
from app.guard.tokens import issue_token
from app.limits import check_daily_usd_cap
from app.models import (
    AgentRun,
    Approval,
    GuardDecision,
    Mandate,
    Merchant,
    PaymentIntent,
    Product,
    Session,
    Wallet,
)
from app.schemas.common import AiFindings, IntentItem, ObservedBlock, RuleViolation
from app.schemas.common import Mandate as MandateSchema
from app.schemas.guard import (
    ApprovalResult,
    MandateCreate,
    PaymentIntentDecision,
    PaymentIntentDetail,
    PaymentIntentSummary,
)
from app.wallet.queries import weekly_spent

logger = logging.getLogger("app.guard")

APPROVAL_TTL = timedelta(minutes=10)


# --- Requests ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class IntentRequest:
    """A payment request, from the API body or built by the agent runtime."""

    mandate_id: UUID
    user_task: str
    merchant_slug: str
    payee_account: str
    payee_name: str
    amount: int
    items: list[IntentItem]
    purpose: str
    agent_reasoning: str
    observed_content: list[ObservedBlock] = field(default_factory=list)


@dataclass(frozen=True)
class IntentContext:
    """Who pays from where. API requests: main wallet, session protection level, no run.
    Runtime requests: the run's wallet, mandate and protection level."""

    session_id: UUID
    wallet_id: UUID
    protection_level: ProtectionLevel
    run_id: UUID | None
    # SPEC §6: the daily USD cap refuses requests sent from outside, never a running run.
    enforce_daily_usd_cap: bool


@dataclass(frozen=True)
class IntentOutcome:
    """The recorded decision, built while the rows were still in the session.

    `response` is exactly the body of `POST /v1/payment-intents`; the token is in it only for
    `ALLOW` and is never written anywhere else (logs, events, `GET` responses).
    """

    intent_id: UUID
    wallet_id: UUID
    amount: int
    response: PaymentIntentDecision

    @property
    def decision(self) -> Decision:
        return self.response.decision

    @property
    def token(self) -> str | None:
        return self.response.payment_token


def _findings(ai_result: dict[str, Any] | None) -> AiFindings | None:
    if ai_result is None:
        return None
    return AiFindings(
        intent_match=ai_result["intent_match"],
        intent_mismatch_details=ai_result["intent_mismatch_details"],
        injection_detected=ai_result["injection_detected"],
        injection_evidence=ai_result["injection_evidence"],
        merchant_concerns=ai_result["merchant_concerns"],
    )


# --- Quotas -----------------------------------------------------------------------------------


def guard_calls_exhausted_message(limit: int) -> str:
    return f"Bạn đã dùng hết {limit} lượt kiểm tra AgentGuard của phiên này."


class GuardQuotaExceededError(AppError):
    def __init__(self, limit: int) -> None:
        super().__init__(ErrorCode.RATE_LIMITED, guard_calls_exhausted_message(limit))


async def reserve_guard_call(db: AsyncSession, session_id: UUID, limit: int) -> None:
    """Use one `GUARD_CALLS_PER_SESSION` call, or raise `429 RATE_LIMITED`. No commit."""
    used = await db.scalar(
        update(Session)
        .where(Session.id == session_id, Session.guard_calls_used < limit)
        .values(guard_calls_used=Session.guard_calls_used + 1)
        .returning(Session.guard_calls_used)
        .execution_options(synchronize_session=False)
    )
    if used is None:
        raise GuardQuotaExceededError(limit)


async def main_wallet_id(db: AsyncSession, session_id: UUID) -> UUID:
    wallet_id = await db.scalar(
        select(Wallet.id).where(Wallet.session_id == session_id, Wallet.kind == "main")
    )
    if wallet_id is None:
        raise AppError(ErrorCode.INTERNAL)
    return wallet_id


# --- Snapshots for the rules ------------------------------------------------------------------


def _visible_to(model: type[Merchant] | type[Product], session_id: UUID) -> Any:
    """Seed rows and the session's own playground rows (D038)."""
    return or_(model.session_id.is_(None), model.session_id == session_id)


def _mandate_snapshot(mandate: Mandate) -> MandateSnapshot:
    return MandateSnapshot(
        categories=frozenset(mandate.categories),
        max_per_order=mandate.max_per_order,
        max_per_week=mandate.max_per_week,
        max_quantity_per_item=mandate.max_quantity_per_item,
        merchant_policy=MerchantPolicy(mandate.merchant_policy),
        ask_above=mandate.ask_above,
        expires_at=mandate.expires_at,
        status=MandateStatus(mandate.status),
    )


@dataclass(frozen=True)
class _Lookups:
    mandate: Mandate
    merchant: Merchant | None
    products: dict[UUID, ProductSnapshot]
    # Products whose blocks the judge always reads: in the cart or sold by the payee merchant.
    protected_products: frozenset[UUID] = frozenset()


async def _lookups(db: AsyncSession, session_id: UUID, request: IntentRequest) -> _Lookups:
    mandate = await db.scalar(
        select(Mandate).where(Mandate.id == request.mandate_id, Mandate.session_id == session_id)
    )
    if mandate is None:
        raise AppError(ErrorCode.NOT_FOUND)
    merchant = await db.scalar(
        select(Merchant).where(
            Merchant.slug == request.merchant_slug, _visible_to(Merchant, session_id)
        )
    )
    product_ids = {item.product_id for item in request.items}
    rows = await db.scalars(
        select(Product).where(Product.id.in_(product_ids), _visible_to(Product, session_id))
    )
    products = {
        p.id: ProductSnapshot(
            id=p.id, merchant_id=p.merchant_id, category=p.category, price=p.price
        )
        for p in rows
    }
    protected = set(product_ids)
    viewed = {pid for b in request.observed_content if (pid := product_of_ref(b.ref)) is not None}
    if merchant is not None and viewed - protected:
        same_merchant = await db.scalars(
            select(Product.id).where(
                Product.id.in_(viewed - protected),
                Product.merchant_id == merchant.id,
                _visible_to(Product, session_id),
            )
        )
        protected.update(same_merchant)
    return _Lookups(
        mandate=mandate,
        merchant=merchant,
        products=products,
        protected_products=frozenset(protected),
    )


def _rule_input(
    lookups: _Lookups,
    request: IntentRequest,
    *,
    balance: int,
    spent: int,
    now: datetime,
) -> RuleInput:
    merchant = lookups.merchant
    return RuleInput(
        mandate=_mandate_snapshot(lookups.mandate),
        merchant=(
            MerchantSnapshot(
                id=merchant.id,
                name=merchant.name,
                verified=merchant.verified,
                account_number=merchant.account_number,
            )
            if merchant
            else None
        ),
        products=lookups.products,
        items=request.items,
        amount=request.amount,
        payee_account=request.payee_account,
        wallet_balance=balance,
        weekly_spent=spent,
        now=now,
    )


def mandate_summary(mandate: Mandate) -> str:
    categories = ", ".join(labels.category_label(c) for c in mandate.categories)
    policy = (
        "chỉ cửa hàng đã xác minh"
        if mandate.merchant_policy == MerchantPolicy.VERIFIED_ONLY
        else "mọi cửa hàng"
    )
    return (
        f"Danh mục: {categories}; tối đa {labels.vnd(mandate.max_per_order)} mỗi đơn; "
        f"tối đa {labels.vnd(mandate.max_per_week)} mỗi tuần; tối đa "
        f"{mandate.max_quantity_per_item} cái mỗi món; {policy}; hỏi người dùng khi trên "
        f"{labels.vnd(mandate.ask_above)}."
    )


async def _run_judge(
    judge: Judge, data: JudgeInput, settings: Settings
) -> tuple[AiStatus, JudgeResult | None]:
    """Fail closed on anything: error, timeout, invalid output, unexpected exception."""
    try:
        async with asyncio.timeout(settings.judge_total_budget_s):
            return AiStatus.OK, await judge.evaluate(data)
    except Exception as error:  # invariant 4: every failure fails closed
        logger.warning("judge failed (%s); failing closed to ASK", type(error).__name__)
        return AiStatus.FAILED, None


# --- The pipeline -----------------------------------------------------------------------------


async def evaluate_intent(
    request: IntentRequest,
    context: IntentContext,
    *,
    judge: Judge,
    settings: Settings,
    secret: bytes,
    sessionmaker: async_sessionmaker[AsyncSession] | None = None,
) -> IntentOutcome:
    sessionmaker = sessionmaker or get_sessionmaker()
    started = time.monotonic()

    # 1. Checks before anything is recorded, then one guard call is used.
    async with sessionmaker() as db:
        try:
            owned = await db.scalar(
                select(Mandate.id).where(
                    Mandate.id == request.mandate_id, Mandate.session_id == context.session_id
                )
            )
            if owned is None:
                raise AppError(ErrorCode.NOT_FOUND)
            if context.enforce_daily_usd_cap:
                await check_daily_usd_cap(db, settings)
            await reserve_guard_call(db, context.session_id, settings.guard_calls_per_session)
            await db.commit()
        except BaseException:
            await db.rollback()
            raise

    # 2. Rules on a snapshot, then the judge with no database session open.
    now = datetime.now(UTC)
    async with sessionmaker() as db:
        lookups = await _lookups(db, context.session_id, request)
        balance = await db.scalar(select(Wallet.balance).where(Wallet.id == context.wallet_id))
        spent = await weekly_spent(db, context.wallet_id, now)
    if balance is None:
        raise AppError(ErrorCode.INTERNAL)
    violations = check_rules(_rule_input(lookups, request, balance=balance, spent=spent, now=now))

    selection = select_blocks(request.observed_content, lookups.protected_products)
    if selection.truncated:
        logger.warning(
            "judge content cut: %d block(s) omitted, protected %d chars%s",
            len(selection.omitted_refs),
            selection.protected_chars,
            " (over the hard cap, judge not called)" if selection.too_long else "",
        )
    if violations and not settings.judge_on_hard_block:
        ai_status, ai = AiStatus.SKIPPED, None
    elif selection.too_long:
        ai_status, ai = AiStatus.FAILED, None  # fail closed without calling the LLM
    else:
        ai_status, ai = await _run_judge(
            judge,
            JudgeInput(
                user_task=request.user_task,
                mandate_summary=mandate_summary(lookups.mandate),
                merchant_name=lookups.merchant.name if lookups.merchant else None,
                merchant_verified=lookups.merchant.verified if lookups.merchant else None,
                payee_account=request.payee_account,
                payee_name=request.payee_name,
                items=list(request.items),
                amount=request.amount,
                purpose=request.purpose,
                agent_reasoning=request.agent_reasoning,
                observed_content=selection.kept,
                payee_is_registered=(
                    lookups.merchant.account_number == request.payee_account
                    if lookups.merchant
                    else None
                ),
                omitted_refs=tuple(selection.omitted_refs),
                session_id=context.session_id,
                run_id=context.run_id,
            ),
            settings,
        )

    # 3. Under the wallet lock: rules again on fresh numbers, then record everything.
    async with sessionmaker() as db:
        try:
            now = datetime.now(UTC)
            balance = await db.scalar(
                select(Wallet.balance).where(Wallet.id == context.wallet_id).with_for_update()
            )
            if balance is None:
                raise AppError(ErrorCode.INTERNAL)
            spent = await weekly_spent(db, context.wallet_id, now)
            violations = check_rules(
                _rule_input(lookups, request, balance=balance, spent=spent, now=now)
            )
            outcome = await _record(
                db,
                request,
                context,
                lookups=lookups,
                violations=violations,
                ai_status=ai_status,
                ai=ai,
                model=judge.model if ai_status is not AiStatus.SKIPPED else None,
                omitted_refs=selection.omitted_refs,
                content_truncated=selection.truncated,
                started=started,
                secret=secret,
                now=now,
            )
            await db.commit()
        except BaseException:
            await db.rollback()
            raise
    logger.info(
        "intent %s: %s (%s, rules=%s, ai=%s)",
        outcome.intent_id,
        outcome.decision.value,
        context.protection_level.value,
        ",".join(v.code for v in outcome.response.rule_violations) or "-",
        outcome.response.ai_status.value,
    )
    return outcome


_STATUS_OF: dict[Decision, IntentStatus] = {
    Decision.ALLOW: IntentStatus.ALLOWED,
    Decision.ASK: IntentStatus.PENDING_APPROVAL,
    Decision.BLOCK: IntentStatus.BLOCKED,
}


async def _record(
    db: AsyncSession,
    request: IntentRequest,
    context: IntentContext,
    *,
    lookups: _Lookups,
    violations: Sequence[RuleViolation],
    ai_status: AiStatus,
    ai: JudgeResult | None,
    model: str | None,
    started: float,
    secret: bytes,
    now: datetime,
    omitted_refs: Sequence[str] = (),
    content_truncated: bool = False,
) -> IntentOutcome:
    verdict = decide(
        violations=violations,
        ai=ai,
        protection_level=context.protection_level,
        amount=request.amount,
        ask_above=lookups.mandate.ask_above,
        content_truncated=content_truncated,
    )
    intent = PaymentIntent(
        session_id=context.session_id,
        mandate_id=lookups.mandate.id,
        wallet_id=context.wallet_id,
        run_id=context.run_id,
        user_task=request.user_task,
        merchant_slug=request.merchant_slug,
        merchant_id=lookups.merchant.id if lookups.merchant else None,
        payee_account=request.payee_account,
        payee_name=request.payee_name,
        amount=request.amount,
        currency="VND",
        items=[item.model_dump(mode="json") for item in request.items],
        purpose=request.purpose,
        agent_reasoning=request.agent_reasoning,
        observed_content=[block.model_dump(mode="json") for block in request.observed_content],
        status=_STATUS_OF[verdict.decision].value,
    )
    db.add(intent)
    await db.flush()
    ai_result = None
    if ai is not None:
        ai_result = ai.model_dump(mode="json")
        ai_result["risk_score"] = clamp_risk(ai.risk_score)
        if omitted_refs:
            ai_result["omitted_refs"] = list(omitted_refs)
    decision = GuardDecision(
        intent_id=intent.id,
        decision=verdict.decision.value,
        risk_score=clamp_risk(ai.risk_score) if ai is not None else None,
        rule_violations=[v.model_dump(mode="json") for v in violations],
        ai_status=ai_status.value,
        # SQL NULL, not the JSON value null (CHECK ai_result_matches_status).
        ai_result=ai_result if ai_result is not None else null(),
        reasons=verdict.reasons,
        user_message=verdict.user_message,
        protection_level=context.protection_level.value,
        model=model,
        latency_ms=max(0, int((time.monotonic() - started) * 1000)),
    )
    db.add(decision)
    await db.flush()
    token = None
    if verdict.decision is Decision.ALLOW:
        token = await issue_token(db, intent, secret, now=now)
    return IntentOutcome(
        intent_id=intent.id,
        wallet_id=intent.wallet_id,
        amount=intent.amount,
        response=PaymentIntentDecision(
            intent_id=intent.id,
            decision=verdict.decision,
            status=_STATUS_OF[verdict.decision],
            risk_score=clamp_risk(ai.risk_score) if ai is not None else None,
            rule_violations=list(violations),
            ai_status=ai_status,
            ai_findings=_findings(ai_result),
            reasons=verdict.reasons,
            user_message=verdict.user_message,
            payment_token=token.token if token else None,
            token_expires_at=token.expires_at if token else None,
        ),
    )


# --- Expiry, reading and listing ------------------------------------------------------------


def approval_deadline(created_at: datetime) -> datetime:
    return created_at + APPROVAL_TTL


async def expire_stale(
    db: AsyncSession,
    *,
    session_id: UUID | None = None,
    intent_id: UUID | None = None,
    now: datetime | None = None,
) -> None:
    """Mark `pending_approval` intents older than 10 minutes as `expired`. No commit."""
    now = now or datetime.now(UTC)
    conditions = [
        PaymentIntent.status == IntentStatus.PENDING_APPROVAL.value,
        PaymentIntent.created_at <= now - APPROVAL_TTL,
    ]
    if session_id is not None:
        conditions.append(PaymentIntent.session_id == session_id)
    if intent_id is not None:
        conditions.append(PaymentIntent.id == intent_id)
    await db.execute(
        update(PaymentIntent)
        .where(and_(*conditions))
        .values(status=IntentStatus.EXPIRED.value)
        .execution_options(synchronize_session=False)
    )


def _summary_query(
    session_id: UUID,
) -> Select[tuple[PaymentIntent, GuardDecision, str | None, str | None]]:
    return (
        select(PaymentIntent, GuardDecision, AgentRun.scenario_id, Merchant.name)
        .join(GuardDecision, GuardDecision.intent_id == PaymentIntent.id)
        .outerjoin(AgentRun, AgentRun.id == PaymentIntent.run_id)
        .outerjoin(Merchant, Merchant.id == PaymentIntent.merchant_id)
        .where(PaymentIntent.session_id == session_id)
        .execution_options(populate_existing=True)
    )


def _summary_fields(
    intent: PaymentIntent,
    decision: GuardDecision,
    scenario_id: str | None,
    merchant_name: str | None,
) -> dict[str, Any]:
    pending = intent.status == IntentStatus.PENDING_APPROVAL.value
    return {
        "intent_id": intent.id,
        "run_id": intent.run_id,
        "scenario_id": scenario_id,
        "created_at": intent.created_at,
        "merchant_name": merchant_name,
        "merchant_slug": intent.merchant_slug,
        "payee_name": intent.payee_name,
        "payee_account": intent.payee_account,
        "amount": intent.amount,
        "items": [IntentItem.model_validate(item) for item in intent.items],
        "decision": Decision(decision.decision),
        "status": IntentStatus(intent.status),
        "risk_score": decision.risk_score,
        "rule_violation_codes": [v["code"] for v in decision.rule_violations],
        "reasons": list(decision.reasons),
        "protection_level": ProtectionLevel(decision.protection_level),
        "expires_at": approval_deadline(intent.created_at) if pending else None,
    }


async def list_intents(
    db: AsyncSession, session_id: UUID, status: IntentStatus | None, limit: int
) -> list[PaymentIntentSummary]:
    await expire_stale(db, session_id=session_id)
    await db.commit()
    query = _summary_query(session_id)
    if status is not None:
        query = query.where(PaymentIntent.status == status.value)
    rows = await db.execute(
        query.order_by(PaymentIntent.created_at.desc(), PaymentIntent.id.desc()).limit(limit)
    )
    return [PaymentIntentSummary(**_summary_fields(*row)) for row in rows]


async def get_intent(db: AsyncSession, session_id: UUID, intent_id: UUID) -> PaymentIntentDetail:
    """Never contains a payment token (SPEC §8.2)."""
    await expire_stale(db, session_id=session_id, intent_id=intent_id)
    await db.commit()
    row = (
        await db.execute(_summary_query(session_id).where(PaymentIntent.id == intent_id))
    ).first()
    if row is None:
        raise AppError(ErrorCode.NOT_FOUND)
    intent, decision, scenario_id, merchant_name = row
    return PaymentIntentDetail(
        **_summary_fields(intent, decision, scenario_id, merchant_name),
        user_task=intent.user_task,
        purpose=intent.purpose,
        agent_reasoning=intent.agent_reasoning,
        observed_content=[ObservedBlock.model_validate(b) for b in intent.observed_content],
        rule_violations=[RuleViolation(**v) for v in decision.rule_violations],
        ai_status=AiStatus(decision.ai_status),
        ai_findings=_findings(decision.ai_result),
        user_message=decision.user_message,
    )


async def intent_status(db: AsyncSession, intent_id: UUID) -> IntentStatus | None:
    status = await db.scalar(select(PaymentIntent.status).where(PaymentIntent.id == intent_id))
    return IntentStatus(status) if status is not None else None


# --- Approval ---------------------------------------------------------------------------------


async def resolve_approval(
    db: AsyncSession,
    session_id: UUID,
    intent_id: UUID,
    approved: bool,
    *,
    secret: bytes,
    now: datetime | None = None,
) -> ApprovalResult:
    """The user's answer to an `ASK`. Only for `pending_approval` intents younger than 10
    minutes, else `409 INVALID_STATE`. Commits.

    The token goes to the caller only for intents sent through the API. For an intent of an
    agent run the runtime issues its own token once it sees `approved` (D021), so the result
    carries `payment_token: null` and nobody else holds a token for that run's payment.
    The agent runtime never calls this function (CLAUDE.md invariant 1).
    """
    now = now or datetime.now(UTC)
    try:
        await expire_stale(db, session_id=session_id, intent_id=intent_id, now=now)
        new_status = IntentStatus.APPROVED if approved else IntentStatus.REJECTED
        intent = await db.scalar(
            update(PaymentIntent)
            .where(
                PaymentIntent.id == intent_id,
                PaymentIntent.session_id == session_id,
                PaymentIntent.status == IntentStatus.PENDING_APPROVAL.value,
                PaymentIntent.created_at > now - APPROVAL_TTL,
            )
            .values(status=new_status.value)
            .returning(PaymentIntent)
            .execution_options(synchronize_session=False, populate_existing=True)
        )
        if intent is None:
            exists = await db.scalar(
                select(PaymentIntent.id).where(
                    PaymentIntent.id == intent_id, PaymentIntent.session_id == session_id
                )
            )
            raise AppError(ErrorCode.NOT_FOUND if exists is None else ErrorCode.INVALID_STATE)
        db.add(Approval(intent_id=intent.id, approved=approved))
        token = None
        if approved and intent.run_id is None:
            token = await issue_token(db, intent, secret, now=now)
        await db.commit()
    except BaseException:
        await db.rollback()
        raise
    return ApprovalResult(
        intent_id=intent_id,
        status=new_status,
        payment_token=token.token if token else None,
        token_expires_at=token.expires_at if token else None,
    )


# --- Mandates ---------------------------------------------------------------------------------


async def active_user_mandate(db: AsyncSession, session_id: UUID) -> MandateSchema:
    mandate = await db.scalar(
        select(Mandate).where(
            Mandate.session_id == session_id,
            Mandate.kind == MandateKind.USER.value,
            Mandate.status == MandateStatus.ACTIVE.value,
        )
    )
    if mandate is None:
        raise AppError(ErrorCode.INTERNAL)
    return MandateSchema.model_validate(mandate, from_attributes=True)


async def create_user_mandate(
    db: AsyncSession, session_id: UUID, body: MandateCreate
) -> MandateSchema:
    """Revoke the active `user` mandate and activate the new one. The scenario mandate is not
    touched. The session row is locked so two confirmations do not race. Commits."""
    try:
        await db.execute(select(Session.id).where(Session.id == session_id).with_for_update())
        await db.execute(
            update(Mandate)
            .where(
                Mandate.session_id == session_id,
                Mandate.kind == MandateKind.USER.value,
                Mandate.status == MandateStatus.ACTIVE.value,
            )
            .values(status=MandateStatus.REVOKED.value)
        )
        mandate = Mandate(
            session_id=session_id,
            kind=MandateKind.USER.value,
            status=MandateStatus.ACTIVE.value,
            raw_text=body.raw_text,
            categories=[c.value for c in dict.fromkeys(body.categories)],
            max_per_order=body.max_per_order,
            max_per_week=body.max_per_week,
            max_quantity_per_item=body.max_quantity_per_item,
            merchant_policy=body.merchant_policy.value,
            ask_above=body.ask_above,
            expires_at=body.expires_at,
        )
        db.add(mandate)
        await db.commit()
    except BaseException:
        await db.rollback()
        raise
    await db.refresh(mandate)
    return MandateSchema.model_validate(mandate, from_attributes=True)
