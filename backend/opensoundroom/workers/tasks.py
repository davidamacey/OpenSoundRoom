"""The tasks, and the engine a worker keeps from its start to its end."""

from __future__ import annotations

import asyncio
import contextlib
import importlib
import logging
import threading
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import get_args

from celery.signals import worker_init, worker_shutdown, worker_shutting_down
from redis import Redis
from redis.asyncio import Redis as AsyncRedis

from ..db.session import create_engine, session_factory
from ..presence import EVERY_S, WorkerState, publish
from ..presence import read as read_workers
from ..queue import DOWNLOAD_QUEUE, DOWNLOAD_TASK, RUN_TASK, CeleryQueue, QueueName
from ..registry.catalogue import Part, load_catalogue
from ..registry.downloader import run_download
from ..registry.fetch import HubFetcher, Tick
from ..repositories import downloads
from ..services.model_records import StoredRecords
from ..settings import Settings
from . import runner
from .app import SWEEP_TASK, app
from .engine import Engine

log = logging.getLogger(__name__)

# The module of each queue's engine. Its function `engine()` builds it.
ENGINES: dict[QueueName, str] = {
    "gpu.music": "opensoundroom.engines.ace_step",
    "gpu.effects": "opensoundroom.engines.moss_sfx",
    "gpu.stable": "opensoundroom.engines.vllm_omni",
    "io": "opensoundroom.library.importer",
}


@dataclass
class Held:
    """The engine of a queue. One job at a time, however many messages come in."""

    engine: Engine
    turn: threading.Lock = field(default_factory=threading.Lock)


_closing = threading.Event()
_engines: dict[QueueName, Held] = {}
_one_download = threading.Lock()


@contextlib.asynccontextmanager
async def _sessions(settings: Settings) -> AsyncIterator[runner.Sessions]:
    """A pool for this event loop."""
    engine = create_engine(settings)
    try:
        yield session_factory(engine)
    finally:
        await engine.dispose()


@app.task(name=RUN_TASK)
def run_waiting(queue: QueueName) -> None:
    """Run the waiting jobs of a queue, unless this worker already does."""
    held = _engines.get(queue)
    if held is None:
        log.error("this worker has no engine for %s: the job goes on waiting", queue)
        return
    if not held.turn.acquire(blocking=False):
        # The thread that runs a job looks for the next one itself; the sweep covers the rest.
        return
    try:
        asyncio.run(_drain(queue, held.engine))
    finally:
        held.turn.release()


async def _drain(queue: QueueName, engine: Engine) -> None:
    settings = Settings()
    async with _sessions(settings) as sessions:
        worker = runner.Worker(
            sessions, settings.output_dir, _closing, loudness_lufs=settings.loudness_lufs
        )
        await runner.drain(worker, queue, engine)


@app.task(name=SWEEP_TASK)
def sweep() -> None:
    """Take back what workers that are gone left, and wake the queues where a job waits."""
    asyncio.run(_sweep())


async def _sweep() -> None:
    settings = Settings()
    queue = CeleryQueue(settings)
    redis = AsyncRedis.from_url(settings.redis_url, socket_timeout=2, socket_connect_timeout=2)
    try:
        async with _sessions(settings) as sessions:
            await runner.sweep(sessions, queue, await read_workers(redis))
            await runner.clear_work(sessions, settings.output_dir)
    finally:
        await redis.aclose()
        await asyncio.to_thread(queue.close)


class _Fetcher(HubFetcher):
    """Stops when the worker has to. The download stays open and goes on at the next start."""

    async def fetch(self, part: Part, directory: Path, tick: Tick) -> bool:
        async def goes_on() -> bool:
            return not _closing.is_set() and await tick()

        return await super().fetch(part, directory, goes_on)


@app.task(name=DOWNLOAD_TASK)
def download(model_id: str) -> None:
    """Fetch a model, one at a time. One that is done or cancelled by now is left as it is."""
    with _one_download:
        if not _closing.is_set():
            asyncio.run(_download(model_id))


async def _download(model_id: str) -> None:
    settings = Settings()
    model = load_catalogue().get(model_id)
    if model is None:
        log.error("no model %s in the registry", model_id)
        return
    async with _sessions(settings) as sessions:
        fetcher = _Fetcher(settings.models_dir, settings.hf_token)
        await run_download(model, settings.models_dir, StoredRecords(sessions), fetcher)


async def _open_downloads() -> list[str]:
    async with _sessions(Settings()) as sessions, sessions() as session:
        return list(await downloads.open_models(session))


def load(queue: QueueName) -> bool:
    """Build the engine of a queue. False: this image does not have it."""
    try:
        module = importlib.import_module(ENGINES[queue])
    except ImportError as error:
        log.error("no engine for %s in this worker: %s", queue, error)
        return False
    _engines[queue] = Held(module.engine())
    return True


def _state_of(engine: Engine) -> WorkerState:
    """A state that cannot be read must not end the thread: the worker would look gone for good."""
    try:
        return engine.state()
    except (LookupError, OSError, RuntimeError, TypeError, ValueError) as error:
        log.warning("cannot read what the model does: %s", type(error).__name__)
        return WorkerState()


def _say_that_it_runs(settings: Settings) -> None:
    """Until the worker stops, tell the API about every engine."""
    redis = Redis.from_url(settings.redis_url, socket_timeout=2, socket_connect_timeout=2)
    with contextlib.closing(redis):
        while True:
            for queue, held in _engines.items():
                publish(redis, queue, _state_of(held.engine))
            if _closing.wait(EVERY_S):
                return


@worker_init.connect
def _start(**_: object) -> None:
    """Build the engines of the queues this worker was started with (`-Q`), or go on downloading."""
    consumed = app.amqp.queues.consume_from
    loaded = [load(queue) for queue in get_args(QueueName) if queue in consumed]
    if any(loaded):
        threading.Thread(
            target=_say_that_it_runs, args=[Settings()], name="presence", daemon=True
        ).start()
    if DOWNLOAD_QUEUE in consumed:
        # This is the only downloader: what is open was left by the one before, or lost by Redis.
        for model_id in asyncio.run(_open_downloads()):
            download.apply_async(args=(model_id,), queue=DOWNLOAD_QUEUE)


@worker_shutting_down.connect
def _stop_jobs(**_: object) -> None:
    """A running job goes back to its queue; Celery waits for its thread."""
    _closing.set()


@worker_shutdown.connect
def _close_engines(**_: object) -> None:
    """End every child process and give back the cards."""
    for held in _engines.values():
        held.engine.close()
