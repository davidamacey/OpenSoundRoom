"""The library search and import against stand-ins for Openverse and Freesound: what is asked of
them, what is never offered, and what a download may reach."""

from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from offline import TOKEN, Offline

from opensoundroom.api import deps
from opensoundroom.library import fetch, importer
from opensoundroom.schemas.jobs import LibraryImportRequest
from opensoundroom.schemas.preferences import PreferencesChange
from opensoundroom.services.library import Library
from opensoundroom.workers import runner
from opensoundroom.workers.engine import Stopped
from tone import write_tone

WORDS = "rain nobody should read about"
ID = "0192f0c1-1111-7333-8444-555566667777"
OTHER = "0192f0c1-2222-7333-8444-555566667777"
FILE = "https://upload.wikimedia.org/audio/rain.wav"
AUTH = {"Authorization": f"Bearer {TOKEN}"}

Handler = Callable[[httpx.Request], httpx.Response]


def openverse_item(**changes: Any) -> dict[str, Any]:
    item = {
        "id": ID,
        "title": "Rain",
        "creator": "A. Person",
        "foreign_landing_url": "https://commons.wikimedia.org/wiki/File:Rain.wav",
        "url": FILE,
        "duration": 12_500,
        "license": "by",
        "license_version": "4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "attribution": '"Rain" by A. Person is licensed under CC BY 4.0.',
    }
    return item | changes


def freesound_item(**changes: Any) -> dict[str, Any]:
    item = {
        "id": 42,
        "name": "Rain on tin",
        "url": "https://freesound.org/people/someone/sounds/42/",
        "license": "https://creativecommons.org/publicdomain/zero/1.0/",
        "duration": 8.5,
        "username": "someone",
        "previews": {"preview-hq-mp3": "https://cdn.freesound.org/previews/0/42_1-hq.mp3"},
        "bpm": 92,
    }
    return item | changes


class Source:
    """Answers like a library, and keeps what was asked."""

    def __init__(self, answer: Handler) -> None:
        self.asked: list[httpx.Request] = []
        self.answer = answer
        self.transport = httpx.MockTransport(self._handle)

    def _handle(self, request: httpx.Request) -> httpx.Response:
        self.asked.append(request)
        return self.answer(request)


def openverse(*items: dict[str, Any], pages: int = 1) -> Source:
    found = list(items) or [openverse_item()]
    body = {"result_count": len(found), "page_count": pages, "page": 1, "results": found}
    return Source(lambda _: httpx.Response(200, json=body))


def freesound(*items: dict[str, Any]) -> Source:
    body = {"count": len(items), "next": None, "results": list(items)}
    return Source(lambda _: httpx.Response(200, json=body))


@pytest.fixture
def offline(tmp_path: Path) -> Offline:
    (tmp_path / "outputs").mkdir()
    return Offline(tmp_path / "outputs")


def client(offline: Offline, source: Source) -> TestClient:
    offline.app.dependency_overrides[deps.get_library] = lambda: Library(
        offline.resources, source.transport
    )
    return TestClient(offline.app, headers=AUTH)


def search(app: TestClient, **params: Any) -> Any:
    return app.get("/v1/library/search", params={"q": WORDS, **params})


async def prefer(offline: Offline, **change: Any) -> None:
    service = offline.app.dependency_overrides[deps.get_preferences]()
    await service.change(PreferencesChange.model_validate(change))


async def key(offline: Offline, source: str, **more: Any) -> None:
    await prefer(offline, sources=[{"source": source, "key": "a-secret-key", **more}])


def test_only_licences_that_allow_changed_copies_are_asked_for_and_shown(
    offline: Offline,
) -> None:
    source = openverse(
        openverse_item(),
        openverse_item(id=OTHER, license="cc0", attribution=None, creator=None),
        openverse_item(license="by-nd"),
        openverse_item(license="by-nc"),
        openverse_item(license="by-sa"),
        openverse_item(license="by", attribution=None),
        openverse_item(url="https://elsewhere.example/rain.wav"),
        openverse_item(url="http://upload.wikimedia.org/audio/rain.wav"),
    )
    with client(offline, source) as app:
        answer = search(app, kind="sound_effect")

    assert answer.status_code == 200
    asked = source.asked[0].url.params
    assert (asked["license"], asked["q"]) == ("cc0,pdm,by", WORDS)
    items = answer.json()["items"]
    assert [item["item_id"] for item in items] == [ID, OTHER]
    assert items[0]["licence"] == {
        "id": "CC-BY-4.0",
        "url": "https://creativecommons.org/licenses/by/4.0/",
        "home_use_only": False,
    }
    assert items[0]["attribution"] == openverse_item()["attribution"]
    assert items[0]["seconds"] == 12.5
    assert items[1]["licence"]["id"] == "CC0-1.0"
    assert "Rain" in items[1]["attribution"]


async def test_nc_and_sa_are_shown_only_when_switched_on(offline: Offline) -> None:
    await prefer(offline, show_noncommercial=True, show_sharealike=True)
    source = openverse(openverse_item(license="by-nc-sa"), openverse_item(license="by-nc-nd"))
    with client(offline, source) as app:
        items = search(app).json()["items"]

    assert source.asked[0].url.params["license"] == "cc0,pdm,by,by-nc,by-sa,by-nc-sa"
    assert [(i["licence"]["id"], i["licence"]["home_use_only"]) for i in items] == [
        ("CC-BY-NC-SA-4.0", True)
    ]


@pytest.mark.parametrize(
    ("kind", "sent"),
    [
        ("music", {"category": "music"}),
        # Openverse leaves the category of Freesound's sounds empty: asking by it finds nothing.
        ("sound_effect", {"source": "freesound"}),
    ],
)
def test_each_kind_is_found_where_openverse_keeps_it(
    offline: Offline, kind: str, sent: dict[str, str]
) -> None:
    source = openverse()
    with client(offline, source) as app:
        search(app, kind=kind)

    asked = source.asked[0].url.params
    assert {name: asked[name] for name in ("category", "source") if name in asked} == sent


def test_the_cursor_is_the_next_page(offline: Offline) -> None:
    source = openverse(pages=3)
    with client(offline, source) as app:
        first = search(app, limit=50).json()
        search(app, cursor=first["next_cursor"])
        refused = search(app, cursor="../../etc")

    assert first["next_cursor"] == "2"
    assert [r.url.params["page"] for r in source.asked] == ["1", "2"]
    # Openverse refuses a larger page without a client of its own.
    assert source.asked[0].url.params["page_size"] == "20"
    assert (refused.status_code, refused.json()["field"]) == (422, "cursor")


async def test_an_openverse_client_signs_in_once(offline: Offline) -> None:
    await key(offline, "openverse", client_id="me")

    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/auth_tokens/token/"):
            assert b"client_credentials" in request.content
            return httpx.Response(200, json={"access_token": "tok", "expires_in": 3600})
        return httpx.Response(200, json={"page_count": 1, "results": []})

    source = Source(answer)
    with client(offline, source) as app:
        search(app)
        search(app)

    paths = [request.url.path for request in source.asked]
    assert paths.count("/v1/auth_tokens/token/") == 1
    assert source.asked[-1].headers["Authorization"] == "Bearer tok"


@pytest.mark.parametrize(
    ("answer", "status", "code", "retry_after"),
    [
        (httpx.Response(429, headers={"Retry-After": "30"}), 429, "source_rate_limited", "30"),
        (httpx.Response(429), 429, "source_rate_limited", "60"),
        (httpx.Response(500), 503, "source_unavailable", "60"),
        (httpx.Response(200, content=b"<html>"), 503, "source_unavailable", "60"),
        (httpx.Response(200, json=[1]), 503, "source_unavailable", "60"),
        (httpx.Response(401), 409, "source_not_set_up", None),
    ],
)
def test_a_library_that_does_not_answer_well(
    offline: Offline, answer: httpx.Response, status: int, code: str, retry_after: str | None
) -> None:
    with client(offline, Source(lambda _: answer)) as app:
        refused = search(app)

    assert (refused.status_code, refused.json()["code"]) == (status, code)
    assert refused.headers.get("Retry-After") == retry_after
    assert WORDS not in refused.text


def test_an_unreachable_library_is_said_so(offline: Offline) -> None:
    def fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route", request=request)

    with client(offline, Source(fail)) as app:
        assert search(app).json()["code"] == "source_unavailable"


async def test_nothing_is_sent_to_a_library_that_is_off_or_has_no_key(offline: Offline) -> None:
    await prefer(offline, sources=[{"source": "openverse", "enabled": False}])
    source = openverse()
    with client(offline, source) as app:
        off = search(app)
        keyless = search(app, source="freesound")

    assert [r.json()["code"] for r in (off, keyless)] == ["source_not_set_up"] * 2
    assert source.asked == []


async def test_freesound(offline: Offline) -> None:
    await key(offline, "freesound")
    source = freesound(
        freesound_item(),
        freesound_item(id=43, license="Attribution", bpm=None),
        freesound_item(id=44, license="http://creativecommons.org/licenses/sampling+/1.0/"),
        freesound_item(id=45, license="https://creativecommons.org/licenses/by-nc/4.0/"),
    )
    with client(offline, source) as app:
        items = search(app, source="freesound").json()["items"]

    request = source.asked[0]
    assert request.headers["Authorization"] == "Token a-secret-key"
    assert "a-secret-key" not in str(request.url)
    assert request.url.params["filter"] == 'license:("Creative Commons 0" OR "Attribution")'
    assert [item["item_id"] for item in items] == ["42", "43"]
    assert items[0]["preview_url"] == "https://cdn.freesound.org/previews/0/42_1-hq.mp3"
    assert (items[0]["bpm"], items[0]["licence"]["id"]) == (92.0, "CC0-1.0")
    assert "someone" in items[1]["attribution"]


@pytest.mark.parametrize(
    "odd", [{"title": 5}, {"duration": "12"}, {"url": 7}, {"creator": ["A"]}, None], ids=str
)
def test_an_openverse_item_that_is_not_readable_is_left_out(
    offline: Offline, odd: dict[str, Any] | None
) -> None:
    broken: Any = odd if odd is None else openverse_item(**odd)
    with client(offline, openverse(broken, openverse_item(id=OTHER))) as app:
        answer = search(app)

    assert answer.status_code == 200
    assert [item["item_id"] for item in answer.json()["items"]] == [OTHER]


@pytest.mark.parametrize(
    "odd", [{"name": 5}, {"duration": "long"}, {"previews": ["x"]}, None], ids=str
)
async def test_a_freesound_item_that_is_not_readable_is_left_out(
    offline: Offline, odd: dict[str, Any] | None
) -> None:
    await key(offline, "freesound")
    broken: Any = odd if odd is None else freesound_item(**odd)
    with client(offline, freesound(broken, freesound_item(id=43))) as app:
        answer = search(app, source="freesound")

    assert answer.status_code == 200
    assert [item["item_id"] for item in answer.json()["items"]] == ["43"]


def test_search_words_are_never_logged(offline: Offline, caplog: pytest.LogCaptureFixture) -> None:
    caplog.set_level(logging.DEBUG)
    with client(offline, openverse()) as app:
        search(app)

    # `httpx2` is the test client's own log of the request made to the app.
    said = [r.getMessage() for r in caplog.records if r.name != "httpx2"]
    assert not [line for line in said if "nobody" in line]


@pytest.mark.parametrize(
    ("params", "status", "field"),
    [
        ({"source": "openverse", "item_id": "../7"}, 422, "params.item_id"),
        ({"source": "freesound", "item_id": "42"}, 409, None),
    ],
)
def test_an_import_that_cannot_work_is_not_queued(
    offline: Offline, params: dict[str, str], status: int, field: str | None
) -> None:
    with client(offline, openverse()) as app:
        refused = app.post("/v1/jobs", json={"operation": "library_import", "params": params})

    assert (refused.status_code, refused.json().get("field")) == (status, field)


def library(tmp_path: Path, item: dict[str, Any], *files: httpx.Response) -> Source:
    """Openverse with one item, and the answers of its file server in turn."""
    tone = tmp_path / "source.wav"
    write_tone(tone, 1)
    answers = list(files) or [httpx.Response(200, content=tone.read_bytes())]

    def answer(request: httpx.Request) -> httpx.Response:
        if request.headers["Host"] == "api.openverse.org":
            return httpx.Response(200, json=item)
        return answers.pop(0) if len(answers) > 1 else answers[0]

    return Source(answer)


async def imported(
    offline: Offline, source: Source, address: str = "93.184.216.34"
) -> tuple[str, str | None]:
    """Run one import; the job's state and error."""
    request = LibraryImportRequest.model_validate(
        {"operation": "library_import", "params": {"source": "openverse", "item_id": ID}}
    )
    job_id = (await offline.jobs.submit(request, None)).job_id
    engine = importer.Importer(source.transport, resolve=lambda _host, _port: [address])
    await runner.run_next(offline.worker(), "io", engine)
    job = await offline.jobs.get(job_id)
    return job.status, job.error


async def test_an_import_stores_the_file_as_it_is_with_its_credit(
    offline: Offline, tmp_path: Path
) -> None:
    source = library(tmp_path, openverse_item())

    assert await imported(offline, source) == ("succeeded", None)

    stored = [path for path in offline.files() if path.suffix == ".wav"]
    assert [path.read_bytes() for path in stored] == [(tmp_path / "source.wav").read_bytes()]
    with offline.engine.connect() as connection:
        rows = connection.exec_driver_sql(
            "SELECT title, attribution, preview FROM library_items"
        ).all()
    assert [tuple(row) for row in rows] == [("Rain", openverse_item()["attribution"], 0)]
    # The request went to the checked address, under the host's own name.
    download = source.asked[-1]
    assert download.url.host == "93.184.216.34"
    assert download.headers["Host"] == "upload.wikimedia.org"
    assert download.extensions["sni_hostname"] == "upload.wikimedia.org"


async def test_an_item_that_is_not_allowed_any_more_is_not_fetched(
    offline: Offline, tmp_path: Path
) -> None:
    source = library(tmp_path, openverse_item(license="by-nd"))

    status, error = await imported(offline, source)

    assert status == "failed"
    assert "licence" in str(error)
    assert len(source.asked) == 1


@pytest.mark.parametrize(
    "location",
    ["https://evil.example/rain.wav", "http://upload.wikimedia.org/audio/rain.wav"],
)
async def test_a_redirect_elsewhere_is_not_followed(
    offline: Offline, tmp_path: Path, location: str
) -> None:
    source = library(
        tmp_path, openverse_item(), httpx.Response(302, headers={"Location": location})
    )

    status, _ = await imported(offline, source)

    assert status == "failed"
    assert len(source.asked) == 2
    assert offline.files() == []


# A made-up private address: the test is that it is refused.
PRIVATE = ["127.0.0.1", "10.1.2.3", "169.254.169.254", "::1"]  # public-scan: ok


@pytest.mark.parametrize("address", PRIVATE)
async def test_a_private_address_is_never_asked(
    offline: Offline, tmp_path: Path, address: str
) -> None:
    source = library(tmp_path, openverse_item())

    status, _ = await imported(offline, source, address)

    assert status == "failed"
    assert [r.headers["Host"] for r in source.asked] == ["api.openverse.org"]


async def test_a_file_over_the_limit_is_refused(
    offline: Offline, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fetch, "MAX_BYTES", 1000)

    status, error = await imported(offline, library(tmp_path, openverse_item()))

    assert status == "failed"
    assert "large" in str(error)


async def test_a_busy_file_server_is_given_the_time_it_asks(
    offline: Offline, tmp_path: Path
) -> None:
    tone = tmp_path / "later.wav"
    write_tone(tone, 1)
    source = library(
        tmp_path,
        openverse_item(),
        httpx.Response(429, headers={"Retry-After": "1"}),
        httpx.Response(200, content=tone.read_bytes()),
    )

    assert await imported(offline, source) == ("succeeded", None)
    assert len(source.asked) == 3


async def test_a_long_wait_ends_the_import(offline: Offline, tmp_path: Path) -> None:
    source = library(
        tmp_path, openverse_item(), httpx.Response(429, headers={"Retry-After": "3600"})
    )

    status, error = await imported(offline, source)

    assert status == "failed"
    assert "later" in str(error)
    assert len(source.asked) == 2


async def test_a_cancel_stops_an_import_that_waits(tmp_path: Path) -> None:
    stop = threading.Event()
    threading.Timer(0.2, stop.set).start()

    with pytest.raises(Stopped):
        await importer.until_stopped(asyncio.sleep(30), stop)
