"""A stand-in for the ACE-Step API server: its wire, no model.

    python tests/fakes/fake_ace_step.py --port 8001 [--mode MODE]

It answers `/health`, `/release_task`, `/query_result` and `/v1/audio` as ACE-Step 1.5 does at tag
v0.1.8 (commit dce621408b, acestep/api/http/): the same envelope, the result as a JSON string, 0, 1
and 2 for the status, and 429 when the queue is full. One task runs at a time. The file is a tone
of the length that was asked for; only `wav` and `wav32` (both written as 16 bit) are served.

For the lanes' tests: `--request-log FILE` appends each request body as one JSON line, `--folder
DIR` is where the tracks are written, `--grandchild FILE` starts a process of its own and writes its
pid there, and `--ignore-term` ignores SIGTERM, as the real server does in mid-run.

Modes, for the ways a child process goes wrong:

* ``ok``         every task succeeds
* ``fail``       every task fails
* ``hang``       a task runs for ever
* ``crash``      the process ends in the middle of the first task
* ``unhealthy``  `/health` answers 503 for ever
* ``short``      the file is half as long as asked
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, get_args
from urllib.parse import quote

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse

from tone import write_tone

Mode = Literal["ok", "fail", "hang", "crash", "unhealthy", "short"]
QUEUE_SIZE = 3
CRASH_CODE = 70
STATUS_CODES = {"queued": 0, "running": 0, "succeeded": 1, "failed": 2}


@dataclass
class Task:
    """One request and where it is."""

    body: dict[str, Any]
    id: str = field(default_factory=lambda: str(uuid.uuid4()))
    created: float = field(default_factory=time.time)
    status: str = "queued"
    files: list[Path] = field(default_factory=list)


def _envelope(data: object) -> dict[str, object]:
    return {
        "data": data,
        "code": 200,
        "error": None,
        "timestamp": int(time.time() * 1000),
        "extra": None,
    }


def _results(task: Task) -> list[dict[str, Any]]:
    common = {
        "wave": "",
        "status": STATUS_CODES[task.status],
        "create_time": int(task.created),
        "env": "development",
        "stage": task.status,
    }
    if task.status != "succeeded":
        return [{"file": "", "progress": 0.0, **common}]
    metas = {
        "bpm": task.body.get("bpm"),
        "duration": task.body["audio_duration"],
        "genres": "",
        "keyscale": task.body.get("key_scale", ""),
        "timesignature": "",
    }
    return [
        {
            "file": f"/v1/audio?path={quote(str(path), safe='')}",
            "prompt": task.body.get("prompt", ""),
            "lyrics": task.body.get("lyrics", ""),
            "metas": metas,
            "seed_value": str(task.body.get("seed", 0)),
            "progress": 1.0,
            **common,
        }
        for path in task.files
    ]


def _record(log: Path | None, body: dict[str, Any]) -> None:
    """One request as a line of the log, when a test asked for one."""
    if log is not None:
        with log.open("a", encoding="utf-8") as lines:
            lines.write(json.dumps(body) + "\n")


def create_app(
    mode: Mode, folder: Path, task_s: float = 0.05, request_log: Path | None = None
) -> FastAPI:
    """The fake server, writing its files under ``folder``."""
    app = FastAPI()
    tasks: dict[str, Task] = {}
    background: set[asyncio.Task[None]] = set()
    turn = asyncio.Lock()

    async def run(task: Task) -> None:
        async with turn:
            task.status = "running"
            await asyncio.sleep(task_s)
            if mode == "crash":
                os._exit(CRASH_CODE)
            if mode == "hang":
                await asyncio.Event().wait()
            if mode == "fail":
                task.status = "failed"
                return
            seconds = task.body["audio_duration"] * (0.5 if mode == "short" else 1)
            for number in range(task.body.get("batch_size", 2)):
                path = folder / f"{task.id}_{number}.wav"
                await asyncio.to_thread(write_tone, path, seconds, 220 + 55 * number)
                task.files.append(path)
            task.status = "succeeded"

    @app.get("/health")
    async def health() -> dict[str, object]:
        if mode == "unhealthy":
            raise HTTPException(503, "still loading")
        return _envelope(
            {
                "status": "ok",
                "service": "ACE-Step API",
                "version": "1.0",
                "models_initialized": True,
                "llm_initialized": False,
                "loaded_model": "acestep-v15-xl-turbo",
                "loaded_lm_model": None,
            }
        )

    @app.post("/release_task")
    async def release_task(request: Request) -> dict[str, object]:
        body = await request.json()
        _record(request_log, body)
        if body.get("audio_format", "mp3") not in ("wav", "wav32"):
            raise HTTPException(400, "this fake writes wav only")
        waiting = sum(task.status == "queued" for task in tasks.values())
        if waiting >= QUEUE_SIZE:
            raise HTTPException(429, "Server busy: queue is full")
        task = Task({"audio_duration": 30.0, **body})
        tasks[task.id] = task
        running = asyncio.create_task(run(task))
        background.add(running)
        running.add_done_callback(background.discard)
        return _envelope({"task_id": task.id, "status": "queued", "queue_position": waiting + 1})

    @app.post("/query_result")
    async def query_result(request: Request) -> dict[str, object]:
        wanted = (await request.json()).get("task_id_list", "[]")
        ids = wanted if isinstance(wanted, list) else json.loads(wanted)
        return _envelope(
            [
                {
                    "task_id": task.id,
                    "result": json.dumps(_results(task)),
                    "status": STATUS_CODES[task.status],
                    "progress_text": "",
                }
                for task in (tasks[one] for one in ids if one in tasks)
            ]
        )

    @app.get("/v1/audio")
    def audio(path: str) -> FileResponse:
        asked = Path(path).resolve()
        if not asked.is_relative_to(folder.resolve()):
            raise HTTPException(403, "Access denied: path outside allowed directory")
        if not asked.is_file():
            raise HTTPException(404, "Audio file not found")
        return FileResponse(asked, media_type="audio/wav")

    return app


class _DeafServer(uvicorn.Server):
    """It keeps the process' own signal handling, so an ignored SIGTERM stays ignored."""

    @contextlib.contextmanager
    def capture_signals(self) -> Iterator[None]:
        yield


def main() -> None:
    """Serve on loopback until the process is ended."""
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--mode", choices=get_args(Mode), default="ok")
    parser.add_argument("--task-seconds", type=float, default=0.05)
    parser.add_argument("--request-log", type=Path)
    parser.add_argument("--folder", type=Path)
    parser.add_argument("--grandchild", type=Path)
    parser.add_argument("--ignore-term", action="store_true")
    args = parser.parse_args()
    if args.ignore_term:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
    if args.grandchild is not None:
        child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"])
        args.grandchild.write_text(str(child.pid), encoding="utf-8")
    with tempfile.TemporaryDirectory(prefix="fake-ace-step-") as made:
        folder = args.folder or Path(made)
        app = create_app(args.mode, folder, args.task_seconds, args.request_log)
        config = uvicorn.Config(app, host="127.0.0.1", port=args.port, log_level="warning")
        server = _DeafServer(config) if args.ignore_term else uvicorn.Server(config)
        server.run()


if __name__ == "__main__":
    main()
