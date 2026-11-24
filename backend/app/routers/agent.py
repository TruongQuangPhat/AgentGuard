"""Agent run endpoints (SPEC §8.5). Logic lands in P2."""

from uuid import UUID

from fastapi import APIRouter, Depends, status
from fastapi.responses import StreamingResponse

from app.auth import get_current_session
from app.routers.common import error_responses, not_implemented
from app.schemas.agent import AgentRunCreate, AgentRunCreated, RunDetail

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
async def create_run(body: AgentRunCreate) -> AgentRunCreated:
    not_implemented()


@router.get(
    "/runs/{run_id}",
    response_model=RunDetail,
    responses=error_responses(401, 404, 422),
    summary="Run detail with every event so far",
)
async def get_run(run_id: UUID) -> RunDetail:
    not_implemented()


@router.get(
    "/runs/{run_id}/events",
    # P2 replaces the stub with the DB-polling event stream (SPEC §10.3).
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
async def stream_run_events(run_id: UUID) -> StreamingResponse:
    not_implemented()
