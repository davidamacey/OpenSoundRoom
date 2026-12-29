"""Running the jobs of a queue: take one, have the engine work, watch for a cancel, store the files.

The row in PostgreSQL is what counts. While a job runs, its worker writes a sign of life every
``BEAT_S``. A worker that dies leaves its job "running" with an old sign, and :func:`sweep` gives it
back to the queue, or ends it when it was the last try. Every write names the attempt, so a worker
that was given up and still lives changes nothing.
"""

from __future__ import annotations

import asyncio
import contextlib
import errno
import hashlib
import logging
import os
import shutil
import threading
import time
import uuid
from collections.abc import Callable, Container
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import cast

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import JobRow
from ..library.importer import until_stopped
from ..queue import QueueName, WorkQueue
from ..repositories import downloads, drafts, results
from ..repositories import jobs as rows
from ..repositories.jobs import End
from ..schemas.jobs import (
    Asked,
    GeneratedOrigin,
    LibraryImportParams,
    MusicParams,
    SoundEffectParams,
)
from ..schemas.operations import OperationId
from ..services import drafts as draft_service
from ..services.files import output_path
from ..services.operations import PARAMS
from ..services.preferences import library_access
from . import audio
from .engine import Control, Engine, EngineError, NoCard, Sound, Stopped, Task

log = logging.getLogger(__name__)

BEAT_S = 2.0
# Longer than a restart of the database: a worker that is silent for this long is gone.
SILENT = timedelta(seconds=60)
# Longer than hashing the largest file of a model, during which a download says nothing.
STILL = timedelta(minutes=15)
# How often a job is started: one that kills its worker must not do so for ever.
ATTEMPTS = 2
# No job takes longer: 600 seconds of music in four variants, a cold start included.
LONGEST_S = 3600.0
WORK_FOLDER = ".work"

Sessions = Callable[[], AbstractAsyncContextManager[AsyncSession]]


@dataclass
class Worker:
    """What a run needs. ``closing`` is set when the process has to stop."""

    sessions: Sessions
    output_dir: Path
    closing: threading.Event = field(default_factory=threading.Event)
    beat_s: float = BEAT_S
    longest_s: float = LONGEST_S
    loudness_lufs: float = -14.0


async def drain(worker: Worker, queue: QueueName, engine: Engine) -> None:
    """Run the waiting jobs, oldest first, until none is left or one has to wait for a card."""
    while not worker.closing.is_set() and await run_next(worker, queue, engine):
        pass


async def run_next(worker: Worker, queue: QueueName, engine: Engine) -> bool:
    """Run the oldest waiting job of a queue. True: it ended, so look for the next one."""
    async with worker.sessions() as session:
        job = await rows.claim(session, queue)
        await session.commit()
    if job is None:
        return False
    folder = worker.output_dir / WORK_FOLDER / str(job.public_id)
    try:
        return await _run(worker, job, engine, folder)
    finally:
        await asyncio.to_thread(shutil.rmtree, folder, ignore_errors=True)


def _empty(folder: Path) -> None:
    """A new folder; what an earlier try left there is gone."""
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)


async def _run(worker: Worker, job: JobRow, engine: Engine, folder: Path) -> bool:
    control = Control()
    watch = asyncio.create_task(_watch(worker, job, control))
    made: list[results.NewOutput] = []
    waits: str | None = None
    try:
        await asyncio.to_thread(_empty, folder)
        params = PARAMS[cast("OperationId", job.operation)].model_validate(job.params)
        model = job.model or {}
        access = None
        if isinstance(params, LibraryImportParams):
            async with worker.sessions() as session:
                access = await library_access(session, params.source)
        task = Task(params, folder, model.get("id"), model.get("revision"), access)
        sounds = await asyncio.to_thread(_guarded, engine, task, control)
        control.report(control.progress, "Measuring")

        async def finish() -> list[results.NewOutput]:
            return [await _finished(worker, job, params, sound, folder) for sound in sounds]

        made = await until_stopped(finish(), control.stop)
        end = End("succeeded", "1 file" if len(made) == 1 else f"{len(made)} files")
    except NoCard as why:
        waits = f"Waiting: {why}"
    except Stopped:
        # On a cancel the row says so, and `finish` ends it as cancelled.
        end = End("failed", "Failed", "It took too long and was stopped.")
        if worker.closing.is_set():
            waits = "Waiting: the worker restarts"
    except EngineError as error:
        end = End("failed", "Failed", str(error))
    except (ArithmeticError, LookupError, OSError, TypeError, ValueError) as error:
        # Not the database's: then the job stays held, and the sweep has it run again.
        log.error("the job failed beside the engine: %s", _named(error))
        end = End("failed", "Failed", _beside_the_engine(error))
    finally:
        watch.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await watch
    if waits is not None:
        async with worker.sessions() as session:
            put_back = await rows.put_back(session, job.id, job.attempt, waits)
            await session.commit()
        if put_back:
            return False
        end = End("cancelled", "Cancelled")
    await _store(worker, job, end, made, folder)
    return True


def _named(error: Exception) -> str:
    """The type and the place of an error, without its message."""
    place = error.__traceback__
    while place is not None and place.tb_next is not None:
        place = place.tb_next
    where = f"{place.tb_frame.f_code.co_filename}:{place.tb_lineno}" if place else "?"
    return f"{type(error).__name__} at {where}"


def _beside_the_engine(error: Exception) -> str:
    """What a person is told of an error before or after the engine's work."""
    if isinstance(error, OSError) and error.errno == errno.ENOSPC:
        return "There is no space left for the sound files."
    return "The sound could not be measured or stored."


def _guarded(engine: Engine, task: Task, control: Control) -> list[Sound]:
    """Run the engine. The message of an unexpected error may quote the prompt: only its type and
    place are logged."""
    try:
        return engine.run(task, control)
    except (EngineError, NoCard, Stopped):
        raise
    except Exception as error:
        log.error("the engine failed: %s", _named(error))
        raise EngineError("The engine stopped with an error.") from error


async def _watch(worker: Worker, job: JobRow, control: Control) -> None:
    """Say that the job is alive. Stop the engine on a cancel, when the job was given to another
    worker, when this one has to stop, and at the time limit."""
    until = time.monotonic() + worker.longest_s
    while True:
        await asyncio.sleep(worker.beat_s)
        status: str | None = "running"
        try:
            async with worker.sessions() as session:
                status = await rows.beat(
                    session, job.id, job.attempt, control.progress, control.summary
                )
                await session.commit()
        except (OSError, SQLAlchemyError) as error:
            log.warning("no sign of life for job %s: %s", job.public_id, type(error).__name__)
        if status != "running" or worker.closing.is_set() or time.monotonic() > until:
            control.stop.set()


async def _finished(
    worker: Worker, job: JobRow, params: object, sound: Sound, folder: Path
) -> results.NewOutput:
    """A sound as it will be stored, still in the job's own folder."""
    public_id = uuid.uuid4()
    source = sound.path
    if isinstance(params, SoundEffectParams):
        source = folder / f"{public_id}.{params.format}"
        wanted = worker.loudness_lufs if params.loudness_lufs is None else params.loudness_lufs
        await audio.normalise(sound.path, source, params.format, wanted)
    media_type, measured = await audio.measure(source)
    target = output_path(folder, public_id, media_type)
    await asyncio.to_thread(os.replace, source, target)
    digest, size = await asyncio.to_thread(_digest, target)
    origin = item = None
    if sound.library is not None:
        item = sound.library.model_dump(mode="json", exclude={"type"})
    elif isinstance(params, SoundEffectParams):
        origin = _origin(job, params, sound.seed).model_dump(mode="json")
    else:
        raise EngineError("The library gave no credit for this item.")
    return results.NewOutput(
        public_id=public_id,
        sha256=digest,
        media_type=media_type,
        bytes=size,
        measured=measured.model_dump(mode="json"),
        origin=origin,
        library_item=item,
    )


def _digest(path: Path) -> tuple[bytes, int]:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").digest(), path.stat().st_size


def _origin(job: JobRow, params: SoundEffectParams, seed: int | None) -> GeneratedOrigin:
    """The licence is the one the job was accepted under."""
    model = job.model or {}
    music = params if isinstance(params, MusicParams) else None
    return GeneratedOrigin(
        model=model["id"],
        revision=model["revision"],
        licence=model["licence"],
        prompt=params.prompt,
        seed=seed,
        asked=Asked(
            seconds=params.seconds,
            bpm=music.bpm if music else None,
            key=music.key if music else None,
            lyrics=music.lyrics if music else None,
            loudness_lufs=params.loudness_lufs,
        ),
    )


async def _store(
    worker: Worker, job: JobRow, end: End, made: list[results.NewOutput], folder: Path
) -> None:
    """End the job, with its files in the same transaction. A job that was cancelled meanwhile
    keeps none, and one that another worker has by now is left alone."""
    moved: list[Path] = []
    kept = False
    try:
        async with worker.sessions() as session:
            status = await rows.finish(session, job.id, job.attempt, end)
            if status == "succeeded":
                for output in made:
                    await results.add(session, job.id, output)
                    target = output_path(worker.output_dir, output.public_id, output.media_type)
                    source = output_path(folder, output.public_id, output.media_type)
                    await asyncio.to_thread(os.replace, source, target)
                    moved.append(target)
            await session.commit()
            kept = True
    finally:
        if not kept:
            for path in moved:
                path.unlink(missing_ok=True)


async def sweep(sessions: Sessions, queue: WorkQueue, served: Container[str]) -> None:
    """Remove old unapproved drafts, take back the jobs of workers that are gone, send the downloads
    that stand still to the downloader again, and wake every queue where a job waits and a worker
    runs (``served``). A message for a queue without one stays in Redis until a worker starts, so
    one at every sweep would fill it; the first sweep after a start wakes the worker."""
    async with sessions() as session:
        await drafts.purge(session, datetime.now(UTC) - draft_service.KEPT)
        lost = await rows.give_up(session, datetime.now(UTC) - SILENT, ATTEMPTS)
        still = await downloads.take_still(session, datetime.now(UTC) - STILL)
        await session.commit()
        waiting = await rows.waiting_queues(session)
    if lost:
        log.warning("%d jobs were taken from a worker that is gone", lost)
    for name in waiting:
        if name not in served:
            continue
        await queue.wake(cast("QueueName", name))
    for model in still:
        # Its message or its task was lost, or it waits for another one: then this changes nothing.
        await queue.send_download(model)


def _work_folders(output_dir: Path) -> dict[uuid.UUID, Path]:
    """The folders named by a job's id, as :func:`run_next` names them."""
    found = {}
    for path in (output_dir / WORK_FOLDER).glob("*"):
        with contextlib.suppress(ValueError):
            job = uuid.UUID(path.name)
            if str(job) == path.name:
                found[job] = path
    return found


async def clear_work(sessions: Sessions, output_dir: Path) -> None:
    """Remove what a killed worker left of a job that has ended. A waiting job keeps its folder: a
    worker may take it between the look and the removal, and empties it itself."""
    folders = await asyncio.to_thread(_work_folders, output_dir)
    if not folders:
        return
    async with sessions() as session:
        ended = await rows.ended(session, list(folders))
    for job in ended:
        await asyncio.to_thread(shutil.rmtree, folders[job], ignore_errors=True)
