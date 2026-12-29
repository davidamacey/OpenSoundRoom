"""The stand-in for ACE-Step's server, run as a child process the way a worker runs the real one."""

from __future__ import annotations

import json
import socket
import subprocess
import sys
import time
import wave
from collections.abc import Iterator
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from typing import Any

import httpx
import pytest

from fake_ace_step import CRASH_CODE

SERVER = Path(__file__).resolve().parents[1] / "fakes" / "fake_ace_step.py"
TASK = {"prompt": "a calm piano", "audio_duration": 10, "batch_size": 1, "audio_format": "wav"}


@contextmanager
def server(mode: str) -> Iterator[tuple[httpx.Client, subprocess.Popen[bytes]]]:
    """The fake on a free port, once it answers at all."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    child = subprocess.Popen([sys.executable, str(SERVER), "--port", str(port), "--mode", mode])
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=5) as client:
            until = time.monotonic() + 20
            while True:
                try:
                    client.get("/health")
                    break
                except httpx.ConnectError:
                    if time.monotonic() > until:
                        raise
                    time.sleep(0.05)
            yield client, child
    finally:
        child.terminate()
        child.wait(timeout=10)


def ended(client: httpx.Client, task_id: str) -> dict[str, Any]:
    """The answer for a task once its status is no longer 0."""
    until = time.monotonic() + 10
    while time.monotonic() < until:
        sent = {"task_id_list": [task_id]}
        answer: dict[str, Any] = client.post("/query_result", json=sent).json()["data"][0]
        if answer["status"] != 0:
            return answer
        time.sleep(0.02)
    raise AssertionError("the task did not end")


@pytest.mark.parametrize(("mode", "seconds"), [("ok", 10), ("short", 5)])
def test_a_task_gives_a_file_of_the_mode_s_length(mode: str, seconds: int) -> None:
    with server(mode) as (client, _):
        task_id = client.post("/release_task", json=TASK).json()["data"]["task_id"]
        answer = ended(client, task_id)
        file = json.loads(answer["result"])[0]["file"]
        sound = client.get(file).content

    assert answer["status"] == 1
    with wave.open(BytesIO(sound)) as opened:
        assert opened.getnframes() / opened.getframerate() == seconds


def test_a_failed_task_has_status_2_and_no_file() -> None:
    with server("fail") as (client, _):
        task_id = client.post("/release_task", json=TASK).json()["data"]["task_id"]
        answer = ended(client, task_id)

    assert answer["status"] == 2
    assert json.loads(answer["result"])[0]["file"] == ""


def test_an_unhealthy_server_never_says_ok() -> None:
    with server("unhealthy") as (client, _):
        assert client.get("/health").status_code == 503


def test_a_crash_ends_the_process() -> None:
    with server("crash") as (client, child):
        client.post("/release_task", json=TASK)

        assert child.wait(timeout=10) == CRASH_CODE


def test_a_full_queue_is_429_and_a_hanging_task_stays_running() -> None:
    with server("hang") as (client, _):
        first = client.post("/release_task", json=TASK).json()["data"]["task_id"]
        time.sleep(0.2)
        codes = [client.post("/release_task", json=TASK).status_code for _ in range(4)]
        sent = {"task_id_list": json.dumps([first])}
        still = client.post("/query_result", json=sent).json()["data"][0]

    assert codes == [200, 200, 200, 429]
    assert still["status"] == 0


def test_a_file_outside_its_folder_is_refused() -> None:
    with server("ok") as (client, _):
        assert client.get("/v1/audio", params={"path": "/etc/hostname"}).status_code == 403
