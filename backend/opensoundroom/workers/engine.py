"""What a worker expects of an engine: the part that makes or fetches the sound.

An engine module has a function ``engine()`` that builds it (``tasks.ENGINES`` names the modules).
The worker builds it once and keeps it, so an engine may keep its child process warm between jobs.
It never touches the database: it gets a :class:`Task`, writes files into ``task.folder``, says how
far it is through :class:`Control`, and returns the files or raises one of the errors below.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from ..library.model import LibraryAccess
from ..presence import WorkerState
from ..schemas.jobs import LibraryImportParams, LibraryOrigin, SoundEffectParams


class EngineError(Exception):
    """A job that did not work out. The text is shown to a person and holds no prompt."""


class NoCard(Exception):
    """No card is free, or the lease was taken back: the job waits. The text says why."""


class Stopped(Exception):
    """The engine stopped because ``control.stop`` was set."""


@dataclass(frozen=True)
class Task:
    """One job. ``params`` was checked against the model's limits."""

    params: SoundEffectParams | LibraryImportParams
    # An empty folder of its own, removed after the job.
    folder: Path
    model: str | None = None
    revision: str | None = None
    # What the owner set for the library of an import.
    library: LibraryAccess | None = None


@dataclass
class Control:
    """The line between an engine and the worker. An engine looks at ``stop`` at least once a
    second (``stop.wait(0.5)`` between two polls), ends its work and raises :class:`Stopped`."""

    stop: threading.Event = field(default_factory=threading.Event)
    progress: float = 0.0
    summary: str = "Starting"

    def report(self, progress: float, summary: str) -> None:
        """How far the job is, from 0 to 1, and one line without a word of the prompt."""
        self.progress = min(max(progress, 0.0), 1.0)
        self.summary = summary


@dataclass(frozen=True)
class Sound:
    """One file that an engine made (with its seed) or fetched (with its origin)."""

    path: Path
    seed: int | None = None
    library: LibraryOrigin | None = None


class Engine(Protocol):
    """One engine. ``run`` is called in a thread, one job at a time; ``state`` from another."""

    def run(self, task: Task, control: Control) -> list[Sound]:
        """Make the sounds of a job."""

    def state(self) -> WorkerState:
        """What the model is doing now; answers at once."""

    def close(self) -> None:
        """The worker stops: end every child process and give back the card."""
