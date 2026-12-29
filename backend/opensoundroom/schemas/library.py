"""Music and sound libraries: search results with their credit."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from .common import Cursor, Given, Licence

LibrarySource = Literal["openverse", "freesound"]
LibraryKind = Literal["music", "sound_effect"]


class LibrarySearch(Given):
    """One search. The words are sent to the source."""

    q: str = Field(min_length=1, max_length=200)
    kind: LibraryKind = "music"
    source: LibrarySource = "openverse"
    cursor: str | None = Field(
        default=None, max_length=512, description="`next_cursor` of the page before"
    )
    limit: int = Field(default=20, ge=1, le=50)


class LibraryItem(BaseModel):
    """One item. A licence that forbids changed copies (ND) never appears here."""

    source: LibrarySource
    item_id: str
    title: str
    creator: str | None
    page_url: str
    preview_url: str | None = Field(description="On the source's own server")
    seconds: float | None
    bpm: float | None = Field(description="The tempo the source states")
    licence: Licence
    attribution: str = Field(description="The credit line, ready to use")


class LibraryPage(BaseModel):
    """One page of results."""

    items: list[LibraryItem]
    next_cursor: Cursor
