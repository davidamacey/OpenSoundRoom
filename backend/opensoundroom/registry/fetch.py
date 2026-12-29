"""Fetch one part in a child process.

`snapshot_download` cannot be stopped from outside, so it runs as `python -m
opensoundroom.registry.hub`, which is ended on cancel. huggingface_hub goes on from the
unfinished files the next time. The token goes to the child in its environment alone: never on the
command line, never in a row or a message.
"""

from __future__ import annotations

import asyncio
import os
import sys
from collections.abc import Awaitable, Callable
from pathlib import Path

from pydantic import SecretStr

from .catalogue import Part

TICK_S = 2.0
_STOP_S = 10.0
CHILD = (sys.executable, "-m", "opensoundroom.registry.hub")

# Called about every TICK_S with the download running; false ends it.
Tick = Callable[[], Awaitable[bool]]


class FetchError(Exception):
    """The download did not finish; the child's log says why."""


class HubFetcher:
    """Downloads a part from Hugging Face at its pinned commit."""

    def __init__(
        self,
        models_dir: Path,
        token: SecretStr | None,
        *,
        command: tuple[str, ...] = CHILD,
        tick_s: float = TICK_S,
    ) -> None:
        self.models_dir = models_dir
        self.token = token
        self.command = command
        self.tick_s = tick_s

    def _environment(self) -> dict[str, str]:
        env = {name: value for name, value in os.environ.items() if name != "HF_TOKEN"}
        env.pop("OPENSOUNDROOM_HF_TOKEN", None)
        # The library's own cache; the container's home folder is read-only.
        env["HF_HOME"] = str(self.models_dir / ".hf")
        if self.token and self.token.get_secret_value():
            env["HF_TOKEN"] = self.token.get_secret_value()
        return env

    async def fetch(self, part: Part, directory: Path, tick: Tick) -> bool:
        """True when the files are there, false when `tick` ended it."""
        child = await asyncio.create_subprocess_exec(
            *self.command,
            part.repo,
            part.revision,
            str(directory),
            *(file.path for file in part.files),
            env=self._environment(),
        )
        try:
            while True:
                try:
                    code = await asyncio.wait_for(child.wait(), self.tick_s)
                    break
                except TimeoutError:
                    if not await tick():
                        return False
        finally:
            if child.returncode is None:
                child.terminate()
                try:
                    await asyncio.wait_for(child.wait(), _STOP_S)
                except TimeoutError:
                    child.kill()
                    await child.wait()
        if code != 0:
            raise FetchError
        return True
