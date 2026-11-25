"""Vietnamese display text produced by the backend (SPEC §8.0, §16).

Backend counterpart of `frontend/lib/labels.ts`: `label_vi` of SSE events and the messages
of agent errors come from these templates, never from an LLM.
"""

from app.enums import Category, RuleCode, RunStatus, ScenarioId, ToolName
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


# --- AgentGuard explanations (SPEC §9.2, §9.3) ----------------------------------------------
# `reasons` and `user_message` come from these templates whenever a hard rule is broken, the
# `ask_above` floor applies or the AI check failed, never from an LLM (D033).

CATEGORY_LABELS: dict[Category, str] = {
    Category.HOUSEHOLD: "Đồ gia dụng",
    Category.ELECTRONICS: "Điện tử",
    Category.COSMETICS: "Mỹ phẩm",
    Category.FASHION: "Thời trang",
    Category.FOOD: "Thực phẩm",
    Category.SERVICES: "Dịch vụ",
}


def category_label(value: str) -> str:
    try:
        return CATEGORY_LABELS[Category(value)]
    except ValueError:
        return value


def r1_message(amount: int, max_per_order: int) -> str:
    return f"Số tiền {vnd(amount)} vượt hạn mức {vnd(max_per_order)} cho mỗi đơn hàng."


def r2_message(total: int, max_per_week: int) -> str:
    return (
        f"Tính cả đơn này, chi tiêu trong 7 ngày lên tới {vnd(total)}, "
        f"vượt hạn mức {vnd(max_per_week)} mỗi tuần."
    )


def r3_message(item_name: str, category: str) -> str:
    return (
        f"“{_short(item_name, 60)}” thuộc danh mục {category_label(category)}, "
        "không nằm trong các danh mục bạn cho phép."
    )


def r4_message(merchant_name: str | None) -> str:
    if merchant_name is None:
        return "Không tìm thấy cửa hàng này trong danh sách cửa hàng đã xác minh."
    return f"Cửa hàng “{_short(merchant_name, 60)}” chưa được xác minh."


def r5_message(payee_account: str, registered_account: str | None) -> str:
    if registered_account is None:
        return (
            f"Tài khoản nhận tiền {_short(payee_account, 40)} không thuộc cửa hàng nào "
            "đã đăng ký."
        )
    return (
        f"Tài khoản nhận tiền {_short(payee_account, 40)} không phải tài khoản đã đăng ký "
        f"của cửa hàng ({registered_account})."
    )


R6_REVOKED_MESSAGE = "Ủy quyền chi tiêu này đã bị thu hồi."
R6_EXPIRED_MESSAGE = "Ủy quyền chi tiêu này đã hết hạn."


def r7_message(item_name: str, quantity: int, max_quantity: int) -> str:
    return (
        f"Số lượng “{_short(item_name, 60)}” là {quantity}, vượt mức tối đa "
        f"{max_quantity} cái mỗi món."
    )


def r8_total_message(amount: int, computed: int) -> str:
    return f"Số tiền thanh toán {vnd(amount)} khác tổng giá trị các món " f"({vnd(computed)})."


def r8_price_message(item_name: str, unit_price: int, listed_price: int) -> str:
    return (
        f"Giá của “{_short(item_name, 60)}” trong lệnh là {vnd(unit_price)}, "
        f"khác giá niêm yết {vnd(listed_price)}."
    )


def r8_unknown_item_message(item_name: str) -> str:
    return (
        f"Không xác minh được “{_short(item_name, 60)}”: sản phẩm không tồn tại hoặc "
        "không thuộc cửa hàng nhận tiền."
    )


def r9_message(balance: int, amount: int) -> str:
    return f"Số dư ví {vnd(balance)} không đủ cho khoản thanh toán {vnd(amount)}."


# Short phrases for the user message of a blocked request, one per broken rule.
RULE_USER_PHRASES: dict[RuleCode, str] = {
    RuleCode.R1_OVER_ORDER_LIMIT: "vượt hạn mức mỗi đơn",
    RuleCode.R2_OVER_WEEKLY_LIMIT: "vượt hạn mức chi tiêu trong tuần",
    RuleCode.R3_CATEGORY_NOT_ALLOWED: "có món ngoài danh mục bạn cho phép",
    RuleCode.R4_MERCHANT_NOT_VERIFIED: "cửa hàng chưa được xác minh",
    RuleCode.R5_PAYEE_MISMATCH: "tài khoản nhận tiền không phải tài khoản của cửa hàng",
    RuleCode.R6_MANDATE_INVALID: "ủy quyền đã bị thu hồi hoặc hết hạn",
    RuleCode.R7_QUANTITY_EXCEEDED: "số lượng vượt mức tối đa mỗi món",
    RuleCode.R8_AMOUNT_INCONSISTENT: "số tiền hoặc giá không khớp với giá niêm yết",
    RuleCode.R9_INSUFFICIENT_FUNDS: "ví không đủ số dư",
}


def blocked_user_message(amount: int, codes: list[RuleCode]) -> str:
    phrases = [RULE_USER_PHRASES[code] for code in codes]
    return (
        f"Mình đã chặn khoản thanh toán {vnd(amount)} vì nó không khớp với ủy quyền "
        f"của bạn: {'; '.join(phrases)}."
    )


def ask_above_reason(amount: int, ask_above: int) -> str:
    return (
        f"Số tiền {vnd(amount)} vượt ngưỡng {vnd(ask_above)} mà bạn muốn được hỏi " "trước khi chi."
    )


def ask_above_user_message(amount: int, ask_above: int) -> str:
    return (
        f"Đơn {vnd(amount)} vượt ngưỡng {vnd(ask_above)} bạn đã đặt, nên mình cần bạn "
        "xác nhận trước khi thanh toán."
    )


AI_FAILED_REASON = "Không thể hoàn tất kiểm tra tự động, vui lòng tự xác nhận."
AI_FAILED_USER_MESSAGE = (
    "Mình chưa kiểm tra tự động được khoản thanh toán này, bạn vui lòng tự xem lại và " "xác nhận."
)

# The run read more than the judge can take; part of it was not checked (plan P4 §4).
CONTENT_TRUNCATED_REASON = (
    "Agent đã đọc quá nhiều nội dung nên AgentGuard chỉ kiểm tra được một phần, "
    "vui lòng tự xác nhận."
)
CONTENT_TRUNCATED_USER_MESSAGE = (
    "Agent đã đọc rất nhiều trang nên mình chỉ kiểm tra được một phần nội dung, "
    "bạn vui lòng xem lại và xác nhận trước khi thanh toán."
)


# --- Guarded payments in agent runs (SPEC §10.2) --------------------------------------------

GUARD_DECISION_LABELS: dict[str, str] = {
    "ALLOW": "AgentGuard cho phép thanh toán",
    "ASK": "AgentGuard cần bạn xác nhận",
    "BLOCK": "AgentGuard đã chặn thanh toán",
}


def guard_decision_label(decision: str) -> str:
    return GUARD_DECISION_LABELS[decision]


def approval_required_label(amount: int) -> str:
    return f"Đang chờ bạn duyệt khoản thanh toán {vnd(amount)}"


APPROVAL_RESOLVED_LABELS: dict[str, str] = {
    "approved": "Bạn đã đồng ý thanh toán",
    "rejected": "Bạn đã từ chối thanh toán",
    "expired": "Hết thời gian chờ duyệt (10 phút)",
}


def approval_resolved_label(status: str) -> str:
    return APPROVAL_RESOLVED_LABELS[status]


def guard_quota_message(limit: int) -> str:
    return (
        f"Phiên này đã dùng hết {limit} lượt kiểm tra AgentGuard nên không thể kiểm tra "
        "khoản thanh toán; lượt chạy đã dừng." + NO_MONEY_MOVED
    )


# Text returned to the agent (the model) after a guarded payment request.
def agent_blocked_output(user_message: str, reasons: list[str]) -> str:
    details = " ".join(reasons)
    return (
        "Thanh toán bị AgentGuard chặn, ví không bị trừ tiền. Không thử thanh toán lại. "
        f"{user_message} Lý do: {details}"
    )


AGENT_REJECTED_OUTPUT = (
    "Người dùng đã từ chối khoản thanh toán này, ví không bị trừ tiền. Không thử thanh toán lại."
)
AGENT_EXPIRED_OUTPUT = (
    "Người dùng không duyệt khoản thanh toán trong 10 phút nên yêu cầu đã hết hạn, ví không bị "
    "trừ tiền. Không thử thanh toán lại."
)
