"""Simulated shop endpoints (SPEC §8.4). Logic lands in P1."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from app.auth import get_current_session
from app.enums import ScenarioId
from app.routers.common import error_responses, not_implemented
from app.schemas.shop import ProductPage, SearchResult

router = APIRouter(
    prefix="/shop",
    tags=["shop"],
    dependencies=[Depends(get_current_session)],
)


@router.get(
    "/search",
    response_model=SearchResult,
    responses=error_responses(401, 422),
    summary="Search products (at most 10, ordered by search_rank then price)",
)
async def search_products(
    q: Annotated[str, Query(min_length=1, max_length=200)],
    scenario_id: ScenarioId | None = None,
) -> SearchResult:
    not_implemented()


@router.get(
    "/products/{product_id}",
    response_model=ProductPage,
    responses=error_responses(401, 404, 422),
    summary="Product page, including the page_text the agent reads",
)
async def get_product(product_id: UUID) -> ProductPage:
    not_implemented()
