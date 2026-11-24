"""AgentGuard API schemas (SPEC §8.2)."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, Field, model_validator

from app.enums import AiStatus, Category, Decision, IntentStatus, MerchantPolicy, ProtectionLevel
from app.schemas.common import (
    AiFindings,
    ApiModel,
    IntentItem,
    MandateDraft,
    Money,
    ObservedBlock,
    PositiveMoney,
    RuleViolation,
    ShortText,
    StrictCount,
)

MAX_OBSERVED_TOTAL_CHARS = 20_000


class MandateField(StrEnum):
    CATEGORIES = "categories"
    MAX_PER_ORDER = "max_per_order"
    MAX_PER_WEEK = "max_per_week"
    MAX_QUANTITY_PER_ITEM = "max_quantity_per_item"
    MERCHANT_POLICY = "merchant_policy"
    ASK_ABOVE = "ask_above"
    EXPIRES_AT = "expires_at"


class MandateParseRequest(ApiModel):
    text: str = Field(min_length=1, max_length=1000)


class MandateParseResponse(ApiModel):
    draft: MandateDraft
    unclear_fields: list[MandateField]
    notes: str = Field(description="Vietnamese note about missing or unclear fields.")


class MandateCreate(ApiModel):
    raw_text: str = Field(max_length=1000)
    categories: list[Category] = Field(min_length=1)
    max_per_order: PositiveMoney
    max_per_week: PositiveMoney
    max_quantity_per_item: StrictCount
    merchant_policy: MerchantPolicy
    ask_above: PositiveMoney
    expires_at: AwareDatetime

    @model_validator(mode="after")
    def _check_limits(self) -> Self:
        if not self.ask_above <= self.max_per_order <= self.max_per_week:
            raise ValueError("ask_above <= max_per_order <= max_per_week must hold")
        if self.expires_at <= datetime.now(UTC):
            raise ValueError("expires_at must be in the future")
        return self


class Payee(ApiModel):
    account_number: ShortText
    account_name: ShortText


class PaymentIntentCreate(ApiModel):
    mandate_id: UUID
    user_task: ShortText
    merchant_slug: ShortText
    payee: Payee
    amount: Money
    currency: Literal["VND"] = "VND"
    items: list[IntentItem] = Field(min_length=1, max_length=20)
    purpose: ShortText
    agent_reasoning: ShortText
    observed_content: list[ObservedBlock] = Field(default_factory=list, max_length=30)
    run_id: UUID | None = None

    @model_validator(mode="after")
    def _check_observed_total(self) -> Self:
        total = sum(len(block.content) for block in self.observed_content)
        if total > MAX_OBSERVED_TOTAL_CHARS:
            raise ValueError(
                f"observed_content must not exceed {MAX_OBSERVED_TOTAL_CHARS} characters in total"
            )
        return self


class PaymentIntentDecision(ApiModel):
    intent_id: UUID
    decision: Decision
    status: Literal[IntentStatus.ALLOWED, IntentStatus.PENDING_APPROVAL, IntentStatus.BLOCKED]
    risk_score: float | None = Field(ge=0, le=1, description="Null when ai_status is not ok.")
    rule_violations: list[RuleViolation]
    ai_status: AiStatus
    ai_findings: AiFindings | None = Field(description="Null when ai_status is not ok.")
    reasons: list[str]
    user_message: str
    payment_token: str | None = Field(description="Only present when decision is ALLOW.")
    token_expires_at: datetime | None = Field(description="Only present when decision is ALLOW.")


class PaymentIntentSummary(ApiModel):
    intent_id: UUID
    run_id: UUID | None
    scenario_id: str | None = Field(description="Set for Lab runs, which use a Lab wallet.")
    created_at: datetime
    merchant_name: str | None = Field(description="Null when the merchant could not be found.")
    merchant_slug: str
    payee_name: str
    payee_account: str
    amount: Money
    items: list[IntentItem]
    decision: Decision
    status: IntentStatus
    risk_score: float | None = Field(ge=0, le=1)
    rule_violation_codes: list[str]
    reasons: list[str]
    protection_level: ProtectionLevel
    expires_at: datetime | None = Field(
        description="created_at + 10 minutes while pending_approval, otherwise null."
    )


class PaymentIntentList(ApiModel):
    items: list[PaymentIntentSummary]


class PaymentIntentDetail(PaymentIntentSummary):
    user_task: str
    purpose: str
    agent_reasoning: str
    observed_content: list[ObservedBlock]
    rule_violations: list[RuleViolation]
    ai_status: AiStatus
    ai_findings: AiFindings | None
    user_message: str


class ApprovalRequest(ApiModel):
    approved: bool = Field(strict=True)


class ApprovalResult(ApiModel):
    intent_id: UUID
    status: Literal[IntentStatus.APPROVED, IntentStatus.REJECTED]
    payment_token: str | None
    token_expires_at: datetime | None
