"""The fake API keeps the frozen contract, so that a page built on it works on the real one."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from fake_api import create_fake_app
from opensoundroom.api import deps
from opensoundroom.main import create_app

PARAMS = {"prompt": "a calm piano", "seconds": 10, "bpm": 90}
MUSIC = {"operation": "music", "params": PARAMS}


def ended(client: TestClient, job_id: str) -> dict[str, Any]:
    """The job once it has ended."""
    until = time.monotonic() + 5
    while time.monotonic() < until:
        job: dict[str, Any] = client.get(f"/v1/jobs/{job_id}").json()
        if job["status"] in {"succeeded", "failed", "cancelled"}:
            return job
        time.sleep(0.01)
    raise AssertionError("the job did not end")


def test_the_fake_has_the_contract_of_the_real_api(tmp_path: Path) -> None:
    fake = create_fake_app(tmp_path)

    assert fake.openapi() == create_app().openapi()
    services = {
        deps.get_jobs,
        deps.get_models,
        deps.get_library,
        deps.get_preferences,
        deps.get_drafts,
        deps.get_household,
    }
    assert set(fake.dependency_overrides) == services


def test_a_job_is_accepted_then_makes_a_file_that_can_be_read_in_parts(client: TestClient) -> None:
    accepted = client.post("/v1/jobs", json=MUSIC)
    assert accepted.status_code == 202

    job = ended(client, accepted.json()["job_id"])
    assert job["status"] == "succeeded"
    output = job["outputs"][0]
    assert output["origin"]["asked"] == {
        "seconds": 10,
        "bpm": 90,
        "key": None,
        "lyrics": None,
        "loudness_lufs": None,
    }
    part = client.get(output["url"], headers={"Range": "bytes=0-3"})
    assert part.status_code == 206
    assert part.content == b"RIFF"


def test_waiting_answers_with_the_finished_job(client: TestClient) -> None:
    answer = client.post("/v1/jobs", json={**MUSIC, "wait_s": 5})

    assert answer.status_code == 200
    assert answer.json()["status"] == "succeeded"


def test_the_same_key_gives_the_same_job_and_refuses_another_request(client: TestClient) -> None:
    headers = {"Idempotency-Key": "one"}
    first = client.post("/v1/jobs", json=MUSIC, headers=headers).json()
    again = client.post("/v1/jobs", json=MUSIC, headers=headers).json()
    other = client.post("/v1/jobs", json={**MUSIC, "wait_s": 1}, headers=headers)

    assert again["job_id"] == first["job_id"]
    assert other.status_code == 409
    assert other.json()["code"] == "idempotency_conflict"


def test_a_running_job_can_be_cancelled(client: TestClient) -> None:
    slow = {"operation": "music", "params": {**PARAMS, "prompt": "slow"}}
    job_id = client.post("/v1/jobs", json=slow).json()["job_id"]
    client.post(f"/v1/jobs/{job_id}/cancel")

    job = ended(client, job_id)
    assert job["status"] == "cancelled"
    assert job["outputs"] == []


def test_a_value_the_model_lacks_is_refused_by_name(client: TestClient) -> None:
    body = {
        "operation": "sound_effect",
        "params": {"prompt": "rain", "seconds": 31},
    }
    answer = client.post("/v1/jobs", json=body)

    assert answer.status_code == 422
    assert answer.json()["field"] == "params.seconds"


def test_a_download_waits_for_the_licence(client: TestClient) -> None:
    refused = client.post("/api/models/fake-home/download")
    text = client.get("/api/models/fake-home/licence").json()
    stale = client.post("/api/models/fake-home/licence", json={"text_sha256": "0" * 64})
    accepted = client.post(
        "/api/models/fake-home/licence", json={"text_sha256": text["text_sha256"]}
    )
    started = client.post("/api/models/fake-home/download")

    assert (refused.status_code, refused.json()["code"]) == (409, "licence_not_accepted")
    assert (stale.status_code, stale.json()["code"]) == (409, "licence_changed")
    assert accepted.json()["licence"]["accepted_at"] is not None
    assert started.status_code == 202


def test_history_pages_without_gaps(client: TestClient) -> None:
    made = [client.post("/v1/jobs", json=MUSIC).json()["job_id"] for _ in range(5)]

    seen: list[str] = []
    cursor: str | None = None
    while True:
        sent = {"limit": "2", **({"cursor": cursor} if cursor else {})}
        page = client.get("/api/jobs", params=sent).json()
        seen += [job["job_id"] for job in page["items"]]
        cursor = page["next_cursor"]
        if cursor is None:
            break

    assert seen == made[::-1]


def test_a_library_key_is_never_read_back(client: TestClient) -> None:
    change = {"sources": [{"source": "freesound", "key": "made-up-key"}]}
    answer = client.patch("/api/settings", json=change)

    states = {state["source"]: state["key_set"] for state in answer.json()["sources"]}
    assert states == {"openverse": False, "freesound": True}
    assert "made-up-key" not in client.get("/api/settings").text


def test_the_status_feed_says_what_each_model_can_do(client: TestClient) -> None:
    feed = client.get("/v1/status").json()

    music = next(model for model in feed["models"] if model["id"] == "fake-music")
    assert music["kind"] == "sound"
    assert music["limits"]["bpm"] == {"min": 30, "max": 300}
    assert music["licence"]["id"] == "MIT"


def test_a_draft_is_approved_by_the_page_alone(client: TestClient) -> None:
    draft = client.post("/v1/drafts", json=MUSIC).json()
    path = f"/v1/drafts/{draft['draft_id']}/approve"

    assert client.post(path, json={"version": 1}).status_code == 403
    page = {"X-OpenSoundRoom-Page": "fake-page-token"}
    approved = client.post(path, json={"version": 1}, headers=page).json()

    assert approved["state"] == "approved"
    assert ended(client, approved["job"]["job_id"])["status"] == "succeeded"
