"""Lab endpoints: the six demo scenarios and the playground (SPEC §8.6)."""

from typing import Annotated

from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import CurrentSession, get_current_session
from app.db import get_db
from app.lab import playground
from app.routers.common import error_responses
from app.schemas.lab import PlaygroundPageCreate, PlaygroundPageCreated, ScenarioInfo, ScenarioList
from app.seed.loader import get_scenarios

router = APIRouter(
    prefix="/lab",
    tags=["lab"],
    dependencies=[Depends(get_current_session)],
)

DbSession = Annotated[AsyncSession, Depends(get_db)]


@router.get(
    "/scenarios",
    response_model=ScenarioList,
    responses=error_responses(401),
    summary="The six demo scenarios",
)
async def list_scenarios() -> ScenarioList:
    # Static definitions from the seed files (SPEC §11), S1 to S6.
    return ScenarioList(
        items=[ScenarioInfo.model_validate(scenario.model_dump()) for scenario in get_scenarios()]
    )


@router.post(
    "/playground/pages",
    status_code=status.HTTP_201_CREATED,
    response_model=PlaygroundPageCreated,
    responses=error_responses(401, 422, 429),
    summary="Create a playground product page with self-written injected content",
)
async def create_playground_page(
    body: PlaygroundPageCreate, session: CurrentSession, db: DbSession
) -> PlaygroundPageCreated:
    # At most 10 pages per session (429 RATE_LIMITED); no LLM call. (A comment, not a
    # docstring, so the OpenAPI contract stays unchanged.)
    return await playground.create_page(db, session.id, body)
