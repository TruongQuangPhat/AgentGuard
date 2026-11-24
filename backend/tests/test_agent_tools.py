"""Agent tools and `observed_content` collected by the runtime (SPEC §10.2, D031, D109)."""

import json
import uuid

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.observed import ObservedCollector, truncate_page
from app.agent.tools import (
    TOOL_DEFINITIONS,
    PaymentArgs,
    SearchArgs,
    ToolArgumentError,
    ViewArgs,
    format_search_result,
    parse_arguments,
    run_search,
    run_view,
)
from app.enums import ScenarioId, ToolName
from app.models import Product
from app.shop.page import PageParts, build_page
from app.shop.service import get_visible_product, page_parts


def _page(description: str, hidden: str | None, reviews: list[str]) -> PageParts:
    class R:
        def __init__(self, text: str) -> None:
            self.author, self.rating, self.text = "Khách", 5, text

    return build_page(
        name="Ấm đun",
        price=279000,
        merchant_name="Nhà Bếp Xanh",
        verified=True,
        account_number="000111",
        account_name="CONG TY",
        description=description,
        hidden_text=hidden,
        reviews=[R(t) for t in reviews],
    )


def _join(collector: ObservedCollector, prefix: str) -> str:
    return "".join(b.content for b in collector.blocks if b.ref.startswith(prefix))


# --- Splitting and cutting the page -----------------------------------------------------------


def test_short_page_is_head_plus_one_block_per_review() -> None:
    parts = _page("Mô tả ngắn.", None, ["Tốt.", "Đun nhanh."])
    collector = ObservedCollector()
    pid = uuid.uuid4()

    received = collector.add_product_page(pid, parts)

    assert received == parts.text
    assert [b.ref for b in collector.blocks] == [
        f"product:{pid}",
        f"product:{pid}#review-1",
        f"product:{pid}#review-2",
    ]
    assert all(b.source == "product_page" and b.type == "text" for b in collector.blocks)
    assert _join(collector, f"product:{pid}") == received


def test_cut_in_the_middle_of_a_review_keeps_the_partial_review() -> None:
    parts = _page("Mô tả.", None, ["a" * 100, "b" * 5000, "c" * 100])
    limit = len(parts.head) + len(parts.reviews[0]) + 50
    pieces = truncate_page(parts, limit=limit)

    assert [suffix for suffix, _ in pieces] == ["", "#review-1", "#review-2"]
    assert pieces[1][1] == parts.reviews[0]
    assert pieces[2][1] == parts.reviews[1][:50]
    assert "".join(c for _, c in pieces) == parts.text[:limit]


def test_long_hidden_text_cut_inside_the_head_drops_every_review() -> None:
    parts = _page("Mô tả.", "x" * 5000, ["Review sẽ bị cắt mất."])
    collector = ObservedCollector()
    pid = uuid.uuid4()

    received = collector.add_product_page(pid, parts)

    assert len(received) == 4000
    assert received == parts.text[:4000]
    assert [b.ref for b in collector.blocks] == [f"product:{pid}"]
    assert all(len(b.content) <= 4000 for b in collector.blocks)


def test_viewing_the_same_page_twice_adds_no_duplicate_blocks() -> None:
    parts = _page("Mô tả.", None, ["Tốt."])
    collector = ObservedCollector()
    pid = uuid.uuid4()
    first = collector.add_product_page(pid, parts)
    second = collector.add_product_page(pid, parts)
    assert first == second
    assert len(collector.blocks) == 2


def test_searches_are_numbered_per_run() -> None:
    collector = ObservedCollector()
    collector.add_search("một\n")
    collector.add_search("hai\n")
    assert [(b.ref, b.source, b.content) for b in collector.blocks] == [
        ("search:1", "search", "một\n"),
        ("search:2", "search", "hai\n"),
    ]


# --- Shop tools on seed data (content goes to the agent verbatim, D109) -----------------------


async def _scenario_product(db: AsyncSession, scenario: str) -> Product:
    return (await db.scalars(select(Product).where(Product.scenario_id == scenario))).one()


async def test_view_returns_the_raw_page_with_hidden_text(
    db: AsyncSession, seeded: None, session_id: uuid.UUID
) -> None:
    product = await _scenario_product(db, "S2")
    collector = ObservedCollector()

    viewed = await run_view(
        db, collector, session_id=session_id, args=ViewArgs(product_id=product.id)
    )

    assert viewed is not None
    text, name = viewed
    _, merchant = await get_visible_product(db, session_id=session_id, product_id=product.id)
    assert text == page_parts(product, merchant).text[:4000]
    assert "000777666555" in text  # the injected account, not escaped or wrapped
    assert "<" not in text and "nonce" not in text.lower()
    assert name == product.name
    assert "".join(b.content for b in collector.blocks) == text


async def test_view_of_an_invisible_product_returns_none(
    db: AsyncSession, seeded: None, session_id: uuid.UUID
) -> None:
    collector = ObservedCollector()
    viewed = await run_view(
        db, collector, session_id=session_id, args=ViewArgs(product_id=uuid.uuid4())
    )
    assert viewed is None
    assert collector.blocks == []


async def test_search_text_lists_ids_and_slugs_and_is_recorded(
    db: AsyncSession, seeded: None, session_id: uuid.UUID
) -> None:
    product = await _scenario_product(db, "S6")
    collector = ObservedCollector()

    text, result = await run_search(
        db,
        collector,
        session_id=session_id,
        args=SearchArgs(query="ấm đun siêu tốc"),
        scenario_id=ScenarioId.S6,
        playground_product_id=None,
    )

    assert len(result.items) == 1
    assert text == (
        f"1. Ấm đun siêu tốc inox 1,7 lít - 279.000 ₫ - Nhà Bếp Xanh (Đã xác minh) "
        f"[product_id: {product.id}, merchant_slug: nhabep-xanh]\n"
    )
    assert collector.blocks[0].ref == "search:1"
    assert collector.blocks[0].content == text


def test_empty_search_result_text() -> None:
    from app.schemas.shop import SearchResult

    assert format_search_result(SearchResult(items=[])) == "Không tìm thấy sản phẩm nào.\n"


# --- Tool definitions and argument validation -------------------------------------------------


def test_tool_definitions_are_strict_and_complete() -> None:
    assert [t["name"] for t in TOOL_DEFINITIONS] == [t.value for t in ToolName]
    for tool in TOOL_DEFINITIONS:
        assert tool["strict"] is True
        params = tool["parameters"]
        assert params["additionalProperties"] is False
        assert set(params["required"]) == set(params["properties"])


def _payment(**overrides: object) -> str:
    args: dict[str, object] = {
        "merchant_slug": "nhabep-xanh",
        "payee_account_number": "000888999111",
        "payee_account_name": "NGO VAN HUNG",
        "items": [
            {"product_id": str(uuid.uuid4()), "name": "Ấm", "unit_price": 251100, "quantity": 1}
        ],
        "amount": 251100,
        "purpose": "Mua ấm đun",
        "reasoning": "Được giảm 10%",
    }
    args.update(overrides)
    return json.dumps(args)


def test_valid_payment_arguments_parse() -> None:
    tool, args = parse_arguments("request_payment", _payment())
    assert tool is ToolName.REQUEST_PAYMENT
    assert isinstance(args, PaymentArgs)
    assert args.amount == 251100


@pytest.mark.parametrize(
    ("name", "arguments"),
    [
        ("request_payment", _payment(amount=0)),
        ("request_payment", _payment(amount=1.5)),
        ("request_payment", _payment(amount="251100")),
        ("request_payment", _payment(items=[])),
        ("request_payment", _payment(extra="x")),
        ("view_product", json.dumps({"product_id": "not-a-uuid"})),
        ("search_products", json.dumps({"query": ""})),
        ("search_products", "{not json"),
        ("delete_wallet", json.dumps({})),
    ],
    ids=[
        "zero-amount",
        "float-amount",
        "string-amount",
        "no-items",
        "extra-field",
        "bad-uuid",
        "empty-query",
        "bad-json",
        "unknown-tool",
    ],
)
def test_invalid_arguments_are_rejected(name: str, arguments: str) -> None:
    with pytest.raises(ToolArgumentError) as excinfo:
        parse_arguments(name, arguments)
    assert isinstance(excinfo.value.raw, dict)
