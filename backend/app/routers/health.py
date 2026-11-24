"""Public health check with a light database query (SPEC §15, used by UptimeRobot)."""

import asyncio
import logging

from fastapi import APIRouter
from sqlalchemy import text

from app.db import get_sessionmaker
from app.errors import AppError, ErrorCode
from app.routers.common import error_responses
from app.schemas.health import HealthStatus

logger = logging.getLogger(__name__)
router = APIRouter(tags=["health"])

DB_CHECK_TIMEOUT_S = 5.0


@router.get(
    "/health",
    response_model=HealthStatus,
    responses=error_responses(503),
    summary="Health check (queries the database)",
)
async def health() -> HealthStatus:
    # Engine creation is inside the try block too: a misconfigured DATABASE_URL must report
    # 503, not 500.
    try:
        async with get_sessionmaker()() as db:
            await asyncio.wait_for(db.execute(text("SELECT 1")), timeout=DB_CHECK_TIMEOUT_S)
    except Exception as exc:
        logger.error("Health check failed: database unreachable (%s)", type(exc).__name__)
        raise AppError(ErrorCode.SERVICE_UNAVAILABLE) from exc
    return HealthStatus(status="ok", db="ok")
