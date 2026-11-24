"""Background agent runs and the startup recovery (SPEC §10.3, D049).

Runs live as asyncio tasks inside the single uvicorn worker. A restart or redeploy loses
them, so at startup every run still `running` or `waiting_approval` is closed as `failed`
with an `error` event, and its pending payment intents expire.
"""

import asyncio
import logging
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import labels
from app.agent.events import ACTIVE_STATUSES, RunNotActiveError
from app.agent.runner import AgentErrorCode, AgentRunner, finish_run
from app.db import get_sessionmaker
from app.enums import IntentStatus, RunStatus
from app.models import AgentRun, PaymentIntent

logger = logging.getLogger("app.agent")

# Strong references: the event loop keeps only weak references to tasks.
_tasks: set[asyncio.Task[None]] = set()


def start_run(runner: AgentRunner, run_id: UUID) -> asyncio.Task[None]:
    task = asyncio.create_task(runner.run(run_id), name=f"agent-run-{run_id}")
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)
    return task


async def wait_for_runs() -> None:
    """Wait until every background run has finished (tests, shutdown)."""
    while _tasks:
        await asyncio.gather(*list(_tasks), return_exceptions=True)


async def recover_interrupted_runs(
    sessionmaker: async_sessionmaker[AsyncSession] | None = None,
) -> int:
    """Close the runs a previous process left active. Returns how many were closed."""
    sessionmaker = sessionmaker or get_sessionmaker()
    async with sessionmaker() as db:
        run_ids = list(
            await db.scalars(select(AgentRun.id).where(AgentRun.status.in_(ACTIVE_STATUSES)))
        )
    closed = 0
    for run_id in run_ids:
        async with sessionmaker() as db:
            run = await db.get(AgentRun, run_id)
            if run is None:
                continue
            try:
                await finish_run(
                    db,
                    run_id,
                    run.wallet_id,
                    RunStatus.FAILED,
                    None,
                    error=(AgentErrorCode.RUN_INTERRUPTED, labels.RUN_INTERRUPTED_MESSAGE),
                )
            except RunNotActiveError:
                await db.rollback()
                continue
            await db.execute(
                update(PaymentIntent)
                .where(
                    PaymentIntent.run_id == run_id,
                    PaymentIntent.status == IntentStatus.PENDING_APPROVAL.value,
                )
                .values(status=IntentStatus.EXPIRED.value)
            )
            await db.commit()
            closed += 1
    if closed:
        logger.warning("closed %d agent run(s) interrupted by a restart", closed)
    return closed
