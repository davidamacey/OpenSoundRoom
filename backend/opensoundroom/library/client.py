"""Calls to a library's API: bounded in time and size, and every failure as a refusal of ours.

The words of a search are in the address, so nothing here or in httpx logs one.
"""

from __future__ import annotations

import asyncio
import json
import logging
from http import HTTPStatus
from typing import Any

import httpx

from ..errors import SoundError

TIMEOUT = httpx.Timeout(10.0, connect=5.0)
DEADLINE_S = 20.0
MAX_ANSWER_BYTES = 2_000_000
# When a busy library does not say how long to wait.
RETRY_AFTER_S = 60
# httpx logs every request with its address at INFO, httpcore its headers at DEBUG.
for _name in ("httpx", "httpcore"):
    logging.getLogger(_name).setLevel(logging.WARNING)


def open_client(transport: httpx.AsyncBaseTransport | None = None) -> httpx.AsyncClient:
    """A client that follows no redirect and takes no proxy from the environment."""
    return httpx.AsyncClient(
        timeout=TIMEOUT,
        follow_redirects=False,
        trust_env=False,
        headers={"User-Agent": "OpenSoundRoom"},
        # No reuse: a download's connection, verified for one name, must not carry another.
        limits=httpx.Limits(max_keepalive_connections=0),
        transport=transport,
    )


def unavailable(message: str = "The library did not answer. Try again later.") -> SoundError:
    return SoundError(503, "source_unavailable", message, retry_after=RETRY_AFTER_S)


def rate_limited(response: httpx.Response) -> SoundError:
    """A 429, with the seconds the library asks to wait."""
    given = response.headers.get("Retry-After", "")
    return SoundError(
        429,
        "source_rate_limited",
        "The library asks to wait. Try again later.",
        retry_after=int(given) if given.isdigit() else RETRY_AFTER_S,
    )


def check(response: httpx.Response) -> None:
    """Refuse every answer but 200."""
    status = response.status_code
    if status == HTTPStatus.TOO_MANY_REQUESTS:
        raise rate_limited(response)
    if status in (HTTPStatus.UNAUTHORIZED, HTTPStatus.FORBIDDEN):
        message = "The library refused the key. Check it in Settings."
        raise SoundError(409, "source_not_set_up", message)
    if status == HTTPStatus.NOT_FOUND:
        raise SoundError(404, "not_found", "The library does not have that item.")
    if status != HTTPStatus.OK:
        raise unavailable()


async def get_json(
    client: httpx.AsyncClient,
    url: str,
    *,
    params: dict[str, str] | None = None,
    headers: dict[str, str] | None = None,
    form: dict[str, str] | None = None,
) -> dict[str, Any]:
    """The JSON object of a GET, or of a POST when there is a form."""
    method = "GET" if form is None else "POST"
    body = bytearray()
    try:
        async with (
            asyncio.timeout(DEADLINE_S),
            client.stream(method, url, params=params, headers=headers, data=form) as response,
        ):
            check(response)
            async for chunk in response.aiter_bytes():
                body += chunk
                if len(body) > MAX_ANSWER_BYTES:
                    raise unavailable()
        found = json.loads(body)
    except (httpx.HTTPError, TimeoutError, ValueError):
        # The error's text holds the address, and so the search: it is not passed on.
        raise unavailable() from None
    if not isinstance(found, dict):
        raise unavailable()
    return found
