"""The libraries, and what each needs."""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import httpx

from ..errors import SoundError, bad_params
from ..schemas.library import LibrarySource
from . import freesound, openverse
from .model import Found, LibraryAccess, Query

Search = Callable[[httpx.AsyncClient, LibraryAccess, Query], Awaitable[tuple[list[Found], bool]]]


@dataclass(frozen=True)
class Source:
    """One library."""

    search: Search
    item: Callable[[httpx.AsyncClient, LibraryAccess, str], Awaitable[Found | None]]
    file_hosts: tuple[str, ...]
    item_id: str
    needs_key: bool


SOURCES: dict[LibrarySource, Source] = {
    "openverse": Source(
        openverse.search, openverse.item, openverse.FILE_HOSTS, openverse.ITEM_ID, needs_key=False
    ),
    "freesound": Source(
        freesound.search, freesound.item, freesound.FILE_HOSTS, freesound.ITEM_ID, needs_key=True
    ),
}


def require_ready(access: LibraryAccess) -> None:
    """Nothing is sent to a library that is switched off or lacks its key."""
    if not access.enabled:
        raise SoundError(409, "source_not_set_up", "This library is switched off in Settings.")
    if SOURCES[access.source].needs_key and not access.key:
        raise SoundError(409, "source_not_set_up", "This library needs your key: see Settings.")


def check_item_id(source: LibrarySource, item_id: str) -> None:
    """The id becomes part of an address."""
    if not re.fullmatch(SOURCES[source].item_id, item_id):
        raise bad_params("That is not an item of this library.", "params.item_id")
