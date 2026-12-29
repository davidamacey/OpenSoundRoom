"""The downloader's run, and the child process that fetches."""

from __future__ import annotations

import importlib
import sys
from pathlib import Path
from typing import Any

import pytest
from pydantic import SecretStr
from sqlalchemy.exc import OperationalError

from model_store import Records, Store
from opensoundroom.registry import downloader, files
from opensoundroom.registry.catalogue import Part
from opensoundroom.registry.fetch import FetchError, HubFetcher, Tick
from opensoundroom.schemas.models import DownloadState

TOKEN = "made-up-token-value"


class Fetcher:
    """Writes the files instead of fetching them."""

    def __init__(self, store: Store, *, corrupt: bool = False, fails: bool = False) -> None:
        self.store = store
        self.corrupt = corrupt
        self.fails = fails
        self.calls = 0

    async def fetch(self, part: Part, directory: Path, tick: Tick) -> bool:
        self.calls += 1
        if self.fails:
            raise FetchError
        if not await tick():
            return False
        self.store.put_files(corrupt=self.corrupt)
        return True


async def _queued(tmp_path: Path) -> tuple[Store, Records]:
    store = Store(tmp_path)
    records = Records()
    await records.accept("tiny", store.part.revision, store.model.licence_sha256)
    await records.open_download("tiny", store.model.bytes)
    return store, records


async def _run(store: Store, records: Records, fetcher: Fetcher) -> None:
    await downloader.run_download(store.model, store.models, records, fetcher)


async def test_a_download_ends_installed_and_done(tmp_path: Path) -> None:
    store, records = await _queued(tmp_path)

    await _run(store, records, Fetcher(store))

    assert files.installed(store.models, store.model)
    assert records.latest is not None
    assert (records.latest.state, records.latest.bytes_done) == ("done", store.model.bytes)


async def test_nothing_is_fetched_without_acceptance(tmp_path: Path) -> None:
    store, records = await _queued(tmp_path)
    records.accepted.clear()
    fetcher = Fetcher(store)

    await _run(store, records, fetcher)

    assert fetcher.calls == 0
    assert records.latest is not None
    assert records.latest.error == downloader.NOT_ACCEPTED


async def test_too_little_space_stops_before_the_first_byte(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store, records = await _queued(tmp_path)
    monkeypatch.setattr(files, "free_bytes", lambda _root: 1000)
    fetcher = Fetcher(store)

    await _run(store, records, fetcher)

    assert fetcher.calls == 0
    assert records.latest is not None
    assert records.latest.error == downloader.NO_SPACE


async def test_a_cancelled_download_stays_cancelled(tmp_path: Path) -> None:
    store, records = await _queued(tmp_path)
    await records.cancel_download("tiny")
    fetcher = Fetcher(store)

    await _run(store, records, fetcher)

    assert fetcher.calls == 0
    assert records.latest is not None
    assert records.latest.state == "cancelled"


@pytest.mark.parametrize(
    ("kind", "said"), [("corrupt", downloader.BAD_HASH), ("fails", downloader.FETCH_FAILED)]
)
async def test_a_bad_download_fails_and_is_not_usable(tmp_path: Path, kind: str, said: str) -> None:
    store, records = await _queued(tmp_path)

    await _run(store, records, Fetcher(store, **{kind: True}))

    assert records.latest is not None
    assert (records.latest.state, records.latest.error) == ("failed", said)
    assert not files.installed(store.models, store.model)


def _child(tmp_path: Path, code: str) -> HubFetcher:
    script = tmp_path / "child.py"
    script.write_text(code)
    return HubFetcher(
        tmp_path, SecretStr(TOKEN), command=(sys.executable, str(script)), tick_s=0.05
    )


async def _go_on() -> bool:
    return True


async def test_the_token_reaches_the_child_only_in_its_environment(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    store = Store(tmp_path)
    seen = tmp_path / "seen"
    fetcher = _child(
        tmp_path,
        "import os, sys, pathlib\n"
        f"pathlib.Path({str(seen)!r}).write_text("
        "os.environ['HF_TOKEN'] + '\\n' + ' '.join(sys.argv))\n",
    )

    assert await fetcher.fetch(store.part, tmp_path / "to", _go_on)

    given, argv = seen.read_text().split("\n")
    assert given == TOKEN
    assert TOKEN not in argv
    assert store.part.revision in argv
    assert TOKEN not in caplog.text


async def test_a_tick_that_says_stop_ends_the_child(tmp_path: Path) -> None:
    store = Store(tmp_path)
    fetcher = _child(tmp_path, "import time\ntime.sleep(60)\n")

    async def stop() -> bool:
        return False

    assert not await fetcher.fetch(store.part, tmp_path / "to", stop)


async def test_a_child_that_fails_is_a_fetch_error(tmp_path: Path) -> None:
    store = Store(tmp_path)

    with pytest.raises(FetchError):
        await _child(tmp_path, "raise SystemExit(1)\n").fetch(store.part, tmp_path, _go_on)


def test_the_child_asks_for_the_pinned_revision_and_only_the_listed_files(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked: dict[str, object] = {}
    module = type(sys)("huggingface_hub")
    module.__dict__["snapshot_download"] = lambda **kwargs: asked.update(kwargs)
    monkeypatch.setitem(sys.modules, "huggingface_hub", module)
    monkeypatch.delitem(sys.modules, "opensoundroom.registry.hub", raising=False)
    hub = importlib.import_module("opensoundroom.registry.hub")

    hub.main(["owner/name", "a" * 40, "/to", "one", "two/three"])
    sys.modules.pop("opensoundroom.registry.hub")

    assert asked == {
        "repo_id": "owner/name",
        "revision": "a" * 40,
        "local_dir": "/to",
        "allow_patterns": ["one", "two/three"],
    }


async def test_a_database_that_is_away_for_a_moment_does_not_end_the_download(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    store, records = await _queued(tmp_path)
    advance = records.advance_download
    states: list[DownloadState] = []

    async def away_at_first(model: str, state: DownloadState, *more: Any) -> bool:
        states.append(state)
        if len(states) < 3:
            raise OperationalError("UPDATE", None, Exception("connection refused"))
        return await advance(model, state, *more)

    monkeypatch.setattr(records, "advance_download", away_at_first)
    await _run(store, records, Fetcher(store))

    assert states == ["running", "running", "done"]
    assert records.latest is not None
    assert records.latest.state == "done"
    assert "OperationalError" in caplog.text
