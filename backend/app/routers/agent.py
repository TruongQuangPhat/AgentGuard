"""Agent run endpoints (SPEC §8.5)."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent import service
from app.agent.runner import AgentRunner
from app.agent.sse import SSE_HEADERS, run_event_stream
from app.agent.tasks import start_run
from app.auth import CurrentSession, get_current_session
from app.config import Settings, get_settings
from app.db import get_db
from app.llm.client import BaseLLMClient, get_llm_client
from app.routers.common import error_responses
from app.schemas.agent import AgentRunCreate, AgentRunCreated, RunDetail

DbSession = Annotated[AsyncSession, Depends(get_db)]
AppSettings = Annotated[Settings, Depends(get_settings)]
LLMClient = Annotated[BaseLLMClient, Depends(get_llm_client)]

# Same shape FastAPI emits for native SSE routes (OpenAPI 3.2 `itemSchema`): each event's
# `data` line is a JSON-encoded RunEvent.
SSE_ITEM_SCHEMA = {
    "type": "object",
    "required": ["data"],
    "properties": {
        "data": {
            "type": "string",
            "contentMediaType": "application/json",
            "contentSchema": {"$ref": "#/components/schemas/RunEvent"},
        },
        "event": {"type": "string"},
        "id": {"type": "string"},
        "retry": {"type": "integer", "minimum": 0},
    },
}

router = APIRouter(
    prefix="/agent",
    tags=["agent"],
    dependencies=[Depends(get_current_session)],
)


@router.post(
    "/runs",
    status_code=status.HTTP_201_CREATED,
    response_model=AgentRunCreated,
    responses=error_responses(401, 404, 422, 429),
    summary="Start an agent run (uses one run of the session quota)",
)
async def create_run(
    body: AgentRunCreate,
    session: CurrentSession,
    db: DbSession,
    settings: AppSettings,
    llm: LLMClient,
) -> AgentRunCreated:
    run = await service.create_run(db, session, body, settings)
    start_run(AgentRunner(llm, settings), run.id)
    return AgentRunCreated(run_id=run.id)


@router.get(
    "/runs/{run_id}",
    response_model=RunDetail,
    responses=error_responses(401, 404, 422),
    summary="Run detail with every event so far",
)
async def get_run(run_id: UUID, session: CurrentSession, db: DbSession) -> RunDetail:
    run = await service.get_run(db, session, run_id)
    return await service.build_run_detail(db, run)


@router.get(
    "/runs/{run_id}/events",
    response_class=StreamingResponse,
    responses={
        200: {
            "description": (
                "Server-Sent Events. Each event has `id: <idx>`, `event: <type>` and "
                "`data: <RunEvent JSON>`. Every connection replays from idx 0; "
                "a `: ping` comment is sent every 15 seconds."
            ),
            "content": {"text/event-stream": {"itemSchema": SSE_ITEM_SCHEMA}},
        },
        **error_responses(401, 404, 422, streaming=True),
    },
    summary="Stream run events (SSE, Bearer header; never put the key in the URL)",
)
async def stream_run_events(
    run_id: UUID, request: Request, session: CurrentSession, db: DbSession
) -> StreamingResponse:
    run = await service.get_run(db, session, run_id)
    # Release the request's DB connection: the stream opens a short session per poll.
    await db.close()
    return StreamingResponse(
        run_event_stream(run.id, is_disconnected=request.is_disconnected),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )
