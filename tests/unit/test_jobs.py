"""The job service on its own statements: submit, watch, list, cancel and delete."""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from offline import TOKEN, FakeEngine, Offline

from fake_api import FREE_LICENCE
from opensoundroom.presence import PREFIX, WorkerState
from opensoundroom.schemas.jobs import LibraryImportRequest, SoundEffectRequest
from opensoundroom.schemas.status import FeedPool
from opensoundroom.services import jobs as service
from opensoundroom.workers.runner import run_next

HEADERS = {"Authorization": f"Bearer {TOKEN}"}
PROMPT = "a door that nobody should read about"
MUSIC: dict[str, Any] = {
    "operation": "music",
    "params": {"prompt": PROMPT, "seconds": 30, "bpm": 90},
}
EFFECT: dict[str, Any] = {"operation": "sound_effect", "params": {"prompt": PROMPT, "seconds": 5}}
IMPORT: dict[str, Any] = {
    "operation": "library_import",
    "params": {"source": "openverse", "item_id": "0192f0c1-1111-7333-8444-555566667777"},
}


@pytest.fixture
def offline(tmp_path: Path) -> Offline:
    return Offline(tmp_path)


@pytest.fixture
def api(offline: Offline) -> Iterator[TestClient]:
    with TestClient(offline.app, headers=HEADERS) as client:
        yield client


def submit(api: TestClient, body: dict[str, Any], **headers: str) -> dict[str, Any]:
    answer = api.post("/v1/jobs", json=body, headers=headers)
    assert answer.status_code == 202, answer.text
    accepted: dict[str, Any] = answer.json()
    return accepted


def history(api: TestClient, **query: str) -> list[str]:
    return [job["job_id"] for job in api.get("/api/jobs", params=query).json()["items"]]


def test_a_job_is_stored_queued_and_wakes_the_worker_of_its_model(
    api: TestClient, offline: Offline
) -> None:
    first = submit(api, MUSIC)
    submit(api, EFFECT)
    submit(api, IMPORT)

    assert offline.queue.woken == ["gpu.music", "gpu.effects", "io"]
    job = api.get(first["poll"]).json()
    assert (job["status"], job["progress"], job["outputs"]) == ("queued", 0, [])
    assert PROMPT not in job["summary"]


def test_a_waiting_job_says_when_its_worker_is_not_running(
    api: TestClient, offline: Offline
) -> None:
    job = submit(api, EFFECT)

    def summaries() -> list[str]:
        listed = api.get("/api/jobs").json()["items"]
        return [api.get(job["poll"]).json()["summary"], *(one["summary"] for one in listed)]

    assert summaries() == ["Waiting: its worker is not running"] * 2
    offline.redis.values[PREFIX + "gpu.effects"] = WorkerState().model_dump_json()
    assert summaries() == ["Waiting for its turn"] * 2


def test_the_same_key_gives_one_job(api: TestClient, offline: Offline) -> None:
    key = {"Idempotency-Key": "one"}
    first = submit(api, MUSIC, **key)
    again = submit(api, MUSIC, **key)
    other = api.post("/v1/jobs", json=EFFECT, headers=key)

    assert again == first
    assert history(api) == [first["job_id"]]
    assert offline.queue.woken == ["gpu.music"]
    assert (other.status_code, other.json()["code"]) == (409, "idempotency_conflict")


async def test_a_key_that_was_taken_since_the_look_gives_that_job(
    offline: Offline, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Two requests at once: both look first and find nothing."""
    request = LibraryImportRequest.model_validate(IMPORT)
    first = await offline.jobs.submit(request, "one")
    look = offline.jobs._same
    looks: list[str] = []

    async def blind_once(key: str, fingerprint: bytes) -> Any:
        looks.append(key)
        return None if len(looks) == 1 else await look(key, fingerprint)

    monkeypatch.setattr(offline.jobs, "_same", blind_once)
    second = await offline.jobs.submit(request, "one")

    assert second.job_id == first.job_id
    assert offline.queue.woken == ["io"]


async def test_waiting_for_a_job_does_not_hold_up_another_request(offline: Offline) -> None:
    transport = httpx.ASGITransport(app=offline.app)
    offline.app.state.resources = offline.resources
    async with httpx.AsyncClient(
        transport=transport, base_url="http://test", headers=HEADERS
    ) as api:
        waiting = asyncio.create_task(api.post("/v1/jobs", json={**MUSIC, "wait_s": 1}))
        await asyncio.sleep(0.1)
        assert offline.open_sessions == 0
        began = time.monotonic()
        other = await api.get("/api/jobs")
        took = time.monotonic() - began
        assert not waiting.done()
        answer = await waiting

    assert other.status_code == 200
    assert took < 0.5
    assert (answer.status_code, answer.json()["status"]) == (202, "queued")


async def test_waiting_answers_with_the_job_once_it_ended(offline: Offline) -> None:
    accepted = await offline.jobs.submit(SoundEffectRequest.model_validate(EFFECT), None)
    waiting = asyncio.create_task(offline.jobs.finished(accepted.job_id, 10))
    await asyncio.sleep(0.05)
    await run_next(offline.worker(), "gpu.effects", FakeEngine())

    job = await waiting
    assert job is not None
    assert job.status == "succeeded"


def test_a_full_queue_is_refused_with_a_time_to_come_back(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(service.MAX_WAITING, "music", 2)
    kept = [submit(api, MUSIC, **{"Idempotency-Key": str(n)})["job_id"] for n in range(2)]
    full = api.post("/v1/jobs", json=MUSIC)
    known = submit(api, MUSIC, **{"Idempotency-Key": "0"})

    assert (full.status_code, full.json()["code"]) == (429, "queue_full")
    assert int(full.headers["Retry-After"]) > 0
    assert known["job_id"] == kept[0], "an accepted job is still answered"
    submit(api, EFFECT)
    api.post(f"/v1/jobs/{kept[0]}/cancel")
    submit(api, MUSIC)


def test_a_job_is_accepted_while_the_broker_is_away(api: TestClient, offline: Offline) -> None:
    offline.queue.down = True

    assert submit(api, MUSIC)["status"] == "queued"
    assert len(history(api)) == 1


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({**EFFECT, "params": {"prompt": PROMPT, "seconds": 31}}, "params.seconds"),
        ({**MUSIC, "params": {"prompt": PROMPT, "seconds": 5}}, "params.seconds"),
        ({**MUSIC, "params": {**MUSIC["params"], "model": "fake-effects"}}, "params.model"),
        ({**EFFECT, "params": {**EFFECT["params"], "model": "nobody"}}, "params.model"),
    ],
)
def test_a_value_the_model_cannot_use_is_refused_by_name(
    api: TestClient, offline: Offline, body: dict[str, Any], field: str
) -> None:
    answer = api.post("/v1/jobs", json=body)

    assert (answer.status_code, answer.json()["field"]) == (422, field)
    assert PROMPT not in answer.text
    assert history(api) == []
    assert offline.queue.woken == []


@pytest.mark.parametrize(
    ("lacks", "sent", "field"),
    [
        ({"accepts": ["key", "seed"], "bpm": None}, {"bpm": 90}, "params.bpm"),
        ({"bpm": {"min": 60, "max": 180}}, {"bpm": 200}, "params.bpm"),
        ({"accepts": ["bpm", "seed"]}, {"key": "F# minor"}, "params.key"),
        ({"accepts": ["bpm"]}, {"seed": 7}, "params.seed"),
        ({"max_count": 2}, {"count": 3}, "params.count"),
        (None, {"instrumental": False}, "params.instrumental"),
    ],
)
def test_a_parameter_the_model_lacks_is_refused_by_name(
    api: TestClient, offline: Offline, lacks: dict[str, Any] | None, sent: Any, field: str
) -> None:
    model = offline.models.known["fake-music"]
    if lacks is None:
        model.capabilities = ["music", "tempo"]
    else:
        model.limits = model.limits.model_validate({**model.limits.model_dump(), **lacks})
    params = {"prompt": PROMPT, "seconds": 30, **sent}
    answer = api.post("/v1/jobs", json={"operation": "music", "params": params})

    assert (answer.status_code, answer.json()["field"]) == (422, field)


def test_a_model_that_is_not_downloaded_takes_no_job(api: TestClient) -> None:
    body = {**EFFECT, "params": {**EFFECT["params"], "model": "fake-home"}}
    answer = api.post("/v1/jobs", json=body)

    assert (answer.status_code, answer.json()["code"]) == (503, "not_ready")
    assert answer.json()["field"] == "params.model"


def test_the_history_pages_without_gaps_while_jobs_come_and_go(api: TestClient) -> None:
    made = [submit(api, EFFECT)["job_id"] for _ in range(7)][::-1]
    first = api.get("/api/jobs", params={"limit": 3}).json()
    seen = [job["job_id"] for job in first["items"]]
    # New ones arrive, and the job that the cursor stands on goes away.
    submit(api, MUSIC)
    api.post(f"/v1/jobs/{seen[-1]}/cancel")
    assert api.delete(f"/api/jobs/{seen[-1]}").status_code == 204
    cursor = first["next_cursor"]
    while cursor:
        page = api.get("/api/jobs", params={"limit": 3, "cursor": cursor}).json()
        seen += [job["job_id"] for job in page["items"]]
        cursor = page["next_cursor"]

    assert seen == made


def test_the_history_shows_what_was_asked_and_can_be_filtered(api: TestClient) -> None:
    tune = submit(api, MUSIC)["job_id"]
    noise = submit(api, EFFECT)["job_id"]
    api.post(f"/v1/jobs/{noise}/cancel")

    assert history(api, operation="music") == [tune]
    assert history(api, status="cancelled") == [noise]
    assert history(api, status="cancelled", operation="music") == []
    asked = api.get("/api/jobs").json()["items"][1]
    assert asked["params"]["bpm"] == 90
    assert asked["finished_at"] is None


@pytest.mark.parametrize("cursor", ["nonsense", "e30", "WzEsMl0", "%00", "é"])
def test_a_made_up_cursor_is_refused(api: TestClient, cursor: str) -> None:
    answer = api.get("/api/jobs", params={"cursor": cursor})

    assert (answer.status_code, answer.json()["field"]) == (422, "cursor")


async def test_a_job_can_be_deleted_once_it_ended_with_its_files(
    offline: Offline, api: TestClient
) -> None:
    job_id = submit(api, EFFECT)["job_id"]
    early = api.delete(f"/api/jobs/{job_id}")
    await run_next(offline.worker(), "gpu.effects", FakeEngine())
    output = api.get(f"/v1/jobs/{job_id}").json()["outputs"][0]
    part = api.get(output["url"], headers={"Range": "bytes=0-3"})
    storage = api.get("/api/storage").json()
    deleted = api.delete(f"/api/jobs/{job_id}")

    assert (early.status_code, early.json()["code"]) == (409, "job_not_finished")
    assert (part.status_code, part.content) == (206, b"fLaC")
    assert (storage["outputs"], storage["outputs_bytes"]) == (1, output["bytes"])
    assert deleted.status_code == 204
    assert offline.files() == []
    assert api.get(output["url"]).status_code == 404
    assert api.get(f"/v1/jobs/{job_id}").status_code == 404
    assert api.get("/api/storage").json()["outputs"] == 0


def test_what_is_not_there_is_404(api: TestClient) -> None:
    nobody = uuid.uuid4()
    answers = [
        api.get(f"/v1/jobs/{nobody}"),
        api.post(f"/v1/jobs/{nobody}/cancel"),
        api.get(f"/v1/outputs/{nobody}"),
        api.delete(f"/api/jobs/{nobody}"),
    ]

    assert [answer.json()["code"] for answer in answers] == ["not_found"] * 4


def test_the_feed_and_the_operations_say_what_the_workers_do(
    api: TestClient, offline: Offline
) -> None:
    card = FeedPool(name="A card", gpu=2, limit_mb=48_000, used_mb=20_000)
    state = WorkerState(
        model="fake-music",
        state="ready",
        gpu=2,
        since=5,
        busy=True,
        load_s={"fake-music": 41.5},
        cards=[card],
    )
    offline.redis.values[PREFIX + "gpu.music"] = state.model_dump_json()
    offline.redis.values[PREFIX + "io"] = "not a state"

    feed = api.get("/v1/status").json()
    music, effects, home = feed["models"]
    assert (music["state"], music["gpu"], music["busy"]) == ("ready", 2, True)
    assert (music["available"], music["expected_load_s"]) == (True, 41.5)
    assert music["licence"] == FREE_LICENCE.model_dump()
    assert (effects["state"], effects["available"]) == ("stopped", False)
    assert effects["reason"] == "its worker is not running"
    assert home["reason"] == "not downloaded"
    assert feed["pools"] == [card.model_dump()]

    ready = {
        o["id"]: (o["ready"], o["reason"]) for o in api.get("/v1/operations").json()["operations"]
    }
    assert ready == {
        "music": (True, None),
        "sound_effect": (False, "its worker is not running"),
        "library_import": (False, "its worker is not running"),
    }


def test_the_owner_chooses_the_default_model(api: TestClient, offline: Offline) -> None:
    offline.models.known["fake-home"].installed = True
    wrong = api.patch("/api/settings", json={"music_model": "fake-home"})
    chosen = api.patch("/api/settings", json={"sound_effect_model": "fake-home"})
    submit(api, EFFECT)
    listed = api.get("/v1/operations").json()["operations"][1]["models"]
    back = api.patch("/api/settings", json={"sound_effect_model": None})

    assert (wrong.status_code, wrong.json()["field"]) == (422, "music_model")
    assert chosen.json()["sound_effect_model"] == "fake-home"
    assert {model["id"]: model["default"] for model in listed} == {
        "fake-effects": False,
        "fake-home": True,
    }
    assert back.json()["sound_effect_model"] is None


def test_a_setting_keeps_what_was_not_sent_and_never_shows_a_key(api: TestClient) -> None:
    api.patch("/api/settings", json={"show_sharealike": True})
    api.patch("/api/settings", json={"sources": [{"source": "freesound", "key": "made-up-key"}]})
    api.patch("/api/settings", json={"sources": [{"source": "freesound", "enabled": False}]})
    kept = api.get("/api/settings")
    api.patch("/api/settings", json={"sources": [{"source": "freesound", "key": ""}]})

    assert kept.json()["show_sharealike"] is True
    assert kept.json()["sources"][1] == {"source": "freesound", "enabled": False, "key_set": True}
    assert "made-up-key" not in kept.text
    assert api.get("/api/settings").json()["sources"][1]["key_set"] is False


def test_one_job_of_the_history_can_be_read_with_what_was_asked(api: TestClient) -> None:
    job_id = submit(api, MUSIC)["job_id"]

    job = api.get(f"/api/jobs/{job_id}").json()

    assert (job["job_id"], job["params"]["bpm"]) == (job_id, 90)
    assert job["created_at"]
    assert api.get(f"/api/jobs/{uuid.uuid4()}").status_code == 404


def test_an_output_says_what_it_is_and_where_it_is_shown(api: TestClient, offline: Offline) -> None:
    """The four additions of the suite's manifest (opensuite.media-output/1)."""
    job_id = submit(api, EFFECT)["job_id"]
    asyncio.run(run_next(offline.worker(), "gpu.effects", FakeEngine()))

    output = api.get(f"/v1/jobs/{job_id}").json()["outputs"][0]

    assert output["schema"] == "opensuite.media-output/1"
    assert output["kind"] == "sound_effect"
    assert output["links"] == {"ui": f"/history?job={job_id}", "content": output["url"]}
    assert output["origin"]["licence"]["home_use_only"] is False


@pytest.mark.parametrize("loudness", [-31, -8])
def test_a_loudness_outside_the_range_is_refused_by_name(api: TestClient, loudness: int) -> None:
    params = {**EFFECT["params"], "loudness_lufs": loudness}

    answer = api.post("/v1/jobs", json={**EFFECT, "params": params})

    assert (answer.status_code, answer.json()["field"]) == (422, "params.loudness_lufs")
