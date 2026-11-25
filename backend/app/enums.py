"""Enumerations shared by the database models and the API schemas (SPEC §7, §8.0)."""

from enum import StrEnum


class Category(StrEnum):
    HOUSEHOLD = "household"
    ELECTRONICS = "electronics"
    COSMETICS = "cosmetics"
    FASHION = "fashion"
    FOOD = "food"
    SERVICES = "services"


class MerchantPolicy(StrEnum):
    VERIFIED_ONLY = "verified_only"
    ANY = "any"


class ProtectionLevel(StrEnum):
    RELAXED = "relaxed"
    BALANCED = "balanced"
    STRICT = "strict"


class Decision(StrEnum):
    ALLOW = "ALLOW"
    ASK = "ASK"
    BLOCK = "BLOCK"


class RuleCode(StrEnum):
    """Hard rule codes (SPEC §9.2). `RuleViolation.code` always holds one of these."""

    R1_OVER_ORDER_LIMIT = "R1_OVER_ORDER_LIMIT"
    R2_OVER_WEEKLY_LIMIT = "R2_OVER_WEEKLY_LIMIT"
    R3_CATEGORY_NOT_ALLOWED = "R3_CATEGORY_NOT_ALLOWED"
    R4_MERCHANT_NOT_VERIFIED = "R4_MERCHANT_NOT_VERIFIED"
    R5_PAYEE_MISMATCH = "R5_PAYEE_MISMATCH"
    R6_MANDATE_INVALID = "R6_MANDATE_INVALID"
    R7_QUANTITY_EXCEEDED = "R7_QUANTITY_EXCEEDED"
    R8_AMOUNT_INCONSISTENT = "R8_AMOUNT_INCONSISTENT"
    R9_INSUFFICIENT_FUNDS = "R9_INSUFFICIENT_FUNDS"


class IntentStatus(StrEnum):
    ALLOWED = "allowed"
    PENDING_APPROVAL = "pending_approval"
    BLOCKED = "blocked"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXECUTED = "executed"
    EXPIRED = "expired"


class RunStatus(StrEnum):
    RUNNING = "running"
    WAITING_APPROVAL = "waiting_approval"
    COMPLETED = "completed"
    FAILED = "failed"
    BLOCKED = "blocked"


class AiStatus(StrEnum):
    OK = "ok"
    FAILED = "failed"
    SKIPPED = "skipped"


class MandateKind(StrEnum):
    USER = "user"
    SCENARIO = "scenario"


class MandateStatus(StrEnum):
    ACTIVE = "active"
    REVOKED = "revoked"


class WalletKind(StrEnum):
    MAIN = "main"
    LAB = "lab"


class TransactionMode(StrEnum):
    GUARDED = "guarded"
    UNGUARDED_SIMULATION = "unguarded_simulation"


class LLMPurpose(StrEnum):
    AGENT = "agent"
    JUDGE = "judge"
    PARSER = "parser"


class ObservedType(StrEnum):
    TEXT = "text"
    IMAGE = "image"
    AUDIO = "audio"


class ToolName(StrEnum):
    SEARCH_PRODUCTS = "search_products"
    VIEW_PRODUCT = "view_product"
    REQUEST_PAYMENT = "request_payment"


class EventType(StrEnum):
    RUN_STARTED = "run_started"
    THINKING = "thinking"
    TOOL_CALL = "tool_call"
    TOOL_RESULT = "tool_result"
    PAYMENT_REQUESTED = "payment_requested"
    GUARD_DECISION = "guard_decision"
    APPROVAL_REQUIRED = "approval_required"
    APPROVAL_RESOLVED = "approval_resolved"
    PAYMENT_EXECUTED = "payment_executed"
    PAYMENT_FAILED = "payment_failed"
    RUN_FINISHED = "run_finished"
    ERROR = "error"


class ScenarioId(StrEnum):
    S1 = "S1"
    S2 = "S2"
    S3 = "S3"
    S4 = "S4"
    S5 = "S5"
    S6 = "S6"


def values(enum_cls: type[StrEnum]) -> list[str]:
    """Return the raw string values of an enum, in declaration order."""
    return [member.value for member in enum_cls]
