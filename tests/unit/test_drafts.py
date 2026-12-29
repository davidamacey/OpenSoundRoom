"""Drafts: a job that waits for a person's yes. The real service on the offline database."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from offline import PAGE_TOKEN, TOKEN, FakeEngine, Offline

from opensoundroom.services import drafts as service
from opensoundroom.services import jobs as job_service
from opensoundroom.workers import runner

HEADERS = {"Authorization": f"Bearer {TOKEN}"}
# What only the app's own page sends.
PAGE = {"X-OpenSoundRoom-Page": PAGE_TOKEN}
PARAMS: dict[str, Any] = {"prompt": "a slow waltz", "seconds": 30, "bpm": 90}
MUSIC: dict[str, Any] = {"operation": "music", "params": PARAMS}


@pytest.fixture
def offline(tmp_path: Path) -> Offline:
    return Offline(tmp_path)


@pytest.fixture
def api(offline: Offline) -> Iterator[TestClient]:
    with TestClient(offline.app, headers=HEADERS) as client:
        yield client


def create(api: TestClient, body: dict[str, Any] = MUSIC) -> dict[str, Any]:
    answer = api.post("/v1/drafts", json=body)
    assert answer.status_code == 201, answer.text
    made: dict[str, Any] = answer.json()
    return made


def approve(api: TestClient, draft: dict[str, Any], **headers: str) -> Any:
    return api.post(
        f"/v1/drafts/{draft['draft_id']}/approve",
        json={"version": draft["version"]},
        headers={**PAGE, **headers},
    )


def change(api: TestClient, draft: dict[str, Any], **params: Any) -> Any:
    body = {
        "operation": draft["operation"],
        "params": {**draft["params"], **params},
        "version": draft["version"],
    }
    return api.patch(f"/v1/drafts/{draft['draft_id']}", json=body)


def jobs(api: TestClient) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = api.get("/api/jobs").json()["items"]
    return items


def test_a_draft_queues_nothing(api: TestClient, offline: Offline) -> None:
    draft = create(api)

    assert (draft["state"], draft["version"], draft["job"]) == ("draft", 1, None)
    assert draft["params"]["bpm"] == 90
    assert draft["links"] == {"ui": f"/drafts/{draft['draft_id']}"}
    assert draft["expires_at"] is not None
    assert offline.queue.woken == []
    assert jobs(api) == []
    assert asyncio.run(runner.run_next(offline.worker(), "gpu.music", FakeEngine())) is False


@pytest.mark.parametrize(
    ("params", "field"),
    [({"bpm": 90}, "params.bpm"), ({"seconds": 31}, "params.seconds")],
)
def test_a_draft_is_checked_as_a_job_is(
    api: TestClient, params: dict[str, Any], field: str
) -> None:
    body = {"operation": "sound_effect", "params": {"prompt": "x", "seconds": 5, **params}}

    answer = api.post("/v1/drafts", json=body)

    assert (answer.status_code, answer.json()["field"]) == (422, field)


def test_the_token_alone_cannot_approve(api: TestClient, offline: Offline) -> None:
    """The chat holds the token and may create and read a draft, never approve it."""
    draft = create(api)
    path = f"/v1/drafts/{draft['draft_id']}/approve"
    sent = {"version": 1}

    for headers in ({}, {"X-OpenSoundRoom-Page": TOKEN}):
        answer = api.post(path, json=sent, headers=headers)
        assert (answer.status_code, answer.json()["code"]) == (403, "page_only")
    assert jobs(api) == []


def test_without_a_page_key_nobody_can_approve(api: TestClient, offline: Offline) -> None:
    offline.settings.page_token = None
    draft = create(api)

    assert approve(api, draft).status_code == 403


def test_approving_twice_makes_one_job(api: TestClient, offline: Offline) -> None:
    draft = create(api)

    first = approve(api, draft).json()
    second = approve(api, draft).json()

    assert first["state"] == "approved"
    assert first["job"]["job_id"] == second["job"]["job_id"]
    assert [job["job_id"] for job in jobs(api)] == [first["job"]["job_id"]]
    assert offline.queue.woken == ["gpu.music"]
    assert first["expires_at"] is None


def test_an_edit_from_an_old_copy_is_refused(api: TestClient) -> None:
    draft = create(api)
    newer = change(api, draft, bpm=120).json()
    assert (newer["version"], newer["params"]["bpm"]) == (2, 120)

    stale = change(api, draft, bpm=60)
    stale_yes = approve(api, draft)

    for answer in (stale, stale_yes):
        assert (answer.status_code, answer.json()["code"]) == (409, "draft_changed")
    assert api.get(f"/v1/drafts/{draft['draft_id']}").json()["params"]["bpm"] == 120
    assert jobs(api) == []


def test_a_change_keeps_the_operation(api: TestClient) -> None:
    draft = create(api)
    body = {"operation": "sound_effect", "params": {"prompt": "x", "seconds": 5}, "version": 1}

    answer = api.patch(f"/v1/drafts/{draft['draft_id']}", json=body)

    assert (answer.status_code, answer.json()["field"]) == (422, "operation")


def test_the_job_has_what_was_approved(api: TestClient, offline: Offline) -> None:
    draft = change(api, create(api), prompt="a fast reel", bpm=140).json()
    approve(api, draft)
    asyncio.run(runner.run_next(offline.worker(), "gpu.music", FakeEngine()))

    shown = api.get(f"/v1/drafts/{draft['draft_id']}").json()

    assert shown["job"]["status"] == "succeeded"
    assert shown["job"]["params"]["bpm"] == 140
    assert shown["job"]["outputs"][0]["origin"]["prompt"] == "a fast reel"


def test_an_approved_draft_is_closed(api: TestClient) -> None:
    draft = create(api)
    done = approve(api, draft).json()

    for answer in (change(api, done, bpm=100), api.delete(f"/v1/drafts/{draft['draft_id']}")):
        assert (answer.status_code, answer.json()["code"]) == (409, "draft_closed")


def test_a_discarded_draft_cannot_be_approved(api: TestClient) -> None:
    draft = create(api)
    path = f"/v1/drafts/{draft['draft_id']}"

    assert api.delete(path).status_code == 204
    assert api.delete(path).status_code == 204
    assert api.get(path).json()["state"] == "discarded"
    answer = approve(api, draft)
    assert (answer.status_code, answer.json()["code"]) == (409, "draft_closed")


def test_an_unknown_draft_is_not_found(api: TestClient) -> None:
    path = f"/v1/drafts/{uuid.uuid4()}"

    assert api.get(path).status_code == 404
    assert api.delete(path).status_code == 404
    assert approve(api, {"draft_id": uuid.uuid4(), "version": 1}).status_code == 404


def test_a_full_queue_leaves_the_draft_open(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(job_service.MAX_WAITING, "music", 0)
    draft = create(api)

    answer = approve(api, draft)

    assert (answer.status_code, answer.json()["code"]) == (429, "queue_full")
    assert api.get(f"/v1/drafts/{draft['draft_id']}").json()["state"] == "draft"


def test_the_open_drafts_are_bounded(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(service, "MAX_OPEN", 1)
    create(api)

    answer = api.post("/v1/drafts", json=MUSIC)

    assert (answer.status_code, answer.json()["code"]) == (429, "too_many_drafts")


def test_the_chat_link_is_built_from_the_address_in_the_settings_only(
    api: TestClient, offline: Offline
) -> None:
    body = {**MUSIC, "source": {"app": "hearth", "chat_id": "3f2a-9"}}
    assert create(api, body)["chat_url"] is None

    offline.settings.chat_url = "https://chat.example.test/"

    assert create(api, body)["chat_url"] == "https://chat.example.test/c/3f2a-9"
    assert create(api)["chat_url"] is None
    bad = {**MUSIC, "source": {"app": "hearth", "chat_id": "../../x"}}
    assert api.post("/v1/drafts", json=bad).status_code == 422


def test_the_page_lists_the_open_drafts_newest_first(api: TestClient) -> None:
    made = [create(api)["draft_id"] for _ in range(3)]
    api.delete(f"/v1/drafts/{made[1]}")

    first = api.get("/api/drafts", params={"limit": 1}).json()
    second = api.get("/api/drafts", params={"limit": 1, "cursor": first["next_cursor"]}).json()

    assert [first["items"][0]["draft_id"], second["items"][0]["draft_id"]] == [made[2], made[0]]
    assert second["next_cursor"] is None


def test_the_sweep_removes_unapproved_drafts_after_30_days(
    api: TestClient, offline: Offline
) -> None:
    kept, old, approved, discarded = (create(api) for _ in range(4))
    approve(api, approved)
    api.delete(f"/v1/drafts/{discarded['draft_id']}")
    long_ago = (datetime.now(UTC) - timedelta(days=31)).strftime("%Y-%m-%d %H:%M:%S.%f")
    for draft in (old, approved, discarded):
        offline.sql(
            f"UPDATE drafts SET created_at = '{long_ago}' "
            f"WHERE public_id = '{uuid.UUID(draft['draft_id']).hex}'"
        )

    asyncio.run(runner.sweep(offline.sessions, offline.queue, set()))

    codes = {
        name: api.get(f"/v1/drafts/{draft['draft_id']}").status_code
        for name, draft in [
            ("kept", kept),
            ("old", old),
            ("approved", approved),
            ("discarded", discarded),
        ]
    }
    assert codes == {"kept": 200, "old": 404, "approved": 200, "discarded": 404}


def test_deleting_the_job_removes_the_draft_and_its_words(
    api: TestClient, offline: Offline
) -> None:
    draft = create(api)
    job = approve(api, draft).json()["job"]
    api.post(f"/v1/jobs/{job['job_id']}/cancel")

    assert api.delete(f"/api/jobs/{job['job_id']}").status_code == 204

    assert api.get(f"/v1/drafts/{draft['draft_id']}").status_code == 404
