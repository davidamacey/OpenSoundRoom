"""Freesound (https://freesound.org/docs/api/): text search and one sound, with the owner's key.

The original file needs a sign-in as a person, so an import takes the high-quality MP3 preview and
says so.
"""

from __future__ import annotations

from typing import Any

import httpx

from ..schemas.library import LibraryItem
from . import licences
from .client import get_json
from .fetch import allowed_url
from .model import Found, LibraryAccess, Query, offered

API = "https://freesound.org/apiv2"
FILE_HOSTS = ("freesound.org",)
ITEM_ID = r"\d{1,12}"
FIELDS = "id,name,url,license,duration,username,previews,bpm"
# The names the licence filter takes, and that an answer may use instead of an address.
NAMES = {"cc0": "Creative Commons 0", "by": "Attribution", "by-nc": "Attribution NonCommercial"}


def _headers(access: LibraryAccess) -> dict[str, str]:
    return {"Authorization": f"Token {access.key}"}


def _licence_of(value: str) -> tuple[str, str | None] | None:
    named = next((code for code, name in NAMES.items() if name == value), None)
    return (named, None) if named else licences.of_url(value)


def _found(raw: dict[str, Any], access: LibraryAccess) -> Found | None:
    """An item as we offer it, or nothing when it may not be offered."""
    value = str(raw.get("license") or "")
    said = _licence_of(value)
    if said is None or said[0] not in licences.allowed(access.noncommercial, access.sharealike):
        return None
    code, version = said
    url = (raw.get("previews") or {}).get("preview-hq-mp3") or ""
    page, creator = str(raw.get("url") or ""), raw.get("username")
    if allowed_url(url, FILE_HOSTS) is None or not page.startswith("https://"):
        return None
    if licences.needs_credit(code) and not creator:
        return None
    title = raw.get("name") or "Untitled"
    # A licence named without an address is shown on the sound's own page.
    licence_url = value if value.startswith("http") else licences.deed(code) or page
    licence = licences.licence(code, version, licence_url)
    bpm = raw.get("bpm")
    item = LibraryItem(
        source="freesound",
        item_id=str(raw.get("id")),
        title=title,
        creator=creator,
        page_url=page,
        preview_url=url,
        seconds=raw.get("duration"),
        bpm=float(bpm) if isinstance(bpm, int | float) and bpm > 0 else None,
        licence=licence,
        attribution=f'"{title}" by {creator or "unknown"}, {licence.id}, {page}',
    )
    return Found(item, url, preview=True)


async def search(
    client: httpx.AsyncClient, access: LibraryAccess, query: Query
) -> tuple[list[Found], bool]:
    """One page of items, and whether another follows. Freesound has no kind: every sound is one."""
    codes = licences.allowed(access.noncommercial, access.sharealike)
    names = " OR ".join(f'"{NAMES[code]}"' for code in codes if code in NAMES)
    params = {
        "query": query.words,
        "filter": f"license:({names})",
        "fields": FIELDS,
        "page": str(query.page),
        "page_size": str(query.limit),
    }
    answer = await get_json(client, f"{API}/search/", params=params, headers=_headers(access))
    found = offered(answer.get("results"), lambda raw: _found(raw, access))
    return found, bool(answer.get("next"))


async def item(client: httpx.AsyncClient, access: LibraryAccess, item_id: str) -> Found | None:
    """One sound as it is now."""
    params = {"fields": FIELDS}
    url = f"{API}/sounds/{item_id}/"
    return _found(await get_json(client, url, params=params, headers=_headers(access)), access)
