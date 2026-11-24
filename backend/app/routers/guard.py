"""AgentGuard API, the main product (SPEC §8.2). Logic lands in P3/P4."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status

from app.auth import get_current_session
from app.enums import IntentStatus
from app.routers.common import error_responses, not_implemented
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
async def parse_mandate(body: MandateParseRequest) -> MandateParseResponse:
    not_implemented()


@router.post(
    "/mandates",
    status_code=status.HTTP_201_CREATED,
    response_model=Mandate,
    responses=error_responses(401, 422),
    summary="Confirm a mandate; the previous user mandate is revoked",
)
async def create_mandate(body: MandateCreate) -> Mandate:
    not_implemented()


@router.get(
    "/mandates/active",
    response_model=Mandate,
    responses=error_responses(401),
    summary="Active user mandate",
)
async def get_active_mandate() -> Mandate:
    not_implemented()


@router.post(
    "/payment-intents",
    response_model=PaymentIntentDecision,
    responses=error_responses(401, 404, 422, 429),
    summary="Check a payment request; returns ALLOW / ASK / BLOCK with HTTP 200",
)
async def create_payment_intent(body: PaymentIntentCreate) -> PaymentIntentDecision:
    not_implemented()


@router.get(
    "/payment-intents",
    response_model=PaymentIntentList,
    responses=error_responses(401, 422),
    summary="Payment intents of the session, newest first",
)
async def list_payment_intents(
    status_filter: Annotated[IntentStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> PaymentIntentList:
    not_implemented()


@router.get(
    "/payment-intents/{intent_id}",
    response_model=PaymentIntentDetail,
    responses=error_responses(401, 404, 422),
    summary="Payment intent detail (never contains a payment token)",
)
async def get_payment_intent(intent_id: UUID) -> PaymentIntentDetail:
    not_implemented()


@router.post(
    "/payment-intents/{intent_id}/approval",
    response_model=ApprovalResult,
    responses=error_responses(401, 404, 409, 422),
    summary="Approve or reject an intent waiting for approval",
)
async def approve_payment_intent(intent_id: UUID, body: ApprovalRequest) -> ApprovalResult:
    not_implemented()
