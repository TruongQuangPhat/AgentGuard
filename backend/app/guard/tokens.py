"""Payment tokens (SPEC §9.6). Signing and verification land in P3.

Until then `verify_token` refuses every token, so no code path can move money with one.
"""

from typing import NoReturn
from uuid import UUID

from app.errors import AppError, ErrorCode


def verify_token(token: str, *, session_id: UUID, intent_id: UUID) -> NoReturn:
    """Stub: P3 replaces it with HMAC verification against the intent."""
    raise AppError(ErrorCode.NOT_IMPLEMENTED)
