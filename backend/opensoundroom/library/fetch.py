"""Download a library's file: from the hosts of that library only, over https, never from a private
address, and no larger than a sound has a reason to be.

httpx follows no redirect by itself here; each Location is checked before it is requested. The
request goes to an address that was checked, not to the name, so a DNS server that answers
differently the second time changes nothing; the `Host` header and the TLS server name keep the name
(https://www.python-httpx.org/advanced/extensions/).

Provenance: OpenAudio's backend/app/sound/fetch.py, with a list of hosts and https alone.
"""

from __future__ import annotations

import asyncio
import ipaddress
import socket
from collections.abc import Callable
from pathlib import Path
from urllib.parse import urljoin

import httpx

from .client import check, unavailable

MAX_REDIRECTS = 5
MAX_BYTES = 200_000_000
# The whole download, redirects included.
DEADLINE_S = 600.0

Resolver = Callable[[str, int], list[str]]


def resolve_host(host: str, port: int) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise unavailable("The file's server has no address.") from None
    return [str(info[4][0]) for info in infos]


def allowed_url(url: str, hosts: tuple[str, ...]) -> httpx.URL | None:
    """The address, when it is https on one of these hosts or a name below one."""
    try:
        parsed = httpx.URL(url)
    except httpx.InvalidURL:
        return None
    named = any(parsed.host == host or parsed.host.endswith(f".{host}") for host in hosts)
    return parsed if parsed.scheme == "https" and named else None


async def _addresses(url: httpx.URL, resolve: Resolver) -> list[str]:
    """Every address of the host, when all of them are public."""
    found = await asyncio.to_thread(resolve, url.host, url.port or 443)
    for address in found:
        ip = ipaddress.ip_address(address.split("%")[0])
        if not ip.is_global or ip.is_multicast:
            raise unavailable("The file's server is not on the internet.")
    if not found:
        raise unavailable("The file's server has no address.")
    return list(dict.fromkeys(found))


async def _get(client: httpx.AsyncClient, url: httpx.URL, addresses: list[str]) -> httpx.Response:
    """GET under the host's own name from the first checked address that connects."""

    async def at(address: str) -> httpx.Response:
        request = client.build_request(
            "GET",
            url.copy_with(host=address),
            headers={"Host": url.netloc.decode("ascii")},
            extensions={"sni_hostname": url.raw_host.decode("ascii")},
        )
        return await client.send(request, stream=True)

    *first, last = addresses
    for address in first:
        try:
            return await at(address)
        except (httpx.ConnectError, httpx.ConnectTimeout):
            continue
    return await at(last)


async def _save(response: httpx.Response, target: Path) -> None:
    size = 0
    with target.open("wb") as out:
        async for chunk in response.aiter_bytes():
            size += len(chunk)
            if size > MAX_BYTES:
                raise unavailable("The file is too large to import.")
            out.write(chunk)


async def _follow(
    client: httpx.AsyncClient,
    url: str,
    target: Path,
    hosts: tuple[str, ...],
    resolve: Resolver,
) -> None:
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        parsed = allowed_url(current, hosts)
        if parsed is None:
            raise unavailable("The file is not on the library's own server.")
        client.cookies.clear()
        response = await _get(client, parsed, await _addresses(parsed, resolve))
        try:
            if not response.is_redirect:
                check(response)
                await _save(response, target)
                return
            current = urljoin(current, response.headers.get("location", ""))
        finally:
            await response.aclose()
    raise unavailable("The file moved too often.")


async def download(
    client: httpx.AsyncClient,
    url: str,
    target: Path,
    hosts: tuple[str, ...],
    resolve: Resolver = resolve_host,
) -> None:
    """Fetch ``url`` into ``target``."""
    try:
        async with asyncio.timeout(DEADLINE_S):
            await _follow(client, url, target, hosts, resolve)
    except (httpx.HTTPError, TimeoutError):
        raise unavailable("The download failed. Try again later.") from None
