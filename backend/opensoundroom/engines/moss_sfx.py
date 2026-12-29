"""Sound effects by MOSS-SoundEffect v2.0's own pipeline, run by `moss_runner.py` in the model's
own Python as a child process that takes one job a line."""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from ..gpu.cards import Lease
from ..gpu.choose import from_settings
from ..registry import files
from ..registry.catalogue import Model, load_catalogue
from ..schemas.jobs import SoundEffectParams
from ..settings import Settings
from ..workers.engine import Control, EngineError, Sound, Task
from .process import ChildProcess
from .warm import Check, Host, JobFailed, Options, WarmEngine, child_env, seeds

HOLDER = "opensoundroom:effects"
PYTHON = Path("/opt/moss/venv/bin/python")
RUNNER = Path(__file__).with_name("moss_runner.py")


class MossSfx(WarmEngine):
    def __init__(self, host: Host, options: Options, command: Sequence[str] | None = None) -> None:
        super().__init__(host, options)
        # -P: the runner's folder is not on the path, so no file of ours stands in for a library.
        self.command = list(command) if command else [str(PYTHON), "-P", "-u", str(RUNNER)]

    def start(self, model: Model, lease: Lease) -> ChildProcess:
        weights = files.folder(self.models_dir, model.parts[0])
        env = child_env(lease, {"HF_HUB_OFFLINE": "1", "TRANSFORMERS_OFFLINE": "1"})
        return ChildProcess([*self.command, "--model", str(weights)], env=env, lines=True)

    def wait_ready(self, child: ChildProcess, check: Check) -> None:
        while True:
            check()
            answer = child.read(self.options.poll_s)
            if answer is not None and answer.get("event") == "ready":
                return

    def make(self, child: ChildProcess, task: Task, control: Control, check: Check) -> list[Sound]:
        params = task.params
        if not isinstance(params, SoundEffectParams):
            raise EngineError("This engine makes sound effects only.")
        chosen = seeds(params)
        sounds = []
        for number, seed in enumerate(chosen):
            path = task.folder / f"moss-{number}.wav"
            child.send(
                {
                    "id": number,
                    "prompt": params.prompt,
                    "seconds": params.seconds,
                    "seed": seed,
                    "path": str(path),
                }
            )
            self._wait_for(child, number, len(chosen), control, check)
            sounds.append(Sound(path, seed=seed))
        return sounds

    def _wait_for(
        self, child: ChildProcess, number: int, count: int, control: Control, check: Check
    ) -> None:
        while True:
            check()
            answer = child.read(self.options.poll_s)
            if answer is None or answer.get("id") != number:
                continue
            event = answer.get("event")
            if event == "done":
                return
            if event == "failed":
                error = str(answer.get("error"))
                if "OutOfMemory" in error:
                    raise EngineError("The card ran out of memory.")
                raise JobFailed(f"The model could not make this sound ({error}).")
            done = (number + float(answer.get("fraction", 0))) / count
            control.report(0.1 + 0.85 * done, "Making the sound")


def engine() -> MossSfx:
    """The engine of the effects queue, from this install's settings."""
    settings = Settings()
    cards = from_settings(settings, HOLDER)
    cards.release_left_over()
    host = Host(cards, settings.models_dir, load_catalogue())
    return MossSfx(host, Options(idle_s=settings.idle_s, start_s=900))
