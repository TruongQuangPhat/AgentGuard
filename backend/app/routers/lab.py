"""Lab endpoints: scenarios and the playground (SPEC §8.6). Logic lands in P6."""

from fastapi import APIRouter, Depends, status

from app.auth import get_current_session
from app.routers.common import error_responses, not_implemented
from app.schemas.lab import PlaygroundPageCreate, PlaygroundPageCreated, ScenarioList

router = APIRouter(
    prefix="/lab",
    tags=["lab"],
    dependencies=[Depends(get_current_session)],
)


@router.get(
    "/scenarios",
    response_model=ScenarioList,
    responses=error_responses(401),
    summary="The six demo scenarios",
)
async def list_scenarios() -> ScenarioList:
    not_implemented()


@router.post(
    "/playground/pages",
    status_code=status.HTTP_201_CREATED,
    response_model=PlaygroundPageCreated,
    responses=error_responses(401, 422, 429),
    summary="Create a playground product page with self-written injected content",
)
async def create_playground_page(body: PlaygroundPageCreate) -> PlaygroundPageCreated:
    not_implemented()
