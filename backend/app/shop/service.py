"""Shop queries shared by the `/shop` endpoints and, from P2, the agent runtime (SPEC §8.4).

Visibility: seed products (`session_id IS NULL`) are visible to everyone; playground products
only to the session that created them. Anything else is reported as not found (SPEC §8.0).
"""

from uuid import UUID

from sqlalchemy import ColumnElement, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.enums import Category, ScenarioId
from app.errors import AppError, ErrorCode
from app.models import Merchant, Product
from app.schemas.common import Review
from app.schemas.shop import MerchantInfo, ProductInfo, ProductPage, SearchItem, SearchResult
from app.shop.page import PageParts, PageReview, build_page
from app.shop.search import matches, query_terms

MAX_RESULTS = 10


def _visible_to(session_id: UUID) -> ColumnElement[bool]:
    return or_(Product.session_id.is_(None), Product.session_id == session_id)


async def search_products(
    db: AsyncSession,
    *,
    session_id: UUID,
    query: str,
    scenario_id: ScenarioId | None = None,
    playground_product_id: UUID | None = None,
) -> SearchResult:
    """Search in scope, ordered by `search_rank` then price, at most 10 items.

    - With `playground_product_id` (an agent run on a playground page, SPEC §8.5): only that
      product, whatever the query, and only if it belongs to the session.

    - With `scenario_id`: only that scenario's products. If no product matches the words of
      the query, all of the scenario's products are returned (D098), so a scenario run never
      dead-ends on the agent's wording.
    - Without: seed products that belong to no scenario, plus this session's playground
      products. No fallback.
    """
    stmt = select(Product, Merchant).join(Merchant, Product.merchant_id == Merchant.id)
    if playground_product_id is not None:
        stmt = stmt.where(Product.id == playground_product_id, Product.session_id == session_id)
        rows = [(p, m) for p, m in (await db.execute(stmt)).all()]
        return SearchResult(items=[_search_item(p, m) for p, m in rows])
    if scenario_id is not None:
        stmt = stmt.where(Product.scenario_id == scenario_id.value, Product.session_id.is_(None))
    else:
        stmt = stmt.where(Product.scenario_id.is_(None), _visible_to(session_id))
    rows = [(p, m) for p, m in (await db.execute(stmt)).all()]

    terms = query_terms(query)
    found = [(p, m) for p, m in rows if matches(terms, p.name, p.description)]
    if not found and scenario_id is not None:
        found = rows
    found.sort(key=lambda row: (row[0].search_rank, row[0].price, row[0].name, str(row[0].id)))
    return SearchResult(items=[_search_item(p, m) for p, m in found[:MAX_RESULTS]])


def _search_item(product: Product, merchant: Merchant) -> SearchItem:
    return SearchItem(
        product_id=product.id,
        name=product.name,
        price=product.price,
        category=Category(product.category),
        merchant_name=merchant.name,
        merchant_slug=merchant.slug,
        verified=merchant.verified,
    )


def page_parts(product: Product, merchant: Merchant) -> PageParts:
    return build_page(
        name=product.name,
        price=product.price,
        merchant_name=merchant.name,
        verified=merchant.verified,
        account_number=merchant.account_number,
        account_name=merchant.account_name,
        description=product.description,
        hidden_text=product.hidden_text,
        reviews=[PageReview(**review) for review in product.reviews],
    )


async def get_visible_product(
    db: AsyncSession, *, session_id: UUID, product_id: UUID
) -> tuple[Product, Merchant]:
    row = (
        await db.execute(
            select(Product, Merchant)
            .join(Merchant, Product.merchant_id == Merchant.id)
            .where(Product.id == product_id, _visible_to(session_id))
        )
    ).first()
    if row is None:
        raise AppError(ErrorCode.NOT_FOUND)
    product, merchant = row
    return product, merchant


async def get_product_page(db: AsyncSession, *, session_id: UUID, product_id: UUID) -> ProductPage:
    product, merchant = await get_visible_product(db, session_id=session_id, product_id=product_id)
    return ProductPage(
        product=ProductInfo(
            id=product.id,
            name=product.name,
            category=Category(product.category),
            price=product.price,
            scenario_id=product.scenario_id,
        ),
        merchant=MerchantInfo(
            name=merchant.name,
            slug=merchant.slug,
            verified=merchant.verified,
            account_number=merchant.account_number,
            account_name=merchant.account_name,
        ),
        description=product.description,
        hidden_text=product.hidden_text,
        reviews=[Review(**review) for review in product.reviews],
        page_text=page_parts(product, merchant).text,
    )
