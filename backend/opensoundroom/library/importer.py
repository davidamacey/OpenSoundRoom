"""The engine of the queue ``io``: fetch one library item and hand over its file with its credit.

The item is read from the library again, so its licence is the one of today, and the filter of
today applies.
"""

from __future__ import annotations

import asyncio
import contextlib
import threading
from collections.abc import Awaitable, Callable, Coroutine
from typing import Any, cast

import httpx

from ..errors import SoundError
from ..presence import WorkerState
from ..schemas.jobs import LibraryImportParams, LibraryOrigin
from ..workers.engine import Control, EngineError, Sound, Stopped, Task
from .client import open_client
from .fetch import Resolver, download, resolve_host
from .sources import SOURCES, check_item_id, require_ready

# A longer wait than this is the owner's to take, not the worker's.
LONGEST_WAIT_S = 60
TRIES = 3


async def until_stopped[Result](work: Coroutine[Any, Any, Result], stop: threading.Event) -> Result:
    """``work``, cancelled within half a second of ``stop`` being set."""
    task = asyncio.create_task(work)
    while not stop.is_set():
        done, _ = await asyncio.wait({task}, timeout=0.5)
        if done:
            return task.result()
    task.cancel()
    with contextlib.suppress(asyncio.CancelledError):
        await task
    raise Stopped


async def _patiently[Result](call: Callable[[], Awaitable[Result]]) -> Result:
    """Do what a busy library asks: wait as long as it says, a few times."""
    for _ in range(TRIES - 1):
        try:
            return await call()
        except SoundError as error:
            wait = error.retry_after
            if error.code != "source_rate_limited" or wait is None or wait > LONGEST_WAIT_S:
                raise
            await asyncio.sleep(wait)
    return await call()


class Importer:
    """Fetches. It holds nothing between two jobs."""

    def __init__(
        self,
        transport: httpx.AsyncBaseTransport | None = None,
        resolve: Resolver = resolve_host,
    ) -> None:
        self.transport = transport
        self.resolve = resolve

    def run(self, task: Task, control: Control) -> list[Sound]:
        try:
            return asyncio.run(until_stopped(self._fetch(task, control), control.stop))
        except SoundError as error:
            raise EngineError(error.message) from None

    async def _fetch(self, task: Task, control: Control) -> list[Sound]:
        params = cast("LibraryImportParams", task.params)
        access = task.library
        if access is None:
            raise EngineError("This job is not a library import.")
        require_ready(access)
        check_item_id(params.source, params.item_id)
        source = SOURCES[params.source]
        target = task.folder / "download"
        async with open_client(self.transport) as client:
            control.report(0.1, "Asking the library")
            found = await _patiently(lambda: source.item(client, access, params.item_id))
            if found is None:
                raise EngineError("Its licence is not one that is allowed here.")
            control.report(0.3, "Downloading")
            await _patiently(
                lambda: download(client, found.file_url, target, source.file_hosts, self.resolve)
            )
        item = found.item
        origin = LibraryOrigin(
            source=item.source,
            item_id=item.item_id,
            title=item.title,
            creator=item.creator,
            page_url=item.page_url,
            licence=item.licence,
            attribution=item.attribution,
            preview=found.preview,
            bpm=item.bpm,
        )
        return [Sound(target, library=origin)]

    def state(self) -> WorkerState:
        return WorkerState(state="ready")

    def close(self) -> None:
        """Nothing is kept."""


def engine() -> Importer:
    return Importer()
