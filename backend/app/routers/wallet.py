"""Simulated wallet endpoints (SPEC §8.3).

The unguarded path used by `guard_enabled=false` runs is internal only (SPEC §10.4) and is
never exposed as an endpoint. `POST /wallet/execute` verifies the payment token before
anything else; until P3 the verifier is a stub that refuses every token (501).
"""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import CurrentSession
from app.db import get_db
from app.guard.tokens import verify_token
from app.routers.common import error_responses
from app.schemas.common import Transaction
from app.schemas.wallet import WalletExecuteRequest, WalletExecuteResult, WalletInfo
from app.session.service import get_main_wallet
from app.wallet.queries import recent_transactions, weekly_spent

router = APIRouter(prefix="/wallet", tags=["wallet"])

DbSession = Annotated[AsyncSession, Depends(get_db)]


@router.get(
    "",
    response_model=WalletInfo,
    responses=error_responses(401),
    summary="Main wallet balance and the 20 most recent transactions",
)
async def get_wallet(session: CurrentSession, db: DbSession) -> WalletInfo:
    wallet = await get_main_wallet(db, session)
    transactions = await recent_transactions(db, wallet.id)
    return WalletInfo(
        balance=wallet.balance,
        weekly_spent=await weekly_spent(db, wallet.id, datetime.now(UTC)),
        transactions=[Transaction.model_validate(t, from_attributes=True) for t in transactions],
    )


@router.post(
    "/execute",
    response_model=WalletExecuteResult,
    responses=error_responses(401, 403, 404, 409, 422),
    summary="Execute an allowed or approved intent with its payment token",
)
async def execute_payment(
    body: WalletExecuteRequest, session: CurrentSession
) -> WalletExecuteResult:
    verify_token(body.payment_token, session_id=session.id, intent_id=body.intent_id)
