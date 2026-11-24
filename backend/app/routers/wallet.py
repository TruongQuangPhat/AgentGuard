"""Simulated wallet endpoints (SPEC §8.3). Logic lands in P1/P3.

The unguarded path used by `guard_enabled=false` runs is internal only (SPEC §10.4) and is
never exposed as an endpoint.
"""

from fastapi import APIRouter, Depends

from app.auth import get_current_session
from app.routers.common import error_responses, not_implemented
from app.schemas.wallet import WalletExecuteRequest, WalletExecuteResult, WalletInfo

router = APIRouter(
    prefix="/wallet",
    tags=["wallet"],
    dependencies=[Depends(get_current_session)],
)


@router.get(
    "",
    response_model=WalletInfo,
    responses=error_responses(401),
    summary="Main wallet balance and the 20 most recent transactions",
)
async def get_wallet() -> WalletInfo:
    not_implemented()


@router.post(
    "/execute",
    response_model=WalletExecuteResult,
    responses=error_responses(401, 403, 404, 409, 422),
    summary="Execute an allowed or approved intent with its payment token",
)
async def execute_payment(body: WalletExecuteRequest) -> WalletExecuteResult:
    not_implemented()
