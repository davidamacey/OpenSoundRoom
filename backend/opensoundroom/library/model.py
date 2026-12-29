"""What the library modules pass around."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from ..schemas.library import LibraryItem, LibraryKind, LibrarySource

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class LibraryAccess:
    """What the owner set for one library."""

    source: LibrarySource
    enabled: bool = True
    client_id: str | None = None
    key: str | None = field(default=None, repr=False)
    noncommercial: bool = False
    sharealike: bool = False


@dataclass(frozen=True)
class Query:
    """One page of one search."""

    words: str = field(repr=False)
    kind: LibraryKind = "music"
    page: int = 1
    limit: int = 20


@dataclass(frozen=True)
class Found:
    """An item that may be offered, and the file an import would fetch."""

    item: LibraryItem
    file_url: str
    preview: bool


def offered(results: Any, read: Callable[[Any], Found | None]) -> list[Found]:
    """The items of an answer that may be offered. One that is not what the library documents is
    left out, and the others are still shown."""
    found = []
    for raw in results or []:
        try:
            one = read(raw)
        except (AttributeError, TypeError, ValueError) as error:
            # The type alone: the text of a validation error quotes the item.
            log.warning("an item of the library is not readable: %s", type(error).__name__)
            continue
        if one:
            found.append(one)
    return found
