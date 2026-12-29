"""Openverse (https://api.openverse.org/v1/): `GET /v1/audio/`, anonymous or with a registered
client (`POST /v1/auth_tokens/token/`, client credentials)."""

from __future__ import annotations

import time
from typing import Any

import httpx

from ..schemas.library import LibraryItem, LibraryKind
from . import licences
from .client import get_json, unavailable
from .fetch import allowed_url
from .model import Found, LibraryAccess, Query, offered

API = "https://api.openverse.org/v1"
# Where Openverse's audio lives: Freesound, Jamendo and Wikimedia Commons.
FILE_HOSTS = ("freesound.org", "jamendo.com", "wikimedia.org")
ITEM_ID = r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}"
# How each kind is asked for: Openverse leaves the category of its effects (Freesound) empty.
KINDS: dict[LibraryKind, dict[str, str]] = {
    "music": {"category": "music"},
    "sound_effect": {"source": "freesound"},
}
# The most that a caller without its own client may ask for at once.
PAGE_SIZE = 20

# The one token, by the client it is for, with the time it runs out.
_tokens: dict[tuple[str, str], tuple[str, float]] = {}


async def _headers(client: httpx.AsyncClient, access: LibraryAccess) -> dict[str, str]:
    if not access.client_id or not access.key:
        return {}
    who = (access.client_id, access.key)
    token, until = _tokens.get(who, ("", 0.0))
    if until < time.monotonic():
        form = {
            "grant_type": "client_credentials",
            "client_id": access.client_id,
            "client_secret": access.key,
        }
        answer = await get_json(client, f"{API}/auth_tokens/token/", form=form)
        given, lasts = answer.get("access_token"), answer.get("expires_in")
        if not isinstance(given, str) or not isinstance(lasts, int):
            raise unavailable()
        token = given
        _tokens.clear()
        _tokens[who] = (token, time.monotonic() + lasts - 60)
    return {"Authorization": f"Bearer {token}"}


def _found(raw: dict[str, Any], access: LibraryAccess) -> Found | None:
    """An item as we offer it, or nothing when it may not be offered."""
    code = raw.get("license")
    if code not in licences.allowed(access.noncommercial, access.sharealike):
        return None
    url, page = raw.get("url") or "", raw.get("foreign_landing_url") or ""
    licence_url = raw.get("license_url") or licences.deed(code)
    attribution = raw.get("attribution")
    if licences.needs_credit(code) and not attribution:
        return None
    if allowed_url(url, FILE_HOSTS) is None or not page.startswith(("https://", "http://")):
        return None
    if not licence_url:
        return None
    title, creator = raw.get("title") or "Untitled", raw.get("creator")
    licence = licences.licence(code, raw.get("license_version"), licence_url)
    milliseconds = raw.get("duration")
    item = LibraryItem(
        source="openverse",
        item_id=str(raw.get("id")),
        title=title,
        creator=creator,
        page_url=page,
        preview_url=url,
        seconds=milliseconds / 1000 if milliseconds else None,
        bpm=None,
        licence=licence,
        attribution=attribution or f'"{title}" by {creator or "unknown"}, {licence.id}, {page}',
    )
    return Found(item, url, "/previews/" in url)


async def search(
    client: httpx.AsyncClient, access: LibraryAccess, query: Query
) -> tuple[list[Found], bool]:
    """One page of items, and whether another follows."""
    params = {
        "q": query.words,
        **KINDS[query.kind],
        "license": ",".join(licences.allowed(access.noncommercial, access.sharealike)),
        "page": str(query.page),
        "page_size": str(min(query.limit, PAGE_SIZE)),
    }
    headers = await _headers(client, access)
    answer = await get_json(client, f"{API}/audio/", params=params, headers=headers)
    found = offered(answer.get("results"), lambda raw: _found(raw, access))
    return found, query.page < (answer.get("page_count") or 0)


async def item(client: httpx.AsyncClient, access: LibraryAccess, item_id: str) -> Found | None:
    """One item as it is now."""
    headers = await _headers(client, access)
    return _found(await get_json(client, f"{API}/audio/{item_id}/", headers=headers), access)
