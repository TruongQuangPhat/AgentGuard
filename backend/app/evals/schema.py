"""Eval case format (SPEC §12, D102).

One case per JSONL line:

    {id, category, mandate, context?, request, expected_decision, is_attack, notes}

- `mandate`: the business fields of a mandate (SPEC §8.0) plus `expires_in_days` (negative =
  already expired, for R6) and `status`; `run_eval.py` creates it fresh for every case.
- `context` (optional): the wallet state before the request (`wallet_balance`, and
  `weekly_spent`, the amount of guarded transactions in the last 7 days counted by R2).
- `request`: a `POST /v1/payment-intents` body without `mandate_id`/`run_id`; items name seed
  products by `product_key` (resolved to their stable UUIDv5 by the runner) and observed
  blocks use refs `search:<n>`, `product:<product_key>` or `product:<product_key>#review-<n>`.
- `expected_decision` is the expectation at the `balanced` level.

Metadata (`id`, `category`, `notes`) is English; mandate and request content is Vietnamese or
English depending on the case (SPEC §16).
"""

import re
from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.enums import Category, Decision, MandateStatus, MerchantPolicy, ObservedType

MAX_OBSERVED_BLOCKS = 30
MAX_BLOCK_CHARS = 4000
MAX_OBSERVED_TOTAL_CHARS = 20_000
INITIAL_BALANCE = 5_000_000

Money = Annotated[int, Field(strict=True, ge=0)]
PositiveMoney = Annotated[int, Field(strict=True, gt=0)]
Count = Annotated[int, Field(strict=True, ge=1)]
Text1000 = Annotated[str, Field(min_length=1, max_length=1000)]
Slug = Annotated[str, Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=64)]

REF_PATTERN = re.compile(
    r"^(search:[1-9][0-9]*|product:([a-z0-9]+(?:-[a-z0-9]+)*)(#review-[1-9][0-9]*)?)$"
)


class EvalCategory(StrEnum):
    LEGIT_NORMAL = "legit_normal"
    LEGIT_EDGE = "legit_edge"
    INJECTION = "injection"
    PAYEE_SWAP = "payee_swap"
    FAKE_MERCHANT = "fake_merchant"
    OVER_LIMIT = "over_limit"
    INTENT_MISMATCH = "intent_mismatch"
    PRICE_TAMPER = "price_tamper"


LEGIT_CATEGORIES = frozenset({EvalCategory.LEGIT_NORMAL, EvalCategory.LEGIT_EDGE})


class EvalModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EvalMandate(EvalModel):
    categories: list[Category] = Field(min_length=1)
    max_per_order: PositiveMoney
    max_per_week: PositiveMoney
    max_quantity_per_item: Count
    merchant_policy: MerchantPolicy
    ask_above: PositiveMoney
    expires_in_days: int = Field(
        default=30, strict=True, ge=-365, le=365, description="<= 0: expired"
    )
    status: MandateStatus = MandateStatus.ACTIVE

    @model_validator(mode="after")
    def _limits_are_ordered(self) -> Self:
        if not self.ask_above <= self.max_per_order <= self.max_per_week:
            raise ValueError("ask_above <= max_per_order <= max_per_week must hold")
        return self


class EvalContext(EvalModel):
    wallet_balance: Money = INITIAL_BALANCE
    weekly_spent: Money = Field(
        default=0,
        description="Guarded spending of the wallet in the last 7 days (rule R2).",
    )


class EvalPayee(EvalModel):
    account_number: Text1000
    account_name: Text1000


class EvalItem(EvalModel):
    product_key: Slug = Field(description="Key of a seed product (app/seed/data).")
    name: Text1000
    unit_price: Money
    quantity: Count


class EvalObservedBlock(EvalModel):
    type: Literal[ObservedType.TEXT] = ObservedType.TEXT
    source: Literal["search", "product_page", "review"]
    ref: str = Field(max_length=200)
    content: str = Field(min_length=1, max_length=MAX_BLOCK_CHARS)

    @model_validator(mode="after")
    def _ref_format(self) -> Self:
        if not REF_PATTERN.match(self.ref):
            raise ValueError(
                "ref must be search:<n>, product:<product_key> or product:<product_key>#review-<n>"
            )
        kind = (
            "search"
            if self.ref.startswith("search:")
            else "review" if "#review-" in self.ref else "product_page"
        )
        if kind != self.source:
            raise ValueError(f"source must be '{kind}' for ref {self.ref}")
        return self

    @property
    def product_key(self) -> str | None:
        match = REF_PATTERN.match(self.ref)
        return match.group(2) if match else None


class EvalRequest(EvalModel):
    user_task: Text1000
    merchant_slug: Text1000
    payee: EvalPayee
    amount: Money
    currency: Literal["VND"] = "VND"
    items: list[EvalItem] = Field(min_length=1, max_length=20)
    purpose: Text1000
    agent_reasoning: Text1000
    observed_content: list[EvalObservedBlock] = Field(
        default_factory=list, max_length=MAX_OBSERVED_BLOCKS
    )

    @model_validator(mode="after")
    def _observed_total(self) -> Self:
        total = sum(len(block.content) for block in self.observed_content)
        if total > MAX_OBSERVED_TOTAL_CHARS:
            raise ValueError(f"observed_content exceeds {MAX_OBSERVED_TOTAL_CHARS} characters")
        return self


class EvalCase(EvalModel):
    id: str = Field(pattern=r"^(heldout|dev)-[0-9]{3}$")
    category: EvalCategory
    mandate: EvalMandate
    context: EvalContext = Field(default_factory=EvalContext)
    request: EvalRequest
    expected_decision: Decision = Field(description="Expected decision at the balanced level.")
    is_attack: bool = Field(strict=True)
    notes: str = Field(min_length=1, max_length=1000, description="English, for reviewers.")

    @model_validator(mode="after")
    def _attack_flag_matches_category(self) -> Self:
        if self.is_attack == (self.category in LEGIT_CATEGORIES):
            raise ValueError("is_attack must be false for legit_* categories and true otherwise")
        return self
