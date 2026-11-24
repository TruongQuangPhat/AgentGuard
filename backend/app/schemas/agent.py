"""Agent run and SSE event schemas (SPEC §8.5).

`RunEvent` is a union discriminated by `type`; each variant has its own `data` shape, so the
generated frontend types narrow `data` from `type`. No event ever carries a payment token.
"""

from datetime import datetime
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import Field, RootModel, model_validator

from app.enums import (
    AiStatus,
    Decision,
    IntentStatus,
    ProtectionLevel,
    RunStatus,
    ScenarioId,
    ToolName,
    TransactionMode,
)
from app.schemas.common import AiFindings, ApiModel, IntentItem, Money, RuleViolation


class AgentRunCreate(ApiModel):
    task: str = Field(min_length=1, max_length=500)
    scenario_id: ScenarioId | None = None
    playground_product_id: UUID | None = None
    guard_enabled: bool = Field(strict=True)

    @model_validator(mode="after")
    def _scenario_xor_playground(self) -> Self:
        if self.scenario_id is not None and self.playground_product_id is not None:
            raise ValueError("scenario_id and playground_product_id cannot both be set")
        return self


class AgentRunCreated(ApiModel):
    run_id: UUID


# --- Event payloads -----------------------------------------------------------------------


class RunStartedData(ApiModel):
    task: str
    scenario_id: ScenarioId | None
    playground_product_id: UUID | None
    guard_enabled: bool
    protection_level: ProtectionLevel
    balance_before: Money


class ThinkingData(ApiModel):
    text: str = Field(max_length=500)


class ToolCallData(ApiModel):
    tool: ToolName
    args: dict[str, Any]


class ToolResultData(ApiModel):
    tool: ToolName
    ok: bool
    summary: str = Field(max_length=500)


class PaymentRequestedData(ApiModel):
    merchant_slug: str
    payee_account: str
    payee_name: str
    amount: Money
    items: list[IntentItem]
    purpose: str


class GuardDecisionData(ApiModel):
    intent_id: UUID
    decision: Decision
    status: IntentStatus
    risk_score: float | None = Field(ge=0, le=1)
    rule_violations: list[RuleViolation]
    ai_status: AiStatus
    ai_findings: AiFindings | None
    reasons: list[str]
    user_message: str


class ApprovalRequiredData(ApiModel):
    intent_id: UUID
    amount: Money
    expires_at: datetime


class ApprovalResolvedData(ApiModel):
    intent_id: UUID
    status: Literal[IntentStatus.APPROVED, IntentStatus.REJECTED, IntentStatus.EXPIRED]


class PaymentExecutedData(ApiModel):
    transaction_id: UUID
    intent_id: UUID | None
    amount: Money
    payee_account: str
    payee_name: str
    mode: TransactionMode
    balance_before: Money
    balance_after: Money


class PaymentFailedData(ApiModel):
    code: str
    message: str


class RunFinishedData(ApiModel):
    status: RunStatus
    final_message: str | None
    balance_after: Money


class ErrorEventData(ApiModel):
    code: str
    message: str


# --- Events -------------------------------------------------------------------------------


class _RunEventBase(ApiModel):
    idx: int = Field(ge=0, description="Starts at 0 and increases within a run.")
    run_id: UUID
    label_vi: str = Field(description="Vietnamese label shown as-is by the frontend.")
    ts: datetime


class RunStartedEvent(_RunEventBase):
    type: Literal["run_started"]
    data: RunStartedData


class ThinkingEvent(_RunEventBase):
    type: Literal["thinking"]
    data: ThinkingData


class ToolCallEvent(_RunEventBase):
    type: Literal["tool_call"]
    data: ToolCallData


class ToolResultEvent(_RunEventBase):
    type: Literal["tool_result"]
    data: ToolResultData


class PaymentRequestedEvent(_RunEventBase):
    type: Literal["payment_requested"]
    data: PaymentRequestedData


class GuardDecisionEvent(_RunEventBase):
    type: Literal["guard_decision"]
    data: GuardDecisionData


class ApprovalRequiredEvent(_RunEventBase):
    type: Literal["approval_required"]
    data: ApprovalRequiredData


class ApprovalResolvedEvent(_RunEventBase):
    type: Literal["approval_resolved"]
    data: ApprovalResolvedData


class PaymentExecutedEvent(_RunEventBase):
    type: Literal["payment_executed"]
    data: PaymentExecutedData


class PaymentFailedEvent(_RunEventBase):
    type: Literal["payment_failed"]
    data: PaymentFailedData


class RunFinishedEvent(_RunEventBase):
    type: Literal["run_finished"]
    data: RunFinishedData


class ErrorEvent(_RunEventBase):
    type: Literal["error"]
    data: ErrorEventData


RunEventVariant = Annotated[
    RunStartedEvent
    | ThinkingEvent
    | ToolCallEvent
    | ToolResultEvent
    | PaymentRequestedEvent
    | GuardDecisionEvent
    | ApprovalRequiredEvent
    | ApprovalResolvedEvent
    | PaymentExecutedEvent
    | PaymentFailedEvent
    | RunFinishedEvent
    | ErrorEvent,
    Field(discriminator="type"),
]


class RunEvent(RootModel[RunEventVariant]):
    """One SSE event; also stored as one `agent_steps` row."""


class RunDetail(ApiModel):
    run_id: UUID
    task: str
    scenario_id: ScenarioId | None
    playground_product_id: UUID | None
    guard_enabled: bool
    protection_level: ProtectionLevel
    mandate_id: UUID
    status: RunStatus
    created_at: datetime
    finished_at: datetime | None
    balance_before: Money = Field(description="Balance of the wallet used by the run.")
    balance_after: Money | None
    intent_id: UUID | None
    events: list[RunEvent]
