"""Music by ACE-Step's own API server (tag v0.1.8, docs/en/API.md), run as a child on loopback.

The server copies its code files into its checkpoint folder, so it gets a writable one holding links
to the weights and copies of the rest. It has no way to cancel a job or to unload a model: ending
the process does both.
"""

from __future__ import annotations

import json
import shutil
import sys
import time
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import httpx

from ..gpu.cards import Lease
from ..gpu.choose import from_settings
from ..registry import files
from ..registry.catalogue import Model, load_catalogue
from ..schemas.jobs import MusicParams
from ..settings import Settings
from ..workers.engine import Control, EngineError, Sound, Task
from .process import ChildProcess
from .warm import Check, Host, JobFailed, Options, WarmEngine, child_env, seeds

HOLDER = "opensoundroom:music"
ROOT = Path("/opt/ace")
PORT = 8001
OWN_COPIES = Path(".cache/acestep/tmp/api_audio")
# Seconds one call to the server may take: while it loads or decodes it can be slow to answer.
CALL_S = 30.0
# The turbo model's steps, as the publisher recommends and the prototype measured.
STEPS = 8


def prepare_checkpoints(models_dir: Path, model: Model, target: Path) -> None:
    """``target/<name>/`` as ACE-Step expects it: the first part under its repository's name, the
    other parts' folders as they are. Weights are links into the read-only store, the rest are
    copies."""
    for number, part in enumerate(model.parts):
        source = files.folder(models_dir, part)
        for file in part.files:
            if number == 0:
                destination = target / part.repo.rsplit("/", 1)[-1] / file.path
            elif "/" in file.path:
                destination = target / file.path
            else:
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.unlink(missing_ok=True)
            if destination.suffix == ".safetensors":
                destination.symlink_to(source / file.path)
            else:
                shutil.copyfile(source / file.path, destination)


def remove_own_copies(root: Path) -> None:
    """The tracks the server wrote for earlier jobs (its lifespan_runtime.py names the folder). It
    never deletes one, and the folder is a small one in memory."""
    for path in (root / OWN_COPIES).glob("*"):
        if path.is_file():
            path.unlink(missing_ok=True)


@dataclass(frozen=True)
class Server:
    """Where ACE-Step is and how it is started; ``command`` replaces it in tests."""

    root: Path = ROOT
    port: int = PORT
    command: Sequence[str] | None = None


class AceStep(WarmEngine):
    def __init__(self, host: Host, options: Options, server: Server | None = None) -> None:
        super().__init__(host, options)
        self.server = server or Server()
        self._url = f"http://127.0.0.1:{self.server.port}"

    def start(self, model: Model, lease: Lease) -> ChildProcess:
        root = self.server.root
        # A job that was stopped, or a server that died, left its tracks.
        remove_own_copies(root)
        prepare_checkpoints(self.models_dir, model, root / "checkpoints")
        venv = root / ".venv" / "bin"
        command = self.server.command or [
            str(venv / "acestep-api"),
            "--host",
            "127.0.0.1",
            "--port",
            str(self.server.port),
        ]
        env = child_env(
            lease,
            {
                "ACESTEP_CONFIG_PATH": model.parts[0].repo.rsplit("/", 1)[-1],
                # Without the language model: faster, a third less memory, and a seed repeats.
                "ACESTEP_INIT_LLM": "false",
                # Load at start, so /health is true only when a job can run.
                "ACESTEP_NO_INIT": "false",
                # Never `auto`: with a network it could fall back to another download site.
                "ACESTEP_DOWNLOAD_SOURCE": "huggingface",
                "HF_HUB_OFFLINE": "1",
                "TRANSFORMERS_OFFLINE": "1",
                "PATH": f"{venv}:{Path(sys.executable).parent}:/usr/local/bin:/usr/bin:/bin",
            },
        )
        return ChildProcess(command, env=env, cwd=None if self.server.command else root)

    def wait_ready(self, child: ChildProcess, check: Check) -> None:
        with httpx.Client(base_url=self._url, timeout=CALL_S) as client:
            while True:
                check()
                try:
                    answer = client.get("/health")
                    ok = answer.status_code == httpx.codes.OK
                    if ok and answer.json()["data"]["models_initialized"]:
                        return
                except (httpx.TransportError, ValueError, KeyError, TypeError):
                    pass
                time.sleep(self.options.poll_s)

    def make(self, child: ChildProcess, task: Task, control: Control, check: Check) -> list[Sound]:
        params = task.params
        if not isinstance(params, MusicParams):
            raise EngineError("This engine makes music only.")
        chosen = seeds(params)
        control.report(0.1, "Making the music")
        with httpx.Client(base_url=self._url, timeout=CALL_S) as client:
            data = self._call(client, "/release_task", _request(params, chosen), check)
            results = self._wait_for(client, str(data["task_id"]), control, check)
            sounds = []
            for number, (result, seed) in enumerate(zip(results, chosen, strict=True)):
                path = task.folder / f"ace-{number}.wav"
                self._fetch(client, result["file"], path, check)
                sounds.append(Sound(path, seed=seed))
        remove_own_copies(self.server.root)
        return sounds

    def _call(self, client: httpx.Client, route: str, body: dict[str, Any], check: Check) -> Any:
        """The data of the server's answer envelope."""
        try:
            answer = client.post(route, json=body)
            if answer.status_code >= httpx.codes.BAD_REQUEST:
                raise JobFailed(f"The model server refused the job ({answer.status_code}).")
            return answer.json()["data"]
        except (httpx.TransportError, ValueError, KeyError):
            check()
            raise EngineError("The model server did not answer.") from None

    def _wait_for(
        self, client: httpx.Client, task_id: str, control: Control, check: Check
    ) -> list[dict[str, Any]]:
        while True:
            check()
            item = self._call(client, "/query_result", {"task_id_list": [task_id]}, check)[0]
            results = json.loads(item["result"]) if item["result"] else []
            if item["status"] == 1:
                return results
            if item["status"] != 0:
                raise JobFailed("The model could not make this music.")
            done = results[0].get("progress", 0) if results else 0
            control.report(0.1 + 0.85 * float(done), "Making the music")
            control.stop.wait(self.options.poll_s)

    def _fetch(self, client: httpx.Client, url: str, path: Path, check: Check) -> None:
        try:
            with client.stream("GET", url) as answer:
                answer.raise_for_status()
                with path.open("wb") as out:
                    for piece in answer.iter_bytes():
                        out.write(piece)
        except httpx.HTTPError:
            check()
            raise EngineError("The model server gave no file.") from None


def _request(params: MusicParams, chosen: list[int]) -> dict[str, Any]:
    body: dict[str, Any] = {
        "task_type": "text2music",
        "prompt": params.prompt,
        "lyrics": params.lyrics or ("[Instrumental]" if params.instrumental else ""),
        "audio_duration": params.seconds,
        "batch_size": params.count,
        "use_random_seed": False,
        "seed": ",".join(str(seed) for seed in chosen),
        "inference_steps": STEPS,
        "thinking": False,
        "use_cot_caption": False,
        "use_cot_language": False,
        # 32 bit float: the level is set here, so nothing is clipped on the way.
        "audio_format": "wav32",
    }
    if params.bpm is not None:
        body["bpm"] = params.bpm
    if params.key is not None:
        body["key_scale"] = params.key
    return body


def engine() -> AceStep:
    """The engine of the music queue, from this install's settings."""
    settings = Settings()
    cards = from_settings(settings, HOLDER)
    cards.release_left_over()
    host = Host(cards, settings.models_dir, load_catalogue())
    return AceStep(host, Options(idle_s=settings.idle_s, start_s=600))
