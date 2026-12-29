"""SQL for drafts. Each statement names the index it uses; tests/db reads the plans.

As with jobs, a state only changes in a statement that says what it leaves: an edit and an approval
also name the version they are based on.
"""

from __future__ import annotations

import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Any, cast

from sqlalchemy import (
    Executable,
    Select,
    delete,
    func,
    insert,
    literal_column,
    select,
    tuple_,
    update,
)
from sqlalchemy.engine import CursorResult
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from ..db.models import DraftRow, JobRow, OutputRow
from ..schemas.operations import SoundOperation
from .jobs import After

# The two-number advisory lock of jobs (jobs.py), with a second number of its own.
_LOCK = (5773, 4)
# Written out and not bound: the planner matches them to the partial index, whose condition an open
# draft meets.
_OPEN = DraftRow.state == literal_column("'draft'")
_UNAPPROVED = DraftRow.state != literal_column("'approved'")
_WITH_JOB = (
    selectinload(DraftRow.job).selectinload(JobRow.outputs).selectinload(OutputRow.library_item)
)


async def _changed(session: AsyncSession, statement: Executable) -> bool:
    result = await session.execute(statement)
    return bool(cast("CursorResult[Any]", result).rowcount)


async def lock_creation(session: AsyncSession) -> None:
    """One creation at a time, until the commit: the bound on open drafts holds."""
    await session.execute(select(func.pg_advisory_xact_lock(*_LOCK)))


def open_count_statement() -> Select[int]:
    """ix_drafts_unapproved, which holds no approved draft."""
    return select(func.count()).select_from(DraftRow).where(_OPEN)


async def open_count(session: AsyncSession) -> int:
    """How many drafts wait."""
    return (await session.execute(open_count_statement())).scalar_one()


async def add(
    session: AsyncSession,
    operation: SoundOperation,
    params: dict[str, Any],
    source: dict[str, Any] | None,
) -> uuid.UUID:
    """The new draft's id."""
    statement = (
        insert(DraftRow)
        .values(operation=operation, params=params, source=source)
        .returning(DraftRow.public_id)
    )
    return (await session.execute(statement)).scalar_one()


def one_statement(public_id: uuid.UUID) -> Select[DraftRow]:
    """uq_drafts_public_id; its job by pk_jobs, its outputs by ix_outputs_job_id."""
    return select(DraftRow).where(DraftRow.public_id == public_id).options(_WITH_JOB)


async def one(session: AsyncSession, public_id: uuid.UUID) -> DraftRow | None:
    """A draft with its job."""
    return (await session.execute(one_statement(public_id))).scalar_one_or_none()


def change_statement(public_id: uuid.UUID, version: int, params: dict[str, Any]) -> Executable:
    """uq_drafts_public_id."""
    return (
        update(DraftRow)
        .where(DraftRow.public_id == public_id, _OPEN, DraftRow.version == version)
        .values(params=params, version=DraftRow.version + 1, updated_at=func.now())
    )


async def change(
    session: AsyncSession, public_id: uuid.UUID, version: int, params: dict[str, Any]
) -> bool:
    """Replace the options of an open draft of this version."""
    return await _changed(session, change_statement(public_id, version, params))


def approve_statement(public_id: uuid.UUID, version: int, job: uuid.UUID) -> Executable:
    """uq_drafts_public_id; the job's key by uq_jobs_public_id."""
    key = select(JobRow.id).where(JobRow.public_id == job).scalar_subquery()
    return (
        update(DraftRow)
        .where(DraftRow.public_id == public_id, _OPEN, DraftRow.version == version)
        .values(state="approved", job_id=key, updated_at=func.now())
    )


async def approve(
    session: AsyncSession, public_id: uuid.UUID, version: int, job: uuid.UUID
) -> bool:
    """Tie an open draft of this version to the job it became. A second approval waits for the
    first's commit and then changes nothing."""
    return await _changed(session, approve_statement(public_id, version, job))


def discard_statement(public_id: uuid.UUID) -> Executable:
    """uq_drafts_public_id."""
    return (
        update(DraftRow)
        .where(DraftRow.public_id == public_id, DraftRow.state != "approved")
        .values(state="discarded", updated_at=func.now())
    )


async def discard(session: AsyncSession, public_id: uuid.UUID) -> bool:
    """False for an approved draft, or none."""
    return await _changed(session, discard_statement(public_id))


def page_statement(after: After | None, limit: int) -> Select[DraftRow]:
    """The open drafts, newest first: ix_drafts_unapproved."""
    statement = select(DraftRow).where(_OPEN).options(_WITH_JOB)
    if after is not None:
        place = tuple_(DraftRow.created_at, DraftRow.public_id)
        statement = statement.where(place < (after.created_at, after.public_id))
    return statement.order_by(DraftRow.created_at.desc(), DraftRow.public_id.desc()).limit(limit)


async def page(session: AsyncSession, after: After | None, limit: int) -> Sequence[DraftRow]:
    """At most ``limit`` open drafts."""
    return (await session.execute(page_statement(after, limit))).scalars().all()


def purge_statement(before: datetime) -> Executable:
    """ix_drafts_unapproved."""
    return delete(DraftRow).where(_UNAPPROVED, DraftRow.created_at < before)


async def purge(session: AsyncSession, before: datetime) -> None:
    """Remove the unapproved drafts made before this."""
    await session.execute(purge_statement(before))
