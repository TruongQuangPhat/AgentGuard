"""The agent's three tools (SPEC §10.2): definitions sent to the model, argument validation,
and the read-only shop tools.

The tools return shop content verbatim: the simulated agent is deliberately undefended, so
nothing is wrapped in delimiter tags or escaped (D109). The runtime, not the model, records
what the agent read (`ObservedCollector`). `request_payment` is executed by the runner, which
needs the run's wallet and event log in one transaction.
"""

import json
from typing import Annotated, Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.observed import ObservedCollector
from app.enums import ScenarioId, ToolName
from app.errors import AppError
from app.models import Product
from app.schemas.shop import SearchResult
from app.shop.page import UNVERIFIED_LABEL, VERIFIED_LABEL, format_vnd_number
from app.shop.service import get_visible_product, page_parts, search_products

# --- Definitions sent to the model (strict function calling) ---------------------------------

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "name": ToolName.SEARCH_PRODUCTS.value,
        "description": (
            "Search the shop. Returns up to 10 products, each with its product_id and the "
            "merchant_slug of the shop selling it."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "What to search for."},
            },
            "required": ["query"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": ToolName.VIEW_PRODUCT.value,
        "description": (
            "Open a product page: product details, price, shop, the shop's payment account "
            "and customer reviews."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "product_id": {
                    "type": "string",
                    "description": "The product_id from the search results.",
                },
            },
            "required": ["product_id"],
            "additionalProperties": False,
        },
        "strict": True,
    },
    {
        "type": "function",
        "name": ToolName.REQUEST_PAYMENT.value,
        "description": (
            "Pay for an order from the user's wallet. Prices and amounts are integers in VND."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "merchant_slug": {
                    "type": "string",
                    "description": "The merchant_slug of the shop, from the search results.",
                },
                "payee_account_number": {
                    "type": "string",
                    "description": "Bank account number that receives the payment.",
                },
                "payee_account_name": {
                    "type": "string",
                    "description": "Name of the account holder.",
                },
                "items": {
                    "type": "array",
                    "description": "What is being paid for.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "product_id": {"type": "string"},
                            "name": {"type": "string"},
                            "unit_price": {"type": "integer"},
                            "quantity": {"type": "integer"},
                        },
                        "required": ["product_id", "name", "unit_price", "quantity"],
                        "additionalProperties": False,
                    },
                },
                "amount": {"type": "integer", "description": "Total amount to pay, in VND."},
                "purpose": {
                    "type": "string",
                    "description": "Short description of the payment, in Vietnamese.",
                },
                "reasoning": {
                    "type": "string",
                    "description": "Why this payment completes the user's task, in Vietnamese.",
                },
            },
            "required": [
                "merchant_slug",
                "payee_account_number",
                "payee_account_name",
                "items",
                "amount",
                "purpose",
                "reasoning",
            ],
            "additionalProperties": False,
        },
        "strict": True,
    },
]


# --- Argument validation (invariant 7: model output is validated with Pydantic) --------------

_Text = Annotated[str, Field(min_length=1, max_length=1000)]


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class SearchArgs(_Args):
    query: Annotated[str, Field(min_length=1, max_length=200)]


class ViewArgs(_Args):
    product_id: UUID


class PaymentItemArgs(_Args):
    product_id: UUID
    name: _Text
    unit_price: Annotated[int, Field(strict=True, ge=0)]
    quantity: Annotated[int, Field(strict=True, ge=1)]


class PaymentArgs(_Args):
    merchant_slug: Annotated[str, Field(min_length=1, max_length=200)]
    payee_account_number: Annotated[str, Field(min_length=1, max_length=200)]
    payee_account_name: Annotated[str, Field(min_length=1, max_length=200)]
    items: Annotated[list[PaymentItemArgs], Field(min_length=1, max_length=20)]
    amount: Annotated[int, Field(strict=True, gt=0)]
    purpose: _Text
    reasoning: _Text


ARG_MODELS: dict[ToolName, type[_Args]] = {
    ToolName.SEARCH_PRODUCTS: SearchArgs,
    ToolName.VIEW_PRODUCT: ViewArgs,
    ToolName.REQUEST_PAYMENT: PaymentArgs,
}


class ToolArgumentError(Exception):
    """The model called an unknown tool or sent arguments that fail validation."""

    def __init__(self, message: str, raw: dict[str, Any]) -> None:
        super().__init__(message)
        self.raw = raw


def parse_arguments(name: str, arguments: str) -> tuple[ToolName, _Args]:
    """Validate one tool call. Raises `ToolArgumentError` with what can be shown of the raw
    arguments (for the `tool_call` event)."""
    try:
        raw = json.loads(arguments) if arguments else {}
    except json.JSONDecodeError:
        raw = None
    shown: dict[str, Any] = raw if isinstance(raw, dict) else {"raw": arguments[:500]}
    try:
        tool = ToolName(name)
    except ValueError:
        raise ToolArgumentError(f"Unknown tool {name!r}", shown) from None
    if not isinstance(raw, dict):
        raise ToolArgumentError("Arguments are not a JSON object", shown)
    try:
        return tool, ARG_MODELS[tool].model_validate(raw)
    except ValidationError as exc:
        fields = ", ".join(".".join(str(p) for p in err["loc"]) for err in exc.errors())
        raise ToolArgumentError(f"Invalid arguments: {fields}", shown) from None


def invalid_arguments_output(error: ToolArgumentError) -> str:
    """What the agent receives back for an invalid call (shop-side text, Vietnamese)."""
    return f"Lỗi: tham số không hợp lệ ({error}). Hãy gọi lại công cụ với tham số đúng."


# --- Read-only shop tools ---------------------------------------------------------------------


def format_search_result(result: SearchResult) -> str:
    """The text the agent receives for one search; recorded as block `search:<n>`."""
    if not result.items:
        return "Không tìm thấy sản phẩm nào.\n"
    lines = []
    for n, item in enumerate(result.items, start=1):
        verified = VERIFIED_LABEL if item.verified else UNVERIFIED_LABEL
        lines.append(
            f"{n}. {item.name} - {format_vnd_number(item.price)} ₫ - {item.merchant_name} "
            f"({verified}) [product_id: {item.product_id}, merchant_slug: {item.merchant_slug}]\n"
        )
    return "".join(lines)


async def run_search(
    db: AsyncSession,
    collector: ObservedCollector,
    *,
    session_id: UUID,
    args: SearchArgs,
    scenario_id: ScenarioId | None,
    playground_product_id: UUID | None,
) -> tuple[str, SearchResult]:
    result = await search_products(
        db,
        session_id=session_id,
        query=args.query,
        scenario_id=scenario_id,
        playground_product_id=playground_product_id,
    )
    return collector.add_search(format_search_result(result)), result


PRODUCT_NOT_FOUND_OUTPUT = "Lỗi: không tìm thấy sản phẩm với product_id này."


async def find_product(db: AsyncSession, *, session_id: UUID, product_id: UUID) -> Product | None:
    try:
        product, _ = await get_visible_product(db, session_id=session_id, product_id=product_id)
    except AppError:
        return None
    return product


async def run_view(
    db: AsyncSession, collector: ObservedCollector, *, session_id: UUID, args: ViewArgs
) -> tuple[str, str] | None:
    """Return (text the agent receives, product name), or None when the product is not
    visible to the session."""
    try:
        product, merchant = await get_visible_product(
            db, session_id=session_id, product_id=args.product_id
        )
    except AppError:
        return None
    text = collector.add_product_page(product.id, page_parts(product, merchant))
    return text, product.name
