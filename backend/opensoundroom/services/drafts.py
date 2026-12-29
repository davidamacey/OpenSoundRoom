"""Drafts: prepare a job, let a person change it, and queue it only when they approve."""

from __future__ import annotations

from datetime import timedelta
from typing import cast
from uuid import UUID

from ..cursors import decode, encode
from ..db.models import DraftRow
from ..errors import SoundError, not_found
from ..repositories import drafts as rows
from ..repositories.jobs import After
from ..resources import Resources
from ..schemas.drafts import (
    Draft,
    DraftChange,
    DraftLinks,
    DraftPage,
    DraftRequest,
    DraftSource,
    DraftState,
)
from ..schemas.jobs import JobRequest, MusicRequest, SoundEffectParams, SoundEffectRequest
from ..schemas.operations import SoundOperation
from . import job_views
from .jobs import Jobs
from .operations import PARAMS

# How many drafts may wait for a yes.
MAX_OPEN = 200
# How long an unapproved draft is kept.
KEPT = timedelta(days=30)


def _closed() -> SoundError:
    return SoundError(409, "draft_closed", "This draft was approved or discarded already.")


def _outdated() -> SoundError:
    return SoundError(409, "draft_changed", "This draft was changed meanwhile. Read it again.")


def _job_request(operation: str, params: dict[str, object]) -> JobRequest:
    """The draft as the job it would be."""
    if operation == "music":
        return MusicRequest.model_validate({"operation": operation, "params": params})
    return SoundEffectRequest.model_validate({"operation": operation, "params": params})


class Drafts:
    """The draft service."""

    def __init__(self, resources: Resources, jobs: Jobs) -> None:
        self.resources = resources
        self.jobs = jobs

    def _shown(self, row: DraftRow) -> Draft:
        source = None if row.source is None else DraftSource.model_validate(row.source)
        chat = self.resources.settings.chat_url.rstrip("/")
        params = PARAMS[cast("SoundOperation", row.operation)].model_validate(row.params)
        return Draft(
            draft_id=row.public_id,
            operation=cast("SoundOperation", row.operation),
            params=cast("SoundEffectParams", params),
            state=cast("DraftState", row.state),
            version=row.version,
            source=source,
            chat_url=f"{chat}/c/{source.chat_id}" if chat and source and source.chat_id else None,
            links=DraftLinks(ui=f"/drafts/{row.public_id}"),
            job=None if row.job is None else job_views.history_job(row.job),
            created_at=row.created_at,
            updated_at=row.updated_at,
            expires_at=None if row.state == "approved" else row.created_at + KEPT,
        )

    async def _row(self, draft_id: UUID) -> DraftRow:
        async with self.resources.sessions() as session:
            row = await rows.one(session, draft_id)
        if row is None:
            raise not_found()
        return row

    async def get(self, draft_id: UUID) -> Draft:
        """One draft, with its job once there is one."""
        return self._shown(await self._row(draft_id))

    async def create(self, request: DraftRequest) -> Draft:
        """Store a draft whose options a job would take."""
        params = request.params.model_dump(mode="json")
        await self.jobs.plan(_job_request(request.operation, params))
        source = None if request.source is None else request.source.model_dump(mode="json")
        async with self.resources.sessions() as session:
            await rows.lock_creation(session)
            if await rows.open_count(session) >= MAX_OPEN:
                message = "Too many drafts wait. Approve or discard some."
                raise SoundError(429, "too_many_drafts", message)
            draft_id = await rows.add(session, request.operation, params, source)
            await session.commit()
        return await self.get(draft_id)

    async def change(self, draft_id: UUID, wanted: DraftChange) -> Draft:
        """Replace the options of an open draft, from its present version only."""
        row = await self._row(draft_id)
        if wanted.operation != row.operation:
            message = f"This draft is for {row.operation}."
            raise SoundError(422, "bad_params", message, field="operation")
        params = wanted.params.model_dump(mode="json")
        await self.jobs.plan(_job_request(wanted.operation, params))
        async with self.resources.sessions() as session:
            changed = await rows.change(session, draft_id, wanted.version, params)
            await session.commit()
        if not changed:
            raise _outdated() if (await self._row(draft_id)).state == "draft" else _closed()
        return await self.get(draft_id)

    async def approve(self, draft_id: UUID, version: int) -> Draft:
        """Queue the job of this very version. A second approval answers the same job."""
        row = await self._row(draft_id)
        if row.state == "draft" and row.version == version:
            new = await self.jobs.plan(_job_request(row.operation, row.params))
            async with self.resources.sessions() as session:
                job = await self.jobs.add(session, new)
                won = await rows.approve(session, draft_id, version, job)
                # Without the commit the new job is rolled back with the session.
                if won:
                    await session.commit()
            if won:
                await self.jobs.wake(new)
            row = await self._row(draft_id)
        if row.state == "approved":
            return self._shown(row)
        raise _closed() if row.state == "discarded" else _outdated()

    async def discard(self, draft_id: UUID) -> None:
        """Set an unapproved draft aside; the sweep removes it later."""
        async with self.resources.sessions() as session:
            discarded = await rows.discard(session, draft_id)
            await session.commit()
        if not discarded:
            await self._row(draft_id)
            raise _closed()

    async def list(self, cursor: str | None, limit: int) -> DraftPage:
        """The drafts that wait, newest first, by keyset."""
        after = None if cursor is None else decode(cursor)
        async with self.resources.sessions() as session:
            found = await rows.page(session, after, limit + 1)
        shown = found[:limit]
        last = After(shown[-1].created_at, shown[-1].public_id) if len(found) > limit else None
        return DraftPage(
            items=[self._shown(row) for row in shown],
            next_cursor=encode(last) if last else None,
        )
