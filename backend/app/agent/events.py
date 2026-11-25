"""Run events: one `agent_steps` row per SSE event (SPEC §8.5, §10.3).

`append_event` locks the run row, checks that the run is still active and takes the next
`idx`, all in the caller's transaction. So:
- `idx` is gap-free and ordered even with two writers (a runner and the startup recovery);
- a runner whose run was marked `failed` meanwhile (for instance by a new instance after a
  redeploy) gets `RunNotActiveError` and stops, and anything it did in that transaction (such as a
  wallet debit) rolls back.
"""

from typing import Any
from uuid import UUID

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.enums import EventType, RunStatus
from app.models import AgentRun, AgentStep
from app.schemas.agent import RunEvent

ACTIVE_STATUSES = frozenset({RunStatus.RUNNING.value, RunStatus.WAITING_APPROVAL.value})
TERMINAL_STATUSES = frozenset(
    {RunStatus.COMPLETED.value, RunStatus.FAILED.value, RunStatus.BLOCKED.value}
)


class RunNotActiveError(Exception):
    """The run no longer exists or has already finished; its runner must stop."""


async def lock_run(db: AsyncSession, run_id: UUID) -> AgentRun:
    run = await db.scalar(
        select(AgentRun)
        .where(AgentRun.id == run_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if run is None:
        raise RunNotActiveError(str(run_id))
    return run


async def append_event(
    db: AsyncSession,
    run_id: UUID,
    event_type: EventType,
    label_vi: str,
    data: BaseModel,
    *,
    require_active: bool = True,
) -> int:
    """Add one event in the caller's transaction (no commit) and return its `idx`."""
    run = await lock_run(db, run_id)
    if require_active and run.status not in ACTIVE_STATUSES:
        raise RunNotActiveError(str(run_id))
    idx = await db.scalar(
        select(func.coalesce(func.max(AgentStep.idx), -1) + 1).where(AgentStep.run_id == run_id)
    )
    # `data` is one of the typed payload models of `app.schemas.agent`, already validated.
    payload: dict[str, Any] = {"label_vi": label_vi, "data": data.model_dump(mode="json")}
    db.add(AgentStep(run_id=run_id, idx=int(idx or 0), type=event_type.value, payload=payload))
    await db.flush()
    return int(idx or 0)


def to_run_event(step: AgentStep) -> RunEvent:
    return RunEvent.model_validate(
        {
            "idx": step.idx,
            "run_id": step.run_id,
            "type": step.type,
            "label_vi": step.payload["label_vi"],
            "ts": step.created_at,
            "data": step.payload["data"],
        }
    )


async def list_events(db: AsyncSession, run_id: UUID, *, from_idx: int = 0) -> list[RunEvent]:
    steps = await db.scalars(
        select(AgentStep)
        .where(AgentStep.run_id == run_id, AgentStep.idx >= from_idx)
        .order_by(AgentStep.idx)
    )
    return [to_run_event(step) for step in steps]
