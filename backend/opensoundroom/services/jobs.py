"""Jobs: submit, watch, cancel, list and delete, and the files they made."""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import cast
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from ..cursors import decode, encode
from ..errors import SoundError, not_found
from ..library.sources import check_item_id, require_ready
from ..presence import read as read_workers
from ..queue import QueueName, QueueUnavailable
from ..repositories import jobs as rows
from ..repositories import outputs
from ..resources import Resources
from ..schemas.common import Licence
from ..schemas.jobs import (
    HistoryJob,
    Job,
    JobAccepted,
    JobPage,
    JobRequest,
    JobStatus,
    LibraryImportRequest,
)
from ..schemas.models import ModelInfo
from ..schemas.operations import OperationId, Operations
from . import job_views
from .files import output_path
from .model_state import NO_WORKER, why_not
from .models import ModelRegistry
from .operations import describe, model_for
from .preferences import library_access, preferred_models

log = logging.getLogger(__name__)

# How many jobs of an operation may wait: hours of work for one card.
MAX_WAITING: dict[OperationId, int] = {"music": 20, "sound_effect": 50, "library_import": 50}
FULL_RETRY_AFTER_S = 60
POLL_S = 0.5
# What a new job says, until a worker takes it or says why not.
WAITS_TURN = "Waiting for its turn"


@dataclass(frozen=True)
class ServedFile:
    """A file to send, with the name a browser saves it under."""

    path: Path
    media_type: str
    filename: str


def _fingerprint(request: JobRequest) -> bytes:
    """Of the whole request: the same key with any other request is a conflict."""
    body = json.dumps(request.model_dump(mode="json"), sort_keys=True)
    return hashlib.sha256(body.encode()).digest()


def _model_facts(model: ModelInfo) -> dict[str, object]:
    """What an output will say about its model, as it is now."""
    licence = Licence.model_validate(model.licence.model_dump(include=set(Licence.model_fields)))
    return {"id": model.id, "revision": model.revision, "licence": licence.model_dump()}


def _accepted(public_id: UUID, status: JobStatus) -> JobAccepted:
    return JobAccepted(job_id=public_id, status=status, poll=f"/v1/jobs/{public_id}")


class Jobs:
    """The job service."""

    def __init__(self, resources: Resources, models: ModelRegistry) -> None:
        self.resources = resources
        self.models = models

    async def operations(self) -> Operations:
        """What a job can do now, with which models."""
        known = await self.models.cards()
        async with self.resources.sessions() as session:
            preferred = await preferred_models(session)
        workers = await read_workers(self.resources.redis)
        return describe(
            known,
            preferred,
            lambda model: why_not(model, workers.get(self.models.queue_of(model.id))),
            None if "io" in workers else NO_WORKER,
        )

    async def submit(self, request: JobRequest, idempotency_key: str | None) -> JobAccepted:
        """Store and queue a job; the same key and request give the same job."""
        fingerprint = _fingerprint(request)
        if idempotency_key is not None:
            same = await self._same(idempotency_key, fingerprint)
            if same is not None:
                return same
        new = await self.plan(request, idempotency_key)
        async with self.resources.sessions() as session:
            public_id = await self._add(session, new)
            await session.commit()
        if public_id is None:
            # Another request stored the same key since the look above.
            same = await self._same(cast("str", idempotency_key), fingerprint)
            if same is None:
                raise SoundError(409, "idempotency_conflict", "That job was just deleted.")
            return same
        await self.wake(new)
        return _accepted(public_id, "queued")

    async def _add(self, session: AsyncSession, new: rows.NewJob) -> UUID | None:
        """Add a job to the session if its queue has room; nothing when its key is taken."""
        await rows.lock_submissions(session, new.operation)
        if await rows.waiting(session, new.operation) >= MAX_WAITING[new.operation]:
            raise SoundError(
                429, "queue_full", "The queue is full.", retry_after=FULL_RETRY_AFTER_S
            )
        return await rows.add(session, new)

    async def add(self, session: AsyncSession, new: rows.NewJob) -> UUID:
        """Add a job without an idempotency key; the caller commits, then wakes its worker."""
        return cast("UUID", await self._add(session, new))

    async def wake(self, new: rows.NewJob) -> None:
        """Tell the worker of a stored job."""
        try:
            await self.resources.queue.wake(cast("QueueName", new.queue))
        except QueueUnavailable as error:
            # The job is stored: the sweep wakes the worker when the broker is back.
            log.warning("a job waits for the broker: %s", error)

    async def _same(self, key: str, fingerprint: bytes) -> JobAccepted | None:
        async with self.resources.sessions() as session:
            known = await rows.by_key(session, key)
        if known is None:
            return None
        if known.request_sha256 != fingerprint:
            message = "That Idempotency-Key was used for another request."
            raise SoundError(409, "idempotency_conflict", message)
        return _accepted(known.public_id, known.status)

    async def plan(self, request: JobRequest, idempotency_key: str | None = None) -> rows.NewJob:
        """The job a request would store; a value it cannot run with is refused."""
        queue: QueueName = "io"
        model = None
        if isinstance(request, LibraryImportRequest):
            params = request.params
            async with self.resources.sessions() as session:
                access = await library_access(session, params.source)
            require_ready(access)
            check_item_id(params.source, params.item_id)
        else:
            known = await self.models.cards()
            async with self.resources.sessions() as session:
                preferred = await preferred_models(session)
            chosen = model_for(request, known, preferred)
            queue, model = self.models.queue_of(chosen.id), _model_facts(chosen)
        return rows.NewJob(
            operation=request.operation,
            queue=queue,
            params=request.params.model_dump(mode="json"),
            model=model,
            summary=WAITS_TURN,
            idempotency_key=idempotency_key,
            request_sha256=_fingerprint(request),
        )

    async def finished(self, job_id: UUID, within_s: float) -> Job | None:
        """The job once it has ended, or nothing when the time is up first."""
        until = time.monotonic() + within_s
        while True:
            # No session is open while this sleeps.
            async with self.resources.sessions() as session:
                status = await rows.status(session, job_id)
            if status is None:
                raise not_found()
            if status in rows.ENDED:
                return await self.get(job_id)
            left = until - time.monotonic()
            if left <= 0:
                return None
            await asyncio.sleep(min(POLL_S, left))

    async def get(self, job_id: UUID) -> Job:
        """One job."""
        async with self.resources.sessions() as session:
            row = await rows.one(session, job_id)
        if row is None:
            raise not_found()
        shown = job_views.job(row)
        await self._say_what_it_waits_for([(row.queue, shown)])
        return shown

    async def _say_what_it_waits_for(self, jobs: Sequence[tuple[str, Job | HistoryJob]]) -> None:
        """A new job with no worker for its queue says so: its turn will not come by itself. Read at
        each look, so it is never stored and is gone once the worker runs. A reason that a worker
        stored stays."""
        waiting = [(queue, job) for queue, job in jobs if job.summary == WAITS_TURN]
        if not waiting:
            return
        workers = await read_workers(self.resources.redis)
        for queue, job in waiting:
            if queue not in workers:
                job.summary = f"Waiting: {NO_WORKER}"

    async def read(self, job_id: UUID) -> HistoryJob:
        """One job as the history lists it, with what was asked."""
        async with self.resources.sessions() as session:
            row = await rows.one(session, job_id)
        if row is None:
            raise not_found()
        shown = job_views.history_job(row)
        await self._say_what_it_waits_for([(row.queue, shown)])
        return shown

    async def cancel(self, job_id: UUID) -> Job:
        """End a job: a queued one at once, a running one with its process."""
        async with self.resources.sessions() as session:
            await rows.cancel(session, job_id)
            await session.commit()
        return await self.get(job_id)

    async def output(self, output_id: UUID) -> ServedFile:
        """One finished file."""
        async with self.resources.sessions() as session:
            media_type = await outputs.media_type(session, output_id)
        if media_type is None:
            raise not_found()
        path = output_path(self.resources.settings.output_dir, output_id, media_type)
        if not await asyncio.to_thread(path.is_file):
            log.warning("the file of output %s is gone", output_id)
            raise not_found()
        return ServedFile(path, media_type, path.name)

    async def history(
        self,
        cursor: str | None,
        limit: int,
        operation: OperationId | None,
        status: JobStatus | None,
    ) -> JobPage:
        """Newest first, by keyset."""
        after = None if cursor is None else decode(cursor)
        async with self.resources.sessions() as session:
            found = await rows.page(session, after, limit + 1, operation, status)
        shown = found[:limit]
        more = len(found) > limit
        last = rows.After(shown[-1].created_at, shown[-1].public_id) if more else None
        items = [job_views.history_job(row) for row in shown]
        await self._say_what_it_waits_for(
            [(row.queue, item) for row, item in zip(shown, items, strict=True)]
        )
        return JobPage(
            items=items,
            next_cursor=encode(last) if last else None,
        )

    async def delete(self, job_id: UUID) -> None:
        """Remove an ended job with its prompt and files."""
        folder = self.resources.settings.output_dir
        async with self.resources.sessions() as session:
            row = await rows.one(session, job_id)
            if row is None:
                raise not_found()
            files = [output_path(folder, o.public_id, o.media_type) for o in row.outputs]
            if not await rows.remove(session, row.id):
                raise SoundError(409, "job_not_finished", "Cancel the job first.")
            await session.commit()
        for file in files:
            await asyncio.to_thread(file.unlink, missing_ok=True)
