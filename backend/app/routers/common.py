"""Helpers shared by routers: documented error responses and the P0 stub."""

from typing import Any, NoReturn

from app.errors import AppError, ErrorCode
from app.schemas.common import ErrorResponse

_DESCRIPTIONS: dict[int, str] = {
    401: "Missing or invalid `session_key` (UNAUTHORIZED).",
    403: "Invalid payment token (TOKEN_INVALID).",
    404: "Not found, or owned by another session (NOT_FOUND).",
    409: "Conflict with the current state (INVALID_STATE, RUN_IN_PROGRESS, INSUFFICIENT_FUNDS, WEEKLY_LIMIT_EXCEEDED).",
    422: "Invalid input (VALIDATION_ERROR, UNSUPPORTED_CONTENT_TYPE).",
    429: "Limit reached (RATE_LIMITED, DAILY_CAP_REACHED).",
    500: "Unexpected error (INTERNAL).",
    503: "A dependency is unavailable (SERVICE_UNAVAILABLE).",
}


ERROR_RESPONSE_REF = {"$ref": "#/components/schemas/ErrorResponse"}


def error_responses(*statuses: int, streaming: bool = False) -> dict[int | str, dict[str, Any]]:
    """OpenAPI `responses` entries that all use the common JSON error format.

    On a streaming route FastAPI would file `model` under `text/event-stream`, so the JSON
    content is spelled out instead (the schema is registered by the non-streaming routes).
    """
    if streaming:
        return {
            status: {
                "description": _DESCRIPTIONS[status],
                "content": {"application/json": {"schema": ERROR_RESPONSE_REF}},
            }
            for status in (*statuses, 500)
        }
    return {
        status: {"model": ErrorResponse, "description": _DESCRIPTIONS[status]}
        for status in (*statuses, 500)
    }


def not_implemented() -> NoReturn:
    """Placeholder for endpoints whose logic lands in a later phase (D078)."""
    raise AppError(ErrorCode.NOT_IMPLEMENTED)
