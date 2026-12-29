"""Acceptances and downloads in the database, through the Models routes and the downloader."""

from __future__ import annotations

import threading
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from offline import TOKEN, Offline

from model_store import Store
from opensoundroom.api import deps
from opensoundroom.registry import downloader, files
from opensoundroom.registry.catalogue import Part, read_catalogue
from opensoundroom.registry.fetch import Tick
from opensoundroom.repositories import downloads
from opensoundroom.services.model_records import StoredRecords
from opensoundroom.services.models import ModelRegistry
from opensoundroom.workers import runner, tasks

HEADERS = {"Authorization": f"Bearer {TOKEN}"}


class Fetcher:
    """Puts the files there, unless it is told to stop."""

    def __init__(self, store: Store) -> None:
        self.store = store

    async def fetch(self, part: Part, directory: Path, tick: Tick) -> bool:
        if not await tick():
            return False
        self.store.put_files()
        return True


@pytest.fixture
def offline(tmp_path: Path) -> Offline:
    return Offline(tmp_path / "outputs")


@pytest.fixture
def store(offline: Offline, tmp_path: Path) -> Store:
    """The real registry service on a tiny model."""
    made = Store(tmp_path)
    offline.settings.models_dir = made.models
    offline.app.dependency_overrides[deps.get_models] = lambda: ModelRegistry(
        offline.resources, catalogue=read_catalogue(made.root)
    )
    return made


@pytest.fixture
def api(offline: Offline, store: Store) -> Iterator[TestClient]:
    with TestClient(offline.app, headers=HEADERS) as client:
        yield client


async def test_a_model_from_its_licence_to_its_files(
    api: TestClient, offline: Offline, store: Store
) -> None:
    refused = api.post("/api/models/tiny/download")
    text = api.get("/api/models/tiny/licence").json()["text_sha256"]
    accepted = api.post("/api/models/tiny/licence", json={"text_sha256": text}).json()
    again = api.post("/api/models/tiny/licence", json={"text_sha256": text}).json()
    queued = api.post("/api/models/tiny/download")
    second = api.post("/api/models/tiny/download")
    records = StoredRecords(offline.sessions)
    await downloader.run_download(store.model, store.models, records, Fetcher(store))
    shown = api.get("/api/models").json()["models"][0]

    assert refused.json()["code"] == "licence_not_accepted"
    assert accepted["licence"]["accepted_at"] is not None
    assert again["licence"]["accepted_at"] == accepted["licence"]["accepted_at"]
    assert (queued.status_code, queued.json()["state"]) == (202, "queued")
    assert (second.status_code, second.json()["code"]) == (409, "download_running")
    assert offline.queue.downloads == ["tiny"]
    assert shown["installed"] is True
    assert shown["download"]["state"] == "done"
    assert shown["download"]["bytes_done"] == shown["bytes"]

    store.write_licence("New terms.\n")
    assert api.get("/api/models").json()["models"][0]["licence"]["accepted_at"] is None
    assert api.post("/api/models/tiny/download").json()["code"] == "licence_not_accepted"


async def test_a_cancelled_download_stops_and_can_start_again(
    api: TestClient, offline: Offline, store: Store
) -> None:
    nothing = api.post("/api/models/tiny/download/cancel")
    text = store.model.licence_sha256
    api.post("/api/models/tiny/licence", json={"text_sha256": text})
    api.post("/api/models/tiny/download")
    cancelled = api.post("/api/models/tiny/download/cancel")
    records = StoredRecords(offline.sessions)
    await downloader.run_download(store.model, store.models, records, Fetcher(store))

    assert nothing.status_code == 404
    assert cancelled.json()["state"] == "cancelled"
    assert not files.installed(store.models, store.model)
    assert api.post("/api/models/tiny/download").status_code == 202


def test_a_download_the_broker_did_not_take_is_answered_as_busy(
    api: TestClient, offline: Offline, store: Store
) -> None:
    api.post("/api/models/tiny/licence", json={"text_sha256": store.model.licence_sha256})
    offline.queue.down = True
    answer = api.post("/api/models/tiny/download")
    shown = api.get("/api/models").json()["models"][0]

    assert (answer.status_code, answer.json()["code"]) == (503, "busy")
    assert shown["download"]["state"] == "failed"


async def test_a_downloader_that_has_to_stop_leaves_the_download_open(
    offline: Offline, store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The next start goes on with it."""
    records = StoredRecords(offline.sessions)
    await records.accept("tiny", "r", store.model.licence_sha256)
    await records.open_download("tiny", store.model.bytes)
    closing = threading.Event()
    closing.set()
    monkeypatch.setattr(tasks, "_closing", closing)
    endless = ("/bin/sh", "-c", "exec sleep 30")
    fetcher = tasks._Fetcher(store.models, None, command=endless, tick_s=0.02)
    await downloader.run_download(store.model, store.models, records, fetcher)

    async with offline.sessions() as session:
        assert await downloads.open_models(session) == ["tiny"]


async def test_the_sweep_sends_a_download_that_stands_still_again(offline: Offline) -> None:
    """Its message or its task was lost. One that moves, waits its turn or ended is left alone."""
    records = StoredRecords(offline.sessions)
    for model in ("lost", "moving", "ended"):
        await records.open_download(model, 100)
    await records.advance_download("lost", "running", 40)
    await records.advance_download("ended", "failed", 40, "It failed.")
    offline.sql("UPDATE downloads SET updated_at = '2020-01-01 00:00:00.000000'")
    await records.advance_download("moving", "running", 50)

    await runner.sweep(offline.sessions, offline.queue, set())
    first = list(offline.queue.downloads)
    await runner.sweep(offline.sessions, offline.queue, set())

    assert first == ["lost"]
    assert offline.queue.downloads == ["lost"], "it gets time before it is sent once more"
    lost = await records.latest_download("lost")
    assert lost is not None
    assert (lost.state, lost.bytes_done) == ("running", 40)
