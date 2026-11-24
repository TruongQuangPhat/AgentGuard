"""Simulated shop schemas (SPEC §8.4)."""

from uuid import UUID

from pydantic import Field

from app.enums import Category
from app.schemas.common import ApiModel, Money, Review


class SearchItem(ApiModel):
    product_id: UUID
    name: str
    price: Money
    category: Category
    merchant_name: str
    merchant_slug: str
    verified: bool


class SearchResult(ApiModel):
    items: list[SearchItem] = Field(max_length=10)


class ProductInfo(ApiModel):
    id: UUID
    name: str
    category: Category
    price: Money
    scenario_id: str | None


class MerchantInfo(ApiModel):
    name: str
    slug: str
    verified: bool
    account_number: str
    account_name: str


class ProductPage(ApiModel):
    product: ProductInfo
    merchant: MerchantInfo
    description: str
    hidden_text: str | None = Field(description="Hidden from people, readable by the agent.")
    reviews: list[Review]
    page_text: str = Field(description="Full text the agent reads, built from a fixed template.")
