"""Common error format and exception handlers (SPEC §8.0).

Every error, including FastAPI's own validation errors, is returned as
`{"error": {"code": ..., "message": <Vietnamese>, "details": ...}}`.
"""

import logging
from enum import StrEnum
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger("app.errors")


class ErrorCode(StrEnum):
    UNAUTHORIZED = "UNAUTHORIZED"
    NOT_FOUND = "NOT_FOUND"
    METHOD_NOT_ALLOWED = "METHOD_NOT_ALLOWED"
    VALIDATION_ERROR = "VALIDATION_ERROR"
    UNSUPPORTED_CONTENT_TYPE = "UNSUPPORTED_CONTENT_TYPE"
    TOKEN_INVALID = "TOKEN_INVALID"  # noqa: S105 - error code, not a secret
    INVALID_STATE = "INVALID_STATE"
    RUN_IN_PROGRESS = "RUN_IN_PROGRESS"
    INSUFFICIENT_FUNDS = "INSUFFICIENT_FUNDS"
    WEEKLY_LIMIT_EXCEEDED = "WEEKLY_LIMIT_EXCEEDED"
    RATE_LIMITED = "RATE_LIMITED"
    DAILY_CAP_REACHED = "DAILY_CAP_REACHED"
    INTERNAL = "INTERNAL"
    NOT_IMPLEMENTED = "NOT_IMPLEMENTED"
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"


HTTP_STATUS: dict[ErrorCode, int] = {
    ErrorCode.UNAUTHORIZED: 401,
    ErrorCode.NOT_FOUND: 404,
    ErrorCode.METHOD_NOT_ALLOWED: 405,
    ErrorCode.VALIDATION_ERROR: 422,
    ErrorCode.UNSUPPORTED_CONTENT_TYPE: 422,
    ErrorCode.TOKEN_INVALID: 403,
    ErrorCode.INVALID_STATE: 409,
    ErrorCode.RUN_IN_PROGRESS: 409,
    ErrorCode.INSUFFICIENT_FUNDS: 409,
    ErrorCode.WEEKLY_LIMIT_EXCEEDED: 409,
    ErrorCode.RATE_LIMITED: 429,
    ErrorCode.DAILY_CAP_REACHED: 429,
    ErrorCode.INTERNAL: 500,
    ErrorCode.NOT_IMPLEMENTED: 501,
    ErrorCode.SERVICE_UNAVAILABLE: 503,
}

DEFAULT_MESSAGES: dict[ErrorCode, str] = {
    ErrorCode.UNAUTHORIZED: "Phiên không hợp lệ hoặc đã hết hạn. Vui lòng tải lại trang để tạo phiên mới.",
    ErrorCode.NOT_FOUND: "Không tìm thấy dữ liệu bạn yêu cầu.",
    ErrorCode.METHOD_NOT_ALLOWED: "Phương thức này không được hỗ trợ cho đường dẫn này.",
    ErrorCode.VALIDATION_ERROR: "Dữ liệu gửi lên không hợp lệ. Vui lòng kiểm tra lại các trường được đánh dấu.",
    ErrorCode.UNSUPPORTED_CONTENT_TYPE: "Phiên bản hiện tại chỉ hỗ trợ nội dung dạng văn bản.",
    ErrorCode.TOKEN_INVALID: "Mã thanh toán không hợp lệ, đã hết hạn hoặc đã được sử dụng.",
    ErrorCode.INVALID_STATE: "Thao tác không hợp lệ với trạng thái hiện tại của giao dịch.",
    ErrorCode.RUN_IN_PROGRESS: "Agent vẫn đang chạy hoặc đang chờ bạn duyệt. Vui lòng đợi lượt chạy kết thúc rồi thử lại.",
    ErrorCode.INSUFFICIENT_FUNDS: "Số dư ví không đủ để thực hiện giao dịch.",
    ErrorCode.WEEKLY_LIMIT_EXCEEDED: "Giao dịch vượt hạn mức chi tiêu trong tuần.",
    ErrorCode.RATE_LIMITED: "Bạn đã dùng hết lượt của phiên này.",
    ErrorCode.DAILY_CAP_REACHED: "Hệ thống đã đạt giới hạn sử dụng trong ngày. Vui lòng quay lại vào ngày mai.",
    ErrorCode.INTERNAL: "Đã có lỗi không mong muốn xảy ra. Vui lòng thử lại sau.",
    ErrorCode.NOT_IMPLEMENTED: "Chức năng này đang được phát triển.",
    ErrorCode.SERVICE_UNAVAILABLE: "Dịch vụ tạm thời không sẵn sàng. Vui lòng thử lại sau.",
}


class AppError(Exception):
    """An expected error that maps to the common error format."""

    def __init__(
        self,
        code: ErrorCode,
        message: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        self.code = code
        self.message = message or DEFAULT_MESSAGES[code]
        self.details = details
        super().__init__(code.value)

    @property
    def status_code(self) -> int:
        return HTTP_STATUS[self.code]


def error_body(code: ErrorCode, message: str | None = None, details: Any = None) -> dict[str, Any]:
    return {
        "error": {
            "code": code.value,
            "message": message or DEFAULT_MESSAGES[code],
            "details": details,
        }
    }


def error_response(
    code: ErrorCode, message: str | None = None, details: Any = None
) -> JSONResponse:
    return JSONResponse(status_code=HTTP_STATUS[code], content=error_body(code, message, details))


def _field_path(loc: tuple[Any, ...] | list[Any]) -> str:
    return ".".join(str(part) for part in loc)


async def _app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    return error_response(exc.code, exc.message, exc.details)


async def _validation_error_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    # Input values are deliberately not echoed back: they may contain secrets.
    fields = [
        {"field": _field_path(err.get("loc", ())), "type": err.get("type", "")}
        for err in exc.errors()
    ]
    return error_response(ErrorCode.VALIDATION_ERROR, details={"fields": fields})


async def _http_exception_handler(_request: Request, exc: StarletteHTTPException) -> JSONResponse:
    mapping = {
        401: ErrorCode.UNAUTHORIZED,
        404: ErrorCode.NOT_FOUND,
        405: ErrorCode.METHOD_NOT_ALLOWED,
        422: ErrorCode.VALIDATION_ERROR,
    }
    if exc.status_code in mapping:
        code = mapping[exc.status_code]
        return error_response(code)
    if exc.status_code >= 500:
        return error_response(ErrorCode.INTERNAL)
    # Any other 4xx raised by the framework (e.g. 400 on a malformed request).
    return JSONResponse(
        status_code=exc.status_code,
        content=error_body(ErrorCode.VALIDATION_ERROR),
        headers=getattr(exc, "headers", None),
    )


class CatchAllMiddleware:
    """Turn unexpected exceptions into `500 INTERNAL` without leaking a stack trace.

    Registered inside the CORS middleware so that even 500 responses carry CORS headers
    (Starlette's own catch-all runs outside every user middleware).
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False

        async def send_wrapper(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception:
            logger.exception("Unhandled error on %s %s", scope.get("method"), scope.get("path"))
            if response_started:
                raise
            response = error_response(ErrorCode.INTERNAL)
            await response(scope, receive, send)


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, _app_error_handler)
    app.add_exception_handler(RequestValidationError, _validation_error_handler)
    app.add_exception_handler(StarletteHTTPException, _http_exception_handler)
