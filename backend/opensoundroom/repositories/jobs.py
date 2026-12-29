"""SQL for jobs. Each statement names the index it uses; tests/db reads the plans.

A state only changes in a statement that says which state it leaves, so two processes never both
win: a cancel and a worker's claim, or a worker and the sweep that gave its job away.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any, cast

from sqlalchemy import (
    Executable,
    Select,
    case,
    delete,
    func,
    literal_column,
    select,
    tuple_,
    update,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..db.models import JobRow, OutputRow
from ..schemas.jobs import JobStatus
from ..schemas.operations import OperationId

ENDED: tuple[JobStatus, ...] = ("succeeded", "failed", "cancelled")

# Written out in the SQL and not bound: the planner matches them to the partial indexes.
_WAITS = JobRow.status == literal_column("'queued'")
_HELD = JobRow.status.in_([literal_column("'running'"), literal_column("'cancelling'")])
_WITH_OUTPUTS = selectinload(JobRow.outputs).selectinload(OutputRow.library_item)
# The first half of the two-number advisory lock, so that nothing else uses the same lock.
_SUBMIT_LOCK = 5773
_LOCK_OF: dict[OperationId, int] = {"music": 1, "sound_effect": 2, "library_import": 3}


@dataclass(frozen=True)
class NewJob:
    """What a submission stores."""

    operation: OperationId
    queue: str
    params: dict[str, Any]
    model: dict[str, Any] | None
    summary: str
    idempotency_key: str | None
    request_sha256: bytes


@dataclass(frozen=True)
class After:
    """The last job of the page before."""

    created_at: datetime
    public_id: uuid.UUID


async def _changed(session: AsyncSession, statement: Executable) -> int:
    result = await session.execute(statement)
    return cast("CursorResult[Any]", result).rowcount


async def lock_submissions(session: AsyncSession, operation: OperationId) -> None:
    """One submission of an operation at a time, until the commit: the bound of the queue holds."""
    await session.execute(select(func.pg_advisory_xact_lock(_SUBMIT_LOCK, _LOCK_OF[operation])))


def waiting_statement(operation: OperationId) -> Select[int]:
    """How many jobs of an operation wait. ix_jobs_waiting, which holds only the bounded queue."""
    return select(func.count()).select_from(JobRow).where(_WAITS, JobRow.operation == operation)


async def waiting(session: AsyncSession, operation: OperationId) -> int:
    """How many jobs of an operation wait."""
    return (await session.execute(waiting_statement(operation))).scalar_one()


async def add(session: AsyncSession, new: NewJob) -> uuid.UUID | None:
    """The new job's id, or nothing when its idempotency key was taken in the meantime."""
    statement = (
        insert(JobRow)
        .values(
            operation=new.operation,
            queue=new.queue,
            params=new.params,
            model=new.model,
            summary=new.summary,
            idempotency_key=new.idempotency_key,
            request_sha256=new.request_sha256,
        )
        .on_conflict_do_nothing(index_elements=[JobRow.idempotency_key])
        .returning(JobRow.public_id)
    )
    return (await session.execute(statement)).scalar_one_or_none()


@dataclass(frozen=True)
class Known:
    """An earlier job under an idempotency key."""

    public_id: uuid.UUID
    status: JobStatus
    request_sha256: bytes


def by_key_statement(key: str) -> Select[uuid.UUID, str, bytes]:
    """uq_jobs_idempotency_key."""
    return select(JobRow.public_id, JobRow.status, JobRow.request_sha256).where(
        JobRow.idempotency_key == key
    )


async def by_key(session: AsyncSession, key: str) -> Known | None:
    """The job of an idempotency key."""
    row = (await session.execute(by_key_statement(key))).one_or_none()
    return None if row is None else Known(row[0], cast("JobStatus", row[1]), row[2])


def one_statement(public_id: uuid.UUID) -> Select[JobRow]:
    """uq_jobs_public_id; then the outputs by ix_outputs_job_id and their library items."""
    return select(JobRow).where(JobRow.public_id == public_id).options(_WITH_OUTPUTS)


async def one(session: AsyncSession, public_id: uuid.UUID) -> JobRow | None:
    """A job with its outputs."""
    return (await session.execute(one_statement(public_id))).scalar_one_or_none()


def status_statement(public_id: uuid.UUID) -> Select[str]:
    """uq_jobs_public_id."""
    return select(JobRow.status).where(JobRow.public_id == public_id)


async def status(session: AsyncSession, public_id: uuid.UUID) -> JobStatus | None:
    """Where a job is."""
    found = (await session.execute(status_statement(public_id))).scalar_one_or_none()
    return cast("JobStatus | None", found)


def page_statement(
    after: After | None, limit: int, operation: OperationId | None, status_: JobStatus | None
) -> Select[JobRow]:
    """The history, newest first: ix_jobs_created_at_public_id, or the index of the filter
    (ix_jobs_status_..., ix_jobs_operation_...)."""
    statement = select(JobRow).options(_WITH_OUTPUTS)
    if operation is not None:
        statement = statement.where(JobRow.operation == operation)
    if status_ is not None:
        statement = statement.where(JobRow.status == status_)
    if after is not None:
        # The cursor's own values and no look-up of its row, which may be deleted by now.
        place = tuple_(JobRow.created_at, JobRow.public_id)
        statement = statement.where(place < (after.created_at, after.public_id))
    return statement.order_by(JobRow.created_at.desc(), JobRow.public_id.desc()).limit(limit)


async def page(
    session: AsyncSession,
    after: After | None,
    limit: int,
    operation: OperationId | None,
    status_: JobStatus | None,
) -> Sequence[JobRow]:
    """At most ``limit`` jobs with their outputs."""
    rows = await session.execute(page_statement(after, limit, operation, status_))
    return rows.scalars().all()


def cancel_statement(public_id: uuid.UUID) -> Executable:
    """uq_jobs_public_id."""
    waits = JobRow.status == "queued"
    return (
        update(JobRow)
        .where(JobRow.public_id == public_id, JobRow.status.in_(["queued", "running"]))
        .values(
            status=case((waits, "cancelled"), else_="cancelling"),
            summary=case((waits, "Cancelled"), else_="Stopping"),
            finished_at=case((waits, func.now()), else_=None),
        )
    )


async def cancel(session: AsyncSession, public_id: uuid.UUID) -> None:
    """End a waiting job; ask the worker of a running one to stop."""
    await session.execute(cancel_statement(public_id))


async def remove(session: AsyncSession, key: int) -> bool:
    """Delete an ended job; its outputs go with it. pk_jobs."""
    return bool(
        await _changed(session, delete(JobRow).where(JobRow.id == key, JobRow.status.in_(ENDED)))
    )


# The worker's side.


def claim_statement(queue: str) -> Executable:
    """Take the oldest waiting job of a queue. ix_jobs_waiting; a row another worker is taking is
    passed over."""
    oldest = (
        select(JobRow.id)
        .where(JobRow.queue == queue, _WAITS)
        .order_by(JobRow.id)
        .limit(1)
        .with_for_update(skip_locked=True)
        .scalar_subquery()
    )
    return (
        update(JobRow)
        .where(JobRow.id == oldest)
        .values(
            status="running",
            attempt=JobRow.attempt + 1,
            progress=0,
            summary="Starting",
            heartbeat_at=func.now(),
        )
        .returning(JobRow)
    )


async def claim(session: AsyncSession, queue: str) -> JobRow | None:
    """The job to run now, or nothing."""
    return cast(
        "JobRow | None", (await session.execute(claim_statement(queue))).scalar_one_or_none()
    )


async def beat(
    session: AsyncSession, key: int, attempt: int, progress: float, summary: str
) -> JobStatus | None:
    """A sign of life with how far the job is. The job's state, or nothing when it is no longer
    this worker's. pk_jobs."""
    found = await session.execute(
        update(JobRow)
        .where(JobRow.id == key, JobRow.attempt == attempt, _HELD)
        .values(
            heartbeat_at=func.now(),
            progress=progress,
            summary=case((JobRow.status == "running", summary), else_=JobRow.summary),
        )
        .returning(JobRow.status)
    )
    return cast("JobStatus | None", found.scalar_one_or_none())


@dataclass(frozen=True)
class End:
    """How a job ended."""

    status: JobStatus
    summary: str
    error: str | None = None


async def finish(session: AsyncSession, key: int, attempt: int, end: End) -> JobStatus | None:
    """End a job this worker holds. One that is being cancelled ends as cancelled, whatever came of
    it. The state it got, or nothing when it is no longer this worker's. pk_jobs."""
    stops = JobRow.status == "cancelling"
    progress = 1.0 if end.status == "succeeded" else JobRow.progress
    found = await session.execute(
        update(JobRow)
        .where(JobRow.id == key, JobRow.attempt == attempt, _HELD)
        .values(
            status=case((stops, "cancelled"), else_=end.status),
            summary=case((stops, "Cancelled"), else_=end.summary),
            error=case((stops, None), else_=end.error),
            progress=case((stops, JobRow.progress), else_=progress),
            finished_at=func.now(),
        )
        .returning(JobRow.status)
    )
    return cast("JobStatus | None", found.scalar_one_or_none())


async def put_back(session: AsyncSession, key: int, attempt: int, why: str) -> bool:
    """Have a running job wait again, first in its queue. The attempt does not count. pk_jobs."""
    statement = (
        update(JobRow)
        .where(JobRow.id == key, JobRow.attempt == attempt, JobRow.status == "running")
        .values(status="queued", summary=why, progress=0, attempt=JobRow.attempt - 1)
    )
    return bool(await _changed(session, statement))


# The sweep.


def give_up_statement(before: datetime, attempts: int) -> Executable:
    """End the held jobs without a sign of life since ``before``. ix_jobs_held."""
    cancelling = JobRow.status == "cancelling"
    again = JobRow.attempt < attempts
    return (
        update(JobRow)
        .where(_HELD, JobRow.heartbeat_at < before)
        .values(
            status=case((cancelling, "cancelled"), (again, "queued"), else_="failed"),
            summary=case(
                (cancelling, "Cancelled"),
                (again, "Waiting: the worker stopped, so it starts again"),
                else_="Failed",
            ),
            error=case(
                (cancelling, None), (again, None), else_="The worker stopped while it ran this."
            ),
            finished_at=case((cancelling, func.now()), (again, None), else_=func.now()),
            progress=0,
        )
    )


async def give_up(session: AsyncSession, before: datetime, attempts: int) -> int:
    """How many jobs were taken from a worker that is gone."""
    return await _changed(session, give_up_statement(before, attempts))


def ended_statement(public_ids: Sequence[uuid.UUID]) -> Select[uuid.UUID]:
    """uq_jobs_public_id."""
    return select(JobRow.public_id).where(
        JobRow.public_id.in_(public_ids), JobRow.status.in_(ENDED)
    )


async def ended(session: AsyncSession, public_ids: Sequence[uuid.UUID]) -> Sequence[uuid.UUID]:
    """Which of these jobs have ended: no worker takes one of them again."""
    return (await session.execute(ended_statement(public_ids))).scalars().all()


def waiting_queues_statement() -> Select[str]:
    """The queues where a job waits. ix_jobs_waiting or ix_jobs_status_...: either reads only the
    waiting rows."""
    return select(JobRow.queue).where(_WAITS).distinct()


async def waiting_queues(session: AsyncSession) -> Sequence[str]:
    """The queues where a job waits."""
    return (await session.execute(waiting_queues_statement())).scalars().all()
