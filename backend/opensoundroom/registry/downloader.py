"""One download, run by the `downloader` worker: the only writer of the model store."""

from __future__ import annotations

import asyncio
import logging
from pathlib import Path
from typing import Protocol

from sqlalchemy.exc import SQLAlchemyError

from ..schemas.models import DownloadState
from . import files
from .catalogue import Model, Part
from .fetch import FetchError, Tick
from .state import ModelRecords

log = logging.getLogger(__name__)

# Left free after the download, for the marker files and the library's own.
SPARE_BYTES = 2**30

NOT_ACCEPTED = "The licence was not accepted."
NO_SPACE = "There is not enough free space where the models are kept."
FETCH_FAILED = "The download failed. Start it again to go on from here."
BAD_HASH = "A downloaded file did not match its hash. Start the download again."


class Fetcher(Protocol):
    async def fetch(self, part: Part, directory: Path, tick: Tick) -> bool: ...


def has_room(models_dir: Path, model: Model) -> bool:
    missing = files.bytes_missing(models_dir, model)
    return missing == 0 or files.free_bytes(models_dir) >= missing + SPARE_BYTES


def _done(models_dir: Path, model: Model) -> int:
    return sum(
        part.bytes
        if files.part_installed(models_dir, part)
        else files.bytes_present(models_dir, part)
        for part in model.parts
    )


async def run_download(
    model: Model, models_dir: Path, records: ModelRecords, fetcher: Fetcher
) -> None:
    """Fetch what is missing, hash it and mark it usable. Ends at once when cancelled."""

    async def advance(error: str | None = None, *, finished: bool = False) -> bool:
        done = await asyncio.to_thread(_done, models_dir, model)
        state: DownloadState = "failed" if error else "done" if finished else "running"
        try:
            return await records.advance_download(model.id, state, done, error)
        except (OSError, SQLAlchemyError) as raised:
            # Hours of downloading outlive a restart of the database. If this was the last word, the
            # sweep has the download looked at once more.
            log.warning("cannot note the state of %s: %s", model.id, type(raised).__name__)
            return True

    if await records.accepted_at(model.id, model.licence_sha256) is None:
        await advance(NOT_ACCEPTED)
        return
    if not await asyncio.to_thread(has_room, models_dir, model):
        await advance(NO_SPACE)
        return
    try:
        for part in model.parts:
            if await asyncio.to_thread(files.part_installed, models_dir, part):
                continue
            if not await advance():
                return
            # A marker that no longer matches must not outlive the files it described.
            files.marker(models_dir, part).unlink(missing_ok=True)
            directory = files.folder(models_dir, part)
            directory.mkdir(parents=True, exist_ok=True)
            if not await fetcher.fetch(part, directory, advance):
                return
            if await asyncio.to_thread(files.verify, models_dir, part):
                await advance(BAD_HASH)
                return
    except (FetchError, OSError) as error:
        log.warning("download of %s failed: %s", model.id, type(error).__name__)
        await advance(FETCH_FAILED)
        return
    await advance(finished=True)
