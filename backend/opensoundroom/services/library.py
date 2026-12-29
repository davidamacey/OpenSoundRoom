"""Search in the music and sound libraries. Nothing is sent before somebody searches."""

from __future__ import annotations

import httpx

from ..errors import bad_params
from ..library.client import open_client
from ..library.model import Query
from ..library.sources import SOURCES, require_ready
from ..resources import Resources
from ..schemas.library import LibraryPage, LibrarySearch
from .preferences import library_access

# No search goes further than this.
LAST_PAGE = 500


def _page(cursor: str | None) -> int:
    if cursor is None:
        return 1
    if cursor.isdecimal() and 1 < int(cursor) <= LAST_PAGE:
        return int(cursor)
    raise bad_params("This cursor is not one of ours.", "cursor")


class Library:
    """The library service."""

    def __init__(
        self, resources: Resources, transport: httpx.AsyncBaseTransport | None = None
    ) -> None:
        self.resources = resources
        self.transport = transport

    async def search(self, search: LibrarySearch) -> LibraryPage:
        """Items whose licence allows changed copies, each with its credit."""
        page = _page(search.cursor)
        query = Query(search.q, search.kind, page, search.limit)
        async with self.resources.sessions() as session:
            access = await library_access(session, search.source)
        require_ready(access)
        source = SOURCES[search.source]
        async with open_client(self.transport) as client:
            found, more = await source.search(client, access, query)
        return LibraryPage(
            items=[one.item for one in found],
            next_cursor=str(page + 1) if more and page < LAST_PAGE else None,
        )
