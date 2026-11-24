"""Bearer authentication with the anonymous `session_key` (SPEC §6, §8.0).

Only the SHA-256 hash of the key is stored. The key has 256 bits of entropy, so a fast hash
is sufficient and lets us look the session up by hash.
"""

import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import get_db
from app.errors import AppError, ErrorCode
from app.models import Session

SESSION_KEY_BYTES = 32
MAX_KEY_LENGTH = 256
LAST_SEEN_RESOLUTION = timedelta(minutes=1)

bearer_scheme = HTTPBearer(
    auto_error=False,
    scheme_name="SessionKey",
    description="The `session_key` returned once by `POST /session`.",
)


def generate_session_key() -> str:
    return secrets.token_urlsafe(SESSION_KEY_BYTES)


def hash_session_key(session_key: str) -> str:
    return hashlib.sha256(session_key.encode()).hexdigest()


async def get_current_session(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> Session:
    if credentials is None or not credentials.credentials:
        raise AppError(ErrorCode.UNAUTHORIZED)
    key = credentials.credentials
    if len(key) > MAX_KEY_LENGTH:
        raise AppError(ErrorCode.UNAUTHORIZED)

    session = await db.scalar(select(Session).where(Session.key_hash == hash_session_key(key)))
    if session is None:
        raise AppError(ErrorCode.UNAUTHORIZED)

    now = datetime.now(UTC)
    if now - session.last_seen_at >= LAST_SEEN_RESOLUTION:
        await db.execute(update(Session).where(Session.id == session.id).values(last_seen_at=now))
        await db.commit()
        session.last_seen_at = now
    return session


CurrentSession = Annotated[Session, Depends(get_current_session)]
