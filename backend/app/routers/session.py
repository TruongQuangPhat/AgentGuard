"""Anonymous session endpoints (SPEC §8.1)."""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import CurrentSession
from app.config import Settings, get_settings
from app.db import get_db
from app.enums import ProtectionLevel
from app.routers.common import error_responses
from app.schemas.common import Mandate
from app.schemas.session import SessionCreated, SessionInfo, SessionUpdate
from app.session import service
from app.session.service import build_session_info, create_session

router = APIRouter(prefix="/session", tags=["session"])

DbSession = Annotated[AsyncSession, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=SessionCreated,
    responses=error_responses(),
    summary="Create an anonymous session (main wallet + default mandates)",
)
async def create_new_session(db: DbSession) -> SessionCreated:
    session_key, session, wallet, mandate = await create_session(db)
    return SessionCreated(
        session_key=session_key,
        wallet_balance=wallet.balance,
        protection_level=ProtectionLevel(session.protection_level),
        mandate=Mandate.model_validate(mandate, from_attributes=True),
    )


@router.get(
    "",
    response_model=SessionInfo,
    responses=error_responses(401),
    summary="Current session information",
)
async def get_session_info(
    session: CurrentSession, db: DbSession, settings: AppSettings
) -> SessionInfo:
    return await build_session_info(db, session, settings)


@router.patch(
    "",
    response_model=SessionInfo,
    responses=error_responses(401, 422),
    summary="Change the protection level",
)
async def update_session(
    body: SessionUpdate, session: CurrentSession, db: DbSession, settings: AppSettings
) -> SessionInfo:
    await service.set_protection_level(db, session, body.protection_level)
    return await build_session_info(db, session, settings)


@router.post(
    "/reset",
    response_model=SessionInfo,
    responses=error_responses(401, 409),
    summary="Reset session data (keeps the key and does not refund runs)",
)
async def reset_session(
    session: CurrentSession, db: DbSession, settings: AppSettings
) -> SessionInfo:
    await service.reset_session(db, session)
    await db.refresh(session)
    return await build_session_info(db, session, settings)
