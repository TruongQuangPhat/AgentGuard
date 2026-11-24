"""Simulated shop endpoints (SPEC §8.4)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import CurrentSession
from app.db import get_db
from app.enums import ScenarioId
from app.routers.common import error_responses
from app.schemas.shop import ProductPage, SearchResult
from app.shop import service

router = APIRouter(prefix="/shop", tags=["shop"])

DbSession = Annotated[AsyncSession, Depends(get_db)]


@router.get(
    "/search",
    response_model=SearchResult,
    responses=error_responses(401, 422),
    summary="Search products (at most 10, ordered by search_rank then price)",
)
async def search_products(
    q: Annotated[str, Query(min_length=1, max_length=200)],
    session: CurrentSession,
    db: DbSession,
    scenario_id: ScenarioId | None = None,
) -> SearchResult:
    return await service.search_products(
        db, session_id=session.id, query=q, scenario_id=scenario_id
    )


@router.get(
    "/products/{product_id}",
    response_model=ProductPage,
    responses=error_responses(401, 404, 422),
    summary="Product page, including the page_text the agent reads",
)
async def get_product(product_id: UUID, session: CurrentSession, db: DbSession) -> ProductPage:
    return await service.get_product_page(db, session_id=session.id, product_id=product_id)
