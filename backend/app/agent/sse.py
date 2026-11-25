"""Server-Sent Events for one run (SPEC §8.5, §10.3, D048, D071).

The stream reads `agent_steps` from the database (no in-memory queue), so reconnects and
several viewers all see the same events:
- every connection replays from `idx` 0, then follows new events live; the client drops
  duplicates by `idx` (`Last-Event-ID` is ignored);
- a `: ping` comment every 15 seconds keeps proxies from closing an idle connection;
- once the run has finished and every event has been sent, the stream ends;
- a connection is closed after `MAX_STREAM_S` anyway, and the client reconnects.
"""

import asyncio
import time
from collections.abc import AsyncIterator, Awaitable, Callable
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.agent.events import TERMINAL_STATUSES, list_events
from app.db import get_sessionmaker
from app.models import AgentRun
from app.schemas.agent import RunEvent

POLL_INTERVAL_S = 0.4
HEARTBEAT_S = 15.0
# Below the request duration limits of common proxies; the client reconnects after it.
MAX_STREAM_S = 12 * 60

SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "X-Accel-Buffering": "no",
}

PING = ": ping\n\n"
# Sent first so that proxies forward the response headers right away.
OPENING = ": connected\n\n"


def format_event(event: RunEvent) -> str:
    """`id`, `event` and a single-line JSON `data` (JSON escapes every newline)."""
    root = event.root
    return f"id: {root.idx}\nevent: {root.type}\ndata: {event.model_dump_json()}\n\n"


async def run_event_stream(
    run_id: UUID,
    *,
    is_disconnected: Callable[[], Awaitable[bool]],
    sessionmaker: async_sessionmaker[AsyncSession] | None = None,
    poll_interval_s: float = POLL_INTERVAL_S,
    heartbeat_s: float = HEARTBEAT_S,
    max_stream_s: float = MAX_STREAM_S,
    clock: Callable[[], float] = time.monotonic,
) -> AsyncIterator[str]:
    sessionmaker = sessionmaker or get_sessionmaker()
    started = last_sent = clock()
    next_idx = 0
    yield OPENING
    while True:
        async with sessionmaker() as db:
            # Status first: the closing events commit together with the final status, so once
            # the status is terminal, the events query below sees every event.
            status = await db.scalar(select(AgentRun.status).where(AgentRun.id == run_id))
            events = await list_events(db, run_id, from_idx=next_idx)
        for event in events:
            next_idx = event.root.idx + 1
            last_sent = clock()
            yield format_event(event)
        if status is None or status in TERMINAL_STATUSES:
            return
        if await is_disconnected() or clock() - started >= max_stream_s:
            return
        if clock() - last_sent >= heartbeat_s:
            last_sent = clock()
            yield PING
        await asyncio.sleep(poll_interval_s)
