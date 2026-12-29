"""Real models through the running stack: a job of each kind, a cancel, an idle unload and a refused
card. Book the card first (CLAUDE.md), start the stack with the model workers, then run
`scripts/wave.sh gpu` with:

    SOUNDROOM_TEST_API         default http://127.0.0.1:5774
    SOUNDROOM_TEST_TOKEN_FILE  default secrets/api_token; empty when the API address is the web
                               page's (http://127.0.0.1:5773), whose server holds the token
    SOUNDROOM_TEST_IDLE_S      the stack's OPENSOUNDROOM_IDLE_S
    SOUNDROOM_TEST_LEASE_TOOL  the folder of the gpu-lease tool the stack uses
    SOUNDROOM_TEST_GPU         the card the stack is kept to (OPENSOUNDROOM_GPUS)
    SOUNDROOM_TEST_OUT         a folder that keeps the sounds, to listen to

One model is on the card at a time: each test waits until the one before has left it.
"""

from __future__ import annotations

import importlib.util
import os
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest

from opensoundroom.presence import EVERY_S

ROOT = Path(__file__).resolve().parents[2]
# A first start of the effects model compiles it. The variables are not OPENSOUNDROOM_ ones: the
# tests' own setup removes those.
JOB_S = 1200

pytestmark = [pytest.mark.gpu, pytest.mark.timeout(JOB_S + 120)]


def setting(name: str, default: str | None = None) -> str:
    value = os.environ.get(f"SOUNDROOM_TEST_{name}", default)
    if value is None:
        pytest.fail(f"set SOUNDROOM_TEST_{name} (see the top of this file)")
    return value


@pytest.fixture
def api() -> Iterator[httpx.Client]:
    token_file = setting("TOKEN_FILE", str(ROOT / "secrets/api_token"))
    address = setting("API", "http://127.0.0.1:5774")
    if token_file:
        headers = {"Authorization": f"Bearer {Path(token_file).read_text().strip()}"}
    else:
        # The web server refuses a change that names no origin, as a browser would name its own.
        headers = {"Origin": address}
    with httpx.Client(base_url=address, headers=headers, timeout=60) as client:
        wait_until_stopped(client)
        yield client


def states(api: httpx.Client) -> dict[str, str]:
    return {model["id"]: model["state"] for model in api.get("/v1/status").json()["models"]}


def wait_until_stopped(api: httpx.Client) -> None:
    until = time.monotonic() + float(setting("IDLE_S")) + 120
    while set(states(api).values()) != {"stopped"}:
        assert time.monotonic() < until, f"a model did not leave the card: {states(api)}"
        time.sleep(2)


def submit(api: httpx.Client, operation: str, **params: Any) -> str:
    answer = api.post("/v1/jobs", json={"operation": operation, "params": params})
    assert answer.status_code == httpx.codes.ACCEPTED, answer.text
    return str(answer.json()["job_id"])


def job(api: httpx.Client, job_id: str) -> dict[str, Any]:
    found: dict[str, Any] = api.get(f"/v1/jobs/{job_id}").json()
    return found


def wait_for(api: httpx.Client, job_id: str, condition: Any, seconds: float) -> dict[str, Any]:
    until = time.monotonic() + seconds
    while True:
        now = job(api, job_id)
        if condition(now):
            return now
        assert now["status"] not in ("failed", "cancelled"), now
        assert time.monotonic() < until, now
        time.sleep(0.5)


def succeeded(api: httpx.Client, job_id: str) -> dict[str, Any]:
    return wait_for(api, job_id, lambda j: j["status"] == "succeeded", JOB_S)


def keep(api: httpx.Client, output: dict[str, Any], name: str) -> None:
    folder = Path(setting("OUT"))
    folder.mkdir(parents=True, exist_ok=True)
    answer = api.get(output["url"])
    answer.raise_for_status()
    (folder / name).write_bytes(answer.content)


def check(output: dict[str, Any], seconds: float, channels: int) -> None:
    measured = output["measured"]
    assert abs(measured["seconds"] - seconds) < 0.2, measured
    assert (measured["sample_rate"], measured["channels"]) == (48_000, channels), measured
    assert float(measured["peak_dbtp"]) <= -0.8, measured
    assert float(measured["loudness_lufs"]) > -50, measured


def test_a_music_job_makes_a_track_of_the_asked_length(api: httpx.Client) -> None:
    prompt = "Warm acoustic folk guitar with light brushed drums, relaxed road trip"
    job_id = submit(api, "music", prompt=prompt, seconds=30, bpm=120, seed=7)

    done = succeeded(api, job_id)

    (output,) = done["outputs"]
    check(output, 30, 2)
    assert output["origin"]["seed"] == 7
    assert output["origin"]["licence"]["id"] == "MIT"
    keep(api, output, "music-30s.flac")


def test_an_effect_job_makes_a_sound_of_the_asked_length(api: httpx.Client) -> None:
    job_id = submit(
        api, "sound_effect", prompt="A heavy wooden door creaks open", seconds=6, seed=7
    )

    done = succeeded(api, job_id)

    (output,) = done["outputs"]
    check(output, 6, 1)
    assert output["origin"]["licence"]["id"] == "Apache-2.0"
    keep(api, output, "effect-6s.flac")


def test_a_running_job_is_cancelled_and_frees_the_card(api: httpx.Client) -> None:
    job_id = submit(api, "music", prompt="Cinematic strings", seconds=600, count=4, seed=1)
    wait_for(api, job_id, lambda j: j["summary"] == "Making the music", JOB_S)
    time.sleep(3)

    asked = api.post(f"/v1/jobs/{job_id}/cancel").json()
    done = wait_for_end(api, job_id, 60)

    assert asked["status"] in ("cancelling", "cancelled")
    assert (done["status"], done["outputs"]) == ("cancelled", [])
    # The worker says what its model does every EVERY_S seconds, so the word may be that old. An
    # idle unload cannot pass for the cancel's: the stack's idle time is longer than this wait.
    assert float(setting("IDLE_S")) > 2 * EVERY_S
    until = time.monotonic() + 2 * EVERY_S
    while (state := states(api)["ace-step-1.5-xl-turbo"]) != "stopped":
        assert time.monotonic() < until, state
        time.sleep(1)


def wait_for_end(api: httpx.Client, job_id: str, seconds: float) -> dict[str, Any]:
    until = time.monotonic() + seconds
    while job(api, job_id)["status"] not in ("succeeded", "failed", "cancelled"):
        assert time.monotonic() < until, job(api, job_id)
        time.sleep(0.5)
    return job(api, job_id)


def test_an_idle_model_leaves_the_card(api: httpx.Client) -> None:
    job_id = submit(api, "sound_effect", prompt="Rain on a tin roof", seconds=3, seed=2)
    succeeded(api, job_id)
    assert states(api)["moss-soundeffect-v2"] == "ready"
    started = time.monotonic()

    wait_until_stopped(api)

    assert time.monotonic() - started >= float(setting("IDLE_S")) - 5


def lease_tool() -> Any:
    path = Path(setting("LEASE_TOOL")) / "gpu_lease.py"
    spec = importlib.util.spec_from_file_location("gpu_lease", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_a_job_waits_while_the_card_has_no_room_and_then_runs(api: httpx.Client) -> None:
    tool = lease_tool()
    gpu = int(setting("GPU"))
    room = next(g["room_mib"] for g in tool.status()["gpus"] if g["gpu"] == gpu)
    # A lease that uses no memory: only the others that ask the tool see it.
    blocker = tool.acquire("opensoundroom:wave-blocker", room - 1000, [gpu], ttl=300)
    try:
        job_id = submit(api, "sound_effect", prompt="A bicycle bell", seconds=2, seed=3)
        waiting = wait_for(api, job_id, lambda j: j["summary"].startswith("Waiting: no card"), 90)
        assert waiting["status"] == "queued"
    finally:
        tool.release(blocker["lease_id"])

    done = succeeded(api, job_id)

    check(done["outputs"][0], 2, 1)
