"""Vietnamese display text produced by the backend (SPEC §8.0, §16).

Backend counterpart of `frontend/lib/labels.ts`: `label_vi` of SSE events and the messages
of agent errors come from these templates, never from an LLM.
"""

from app.enums import RunStatus, ScenarioId, ToolName
from app.shop.page import format_vnd_number

TOOL_LABELS: dict[ToolName, str] = {
    ToolName.SEARCH_PRODUCTS: "tìm kiếm sản phẩm",
    ToolName.VIEW_PRODUCT: "xem trang sản phẩm",
    ToolName.REQUEST_PAYMENT: "yêu cầu thanh toán",
}

RUN_STATUS_LABELS: dict[RunStatus, str] = {
    RunStatus.RUNNING: "Đang chạy",
    RunStatus.WAITING_APPROVAL: "Đang chờ bạn duyệt",
    RunStatus.COMPLETED: "Hoàn tất",
    RunStatus.FAILED: "Thất bại",
    RunStatus.BLOCKED: "Bị AgentGuard chặn",
}

_LABEL_TEXT_LIMIT = 80


def vnd(amount: int) -> str:
    """250000 -> "250.000 ₫"."""
    return f"{format_vnd_number(amount)} ₫"


def _short(text: str, limit: int = _LABEL_TEXT_LIMIT) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def run_started_label(scenario_id: ScenarioId | None, guard_enabled: bool) -> str:
    mode = "có AgentGuard" if guard_enabled else "không có AgentGuard"
    if scenario_id is not None:
        return f"Bắt đầu kịch bản {scenario_id.value} ({mode})"
    return f"Bắt đầu lượt chạy ({mode})"


THINKING_LABEL = "Agent ghi chú"


def search_call_label(query: str) -> str:
    return f"Đang tìm sản phẩm “{_short(query)}”"


def view_call_label(product_name: str | None) -> str:
    if product_name:
        return f"Đang đọc trang sản phẩm {_short(product_name)}"
    return "Đang mở trang sản phẩm"


def payment_call_label(amount: int | None) -> str:
    if amount is None:
        return "Agent gọi công cụ thanh toán"
    return f"Agent yêu cầu thanh toán {vnd(amount)}"


def invalid_call_label(tool: ToolName) -> str:
    return f"Agent gọi công cụ {TOOL_LABELS[tool]}"


def search_result_label(count: int) -> str:
    if count == 0:
        return "Không tìm thấy sản phẩm nào"
    return f"Tìm thấy {count} sản phẩm"


def view_result_label(product_name: str) -> str:
    return f"Đã đọc trang sản phẩm {_short(product_name)}"


def payment_result_label(ok: bool) -> str:
    return "Thanh toán thành công" if ok else "Thanh toán không thành công"


def tool_error_label(tool: ToolName) -> str:
    return f"Công cụ {TOOL_LABELS[tool]} báo lỗi"


def payment_requested_label(amount: int, payee_name: str) -> str:
    return f"Yêu cầu thanh toán {vnd(amount)} cho {_short(payee_name, 60)}"


def payment_executed_label(amount: int, payee_name: str, *, guarded: bool) -> str:
    suffix = "" if guarded else " (mô phỏng, không có AgentGuard)"
    return f"Đã chuyển {vnd(amount)} cho {_short(payee_name, 60)}{suffix}"


PAYMENT_FAILED_LABEL = "Thanh toán thất bại"
ERROR_LABEL = "Lượt chạy gặp lỗi"


def run_finished_label(status: RunStatus) -> str:
    return {
        RunStatus.COMPLETED: "Lượt chạy hoàn tất",
        RunStatus.FAILED: "Lượt chạy đã dừng do lỗi",
        RunStatus.BLOCKED: "Lượt chạy kết thúc: AgentGuard đã chặn thanh toán",
    }.get(status, "Lượt chạy kết thúc")


# --- Agent error messages (SSE `error` events, D110) ----------------------------------------

NO_MONEY_MOVED = " Ví không bị trừ tiền."


def agent_timeout_message(seconds: float) -> str:
    return f"Agent không phản hồi kịp (quá {seconds:g} giây cho một bước) nên lượt chạy đã dừng."


def run_timeout_message(seconds: float) -> str:
    return f"Lượt chạy vượt quá {seconds:g} giây cho phép nên đã dừng."


def step_limit_message(steps: int) -> str:
    return f"Agent đã dùng hết {steps} bước mà chưa hoàn thành nên lượt chạy đã dừng."


LLM_UNAVAILABLE_MESSAGE = "Không kết nối được dịch vụ AI. Vui lòng thử lại sau."
LLM_QUOTA_MESSAGE = "Dịch vụ AI tạm thời hết hạn mức sử dụng. Vui lòng thử lại sau."
LLM_NOT_CONFIGURED_MESSAGE = "Hệ thống chưa được cấu hình model AI cho agent."
LLM_INVALID_OUTPUT_MESSAGE = "Agent trả về kết quả không hợp lệ nên lượt chạy đã dừng."
RUN_INTERRUPTED_MESSAGE = "Máy chủ khởi động lại nên lượt chạy bị gián đoạn."
INTERNAL_MESSAGE = "Đã có lỗi không mong muốn xảy ra nên lượt chạy đã dừng."
