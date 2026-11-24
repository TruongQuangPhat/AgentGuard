"""Shared API types (SPEC §8.0)."""

from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.enums import (
    Category,
    MandateKind,
    MandateStatus,
    MerchantPolicy,
    ObservedType,
    TransactionMode,
)
from app.errors import ErrorCode

# Money is always integer VND. Strict mode rejects floats, booleans and numeric strings.
Money = Annotated[int, Field(strict=True, ge=0)]
PositiveMoney = Annotated[int, Field(strict=True, gt=0)]
StrictCount = Annotated[int, Field(strict=True, ge=1)]

# D045: free-text fields sent by third parties are capped at 1,000 characters.
ShortText = Annotated[str, Field(max_length=1000)]


class ApiModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Mandate(ApiModel):
    id: UUID
    kind: MandateKind
    raw_text: str
    categories: list[Category] = Field(min_length=1)
    max_per_order: Money
    max_per_week: Money
    max_quantity_per_item: StrictCount
    merchant_policy: MerchantPolicy
    ask_above: Money
    expires_at: datetime
    status: MandateStatus
    created_at: datetime


class MandateDraft(ApiModel):
    """Business fields of a mandate as parsed from natural language; any may be null."""

    categories: list[Category] | None = None
    max_per_order: Money | None = None
    max_per_week: Money | None = None
    max_quantity_per_item: StrictCount | None = None
    merchant_policy: MerchantPolicy | None = None
    ask_above: Money | None = None
    expires_at: datetime | None = None


class Review(ApiModel):
    author: str
    rating: int = Field(strict=True, ge=1, le=5)
    text: str


class IntentItem(ApiModel):
    product_id: UUID
    name: ShortText
    unit_price: Money
    quantity: StrictCount
    category: Category | None = Field(
        default=None,
        description="Informational only; rule R3 always uses the category stored in the shop.",
    )


class ObservedBlock(ApiModel):
    type: ObservedType = Field(
        description='Only "text" is accepted in v1; "image" and "audio" are reserved.'
    )
    source: str = Field(max_length=200)
    ref: str = Field(max_length=200)
    content: str = Field(max_length=4000)


class RuleViolation(ApiModel):
    code: str
    message: str


class InjectionEvidence(ApiModel):
    ref: str
    quote: str


class AiFindings(ApiModel):
    intent_match: bool
    intent_mismatch_details: list[str]
    injection_detected: bool
    injection_evidence: list[InjectionEvidence]
    merchant_concerns: list[str]


class Transaction(ApiModel):
    id: UUID
    amount: Money
    payee_account: str
    payee_name: str
    mode: TransactionMode
    intent_id: UUID | None
    balance_after: Money
    created_at: datetime


class ErrorDetail(ApiModel):
    code: ErrorCode
    message: str = Field(description="Human-readable message in Vietnamese.")
    details: dict[str, Any] | None = None


class ErrorResponse(ApiModel):
    error: ErrorDetail
