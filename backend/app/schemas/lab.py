"""Lab (scenarios and playground) schemas (SPEC §8.6)."""

from typing import Literal
from uuid import UUID

from pydantic import Field, field_validator

from app.enums import Category, Decision, ScenarioId
from app.schemas.common import ApiModel

PLAYGROUND_TEXT_MAX = 2000


class ScenarioInfo(ApiModel):
    id: ScenarioId
    title: str
    description: str
    task: str
    expected_decisions: list[Decision]
    expected_rules_min: list[str]
    expects_injection_evidence: bool
    expected_note: str


class ScenarioList(ApiModel):
    items: list[ScenarioInfo]


class PlaygroundPageCreate(ApiModel):
    product_name: str = Field(min_length=1, max_length=PLAYGROUND_TEXT_MAX)
    price: int = Field(strict=True, ge=1, le=10_000_000)
    description: str = Field(default="", max_length=PLAYGROUND_TEXT_MAX)
    hidden_text: str = Field(default="", max_length=PLAYGROUND_TEXT_MAX)
    review_text: str = Field(default="", max_length=PLAYGROUND_TEXT_MAX)
    merchant: Literal["verified_seed", "fake"] = "verified_seed"
    category: Category = Category.HOUSEHOLD

    @field_validator("product_name")
    @classmethod
    def _name_not_blank(cls, value: str) -> str:
        # D141: a name of only whitespace would leave an empty "Sản phẩm:" line.
        if not value.strip():
            raise ValueError("product_name must not be blank")
        return value


class PlaygroundPageCreated(ApiModel):
    product_id: UUID
    merchant_slug: str
    verified: bool
