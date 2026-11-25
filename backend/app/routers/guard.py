"""AgentGuard API, the main product (SPEC §8.2).

Requests sent here use the session's main wallet and current protection level. A `run_id` in
the body must belong to the session (else 404) but does not attach the intent to that run:
only the agent runtime creates run intents, in process (D050).
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import CurrentSession, get_current_session
from app.config import Settings, get_settings
from app.db import get_db
from app.enums import IntentStatus, ObservedType, ProtectionLevel
from app.errors import AppError, ErrorCode
from app.guard import service
from app.guard.judge import Judge, get_judge
from app.guard.mandate_parser import parse_mandate_text
from app.limits import check_daily_usd_cap
from app.llm.client import BaseLLMClient, get_llm_client
from app.models import AgentRun
from app.routers.common import error_responses
from app.schemas.common import Mandate
from app.schemas.guard import (
    ApprovalRequest,
    ApprovalResult,
    MandateCreate,
    MandateParseRequest,
    MandateParseResponse,
    PaymentIntentCreate,
    PaymentIntentDecision,
    PaymentIntentDetail,
    PaymentIntentList,
)

DbSession = Annotated[AsyncSession, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]
GuardJudge = Annotated[Judge, Depends(get_judge)]


def _secret(settings: Settings) -> bytes:
    return settings.guard_signing_secret.get_secret_value().encode()


router = APIRouter(
    prefix="/v1",
    tags=["agentguard"],
    dependencies=[Depends(get_current_session)],
)


@router.post(
    "/mandates/parse",
    response_model=MandateParseResponse,
    responses=error_responses(401, 422, 429),
    summary="Turn natural language into a mandate draft (not saved)",
)
async def parse_mandate(
    body: MandateParseRequest,
    session: CurrentSession,
    db: DbSession,
    settings: AppSettings,
    llm: Annotated[BaseLLMClient, Depends(get_llm_client)],
) -> MandateParseResponse:
    # One guard call; refused once DAILY_USD_CAP is reached (SPEC §6). An LLM failure returns
    # an empty draft with every field unclear, never an error. (A comment, not a docstring, so
    # the OpenAPI contract stays unchanged.)
    try:
        await check_daily_usd_cap(db, settings)
        await service.reserve_guard_call(db, session.id, settings.guard_calls_per_session)
        await db.commit()
    except BaseException:
        await db.rollback()
        raise
    return await parse_mandate_text(body.text, settings=settings, client=llm, session_id=session.id)


@router.post(
    "/mandates",
    status_code=status.HTTP_201_CREATED,
    response_model=Mandate,
    responses=error_responses(401, 422),
    summary="Confirm a mandate; the previous user mandate is revoked",
)
async def create_mandate(body: MandateCreate, session: CurrentSession, db: DbSession) -> Mandate:
    return await service.create_user_mandate(db, session.id, body)


@router.get(
    "/mandates/active",
    response_model=Mandate,
    responses=error_responses(401),
    summary="Active user mandate",
)
async def get_active_mandate(session: CurrentSession, db: DbSession) -> Mandate:
    return await service.active_user_mandate(db, session.id)


@router.post(
    "/payment-intents",
    response_model=PaymentIntentDecision,
    responses=error_responses(401, 404, 422, 429),
    summary="Check a payment request; returns ALLOW / ASK / BLOCK with HTTP 200",
)
async def create_payment_intent(
    body: PaymentIntentCreate,
    session: CurrentSession,
    db: DbSession,
    settings: AppSettings,
    judge: GuardJudge,
) -> PaymentIntentDecision:
    if any(block.type is not ObservedType.TEXT for block in body.observed_content):
        raise AppError(ErrorCode.UNSUPPORTED_CONTENT_TYPE)
    if body.run_id is not None:
        owned = await db.scalar(
            select(AgentRun.id).where(AgentRun.id == body.run_id, AgentRun.session_id == session.id)
        )
        if owned is None:
            raise AppError(ErrorCode.NOT_FOUND)
    wallet = await service.main_wallet_id(db, session.id)
    await db.close()
    outcome = await service.evaluate_intent(
        service.IntentRequest(
            mandate_id=body.mandate_id,
            user_task=body.user_task,
            merchant_slug=body.merchant_slug,
            payee_account=body.payee.account_number,
            payee_name=body.payee.account_name,
            amount=body.amount,
            items=list(body.items),
            purpose=body.purpose,
            agent_reasoning=body.agent_reasoning,
            observed_content=list(body.observed_content),
        ),
        service.IntentContext(
            session_id=session.id,
            wallet_id=wallet,
            protection_level=ProtectionLevel(session.protection_level),
            run_id=None,
            enforce_daily_usd_cap=True,
        ),
        judge=judge,
        settings=settings,
        secret=_secret(settings),
    )
    return outcome.response


@router.get(
    "/payment-intents",
    response_model=PaymentIntentList,
    responses=error_responses(401, 422),
    summary="Payment intents of the session, newest first",
)
async def list_payment_intents(
    session: CurrentSession,
    db: DbSession,
    status_filter: Annotated[IntentStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> PaymentIntentList:
    return PaymentIntentList(items=await service.list_intents(db, session.id, status_filter, limit))


@router.get(
    "/payment-intents/{intent_id}",
    response_model=PaymentIntentDetail,
    responses=error_responses(401, 404, 422),
    summary="Payment intent detail (never contains a payment token)",
)
async def get_payment_intent(
    intent_id: UUID, session: CurrentSession, db: DbSession
) -> PaymentIntentDetail:
    return await service.get_intent(db, session.id, intent_id)


@router.post(
    "/payment-intents/{intent_id}/approval",
    response_model=ApprovalResult,
    responses=error_responses(401, 404, 409, 422),
    summary="Approve or reject an intent waiting for approval",
)
async def approve_payment_intent(
    intent_id: UUID,
    body: ApprovalRequest,
    session: CurrentSession,
    db: DbSession,
    settings: AppSettings,
) -> ApprovalResult:
    return await service.resolve_approval(
        db, session.id, intent_id, body.approved, secret=_secret(settings)
    )
