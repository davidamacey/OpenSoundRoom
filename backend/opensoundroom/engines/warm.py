"""The life of a model on a card, the same for every engine: take the lease, start the child, wait
until it is ready, make sounds, keep it warm, end it and give the lease back.

The child is only ever ended by the thread that runs a job, or, between jobs, by the keeper thread.
A cancel, a reserved card and an idle model all end it: none of the model servers can unload a
model or stop a job.
"""

from __future__ import annotations

import logging
import os
import secrets
import threading
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from ..gpu.cards import TTL_S, Cards, Lease, LeaseLost
from ..presence import WorkerState
from ..registry import files
from ..registry.catalogue import Catalogue, Model
from ..schemas.jobs import MAX_SEED, SoundEffectParams
from ..schemas.status import FeedPool
from ..workers.engine import Control, Engine, EngineError, NoCard, Sound, Task
from ..workers.engine import Stopped as StoppedByUser
from .process import ChildProcess

log = logging.getLogger(__name__)

CardState = Literal["stopped", "loading", "ready", "unloading"]
POOLS_EVERY_S = 5.0
# What a child is not given: our own settings (they name the database and the secrets).
_NOT_FOR_CHILD = ("OPENSOUNDROOM_", "PYTHONPATH", "VIRTUAL_ENV")


class JobFailed(EngineError):
    """The model could not make this one sound; the model itself is fine and stays loaded."""


@dataclass(frozen=True)
class Options:
    idle_s: float = 300.0
    start_s: float = 900.0
    ttl_s: float = TTL_S
    kill_grace_s: float = 2.0
    poll_s: float = 0.5


@dataclass(frozen=True)
class Host:
    """What every engine works with: the cards, the model store and the registry."""

    cards: Cards
    models_dir: Path
    catalogue: Catalogue


Check = Callable[[], None]


def child_env(lease: Lease, extra: dict[str, str]) -> dict[str, str]:
    """This process' environment without our settings, plus the card and ``extra``."""
    env = {name: value for name, value in os.environ.items() if not name.startswith(_NOT_FOR_CHILD)}
    env |= {"CUDA_VISIBLE_DEVICES": lease.uuid, "CUDA_DEVICE_ORDER": "PCI_BUS_ID"}
    return env | extra


def seeds(params: SoundEffectParams) -> list[int]:
    """One per variant, the asked one first, so every file says which seed made it."""
    first = params.seed if params.seed is not None else secrets.randbelow(MAX_SEED + 1)
    return [(first + number) % (MAX_SEED + 1) for number in range(params.count)]


class WarmEngine(Engine, ABC):
    """An engine whose child process is kept between jobs."""

    def __init__(self, host: Host, options: Options) -> None:
        self.cards = host.cards
        self.models_dir = host.models_dir
        self.catalogue = host.catalogue
        self.options = options
        self._child: ChildProcess | None = None
        self._lease: Lease | None = None
        self._model: str | None = None
        self._state: CardState = "stopped"
        self._since: int | None = None
        self._busy = False
        self._used = time.monotonic()
        self._renew_at = 0.0
        self._load_s: dict[str, float] = {}
        self._pools: tuple[float, list[FeedPool]] = (0.0, [])
        self._lock = threading.RLock()
        self._closing = threading.Event()
        self._keeper = threading.Thread(target=self._keep, name="gpu-keeper", daemon=True)
        self._keeper.start()

    @property
    def child_pid(self) -> int | None:
        child = self._child
        return child.pid if child else None

    # What an engine does itself.

    @abstractmethod
    def start(self, model: Model, lease: Lease) -> ChildProcess:
        """Start the child on the leased card."""

    @abstractmethod
    def wait_ready(self, child: ChildProcess, check: Check) -> None:
        """Return once the child can make sounds; call ``check`` again and again."""

    @abstractmethod
    def make(self, child: ChildProcess, task: Task, control: Control, check: Check) -> list[Sound]:
        """Make the sounds of a job; call ``check`` at least every second."""

    # The life of the child.

    def run(self, task: Task, control: Control) -> list[Sound]:
        model = self.catalogue.get(task.model or "")
        if model is None:
            raise EngineError("This model is not in the registry any more.")
        if not files.installed(self.models_dir, model):
            raise EngineError(f"{model.name} is not downloaded.")
        with self._lock:
            self._busy = True
        try:
            child = self._ensure(model, control)
            return self.make(child, task, control, self._checker(child, control))
        except JobFailed:
            raise
        except BaseException:
            self._unload()
            raise
        finally:
            with self._lock:
                self._busy = False
                self._used = time.monotonic()

    def _ensure(self, model: Model, control: Control) -> ChildProcess:
        child, lease = self._child, self._lease
        if (
            child
            and lease
            and child.alive()
            and not lease.lost.is_set()
            and self._model == model.id
        ):
            return child
        self._unload()
        control.report(0.02, "Loading the model (the first time can take several minutes)")
        self._lease = lease = self.cards.acquire(model.vram_mb)
        self._renew_at = time.monotonic() + self.options.ttl_s / 3
        self._model = model.id
        self._set("loading")
        started = time.monotonic()
        self._child = child = self.start(model, lease)
        self._wait_within_limit(child, control)
        self._load_s[model.id] = round(time.monotonic() - started, 1)
        self._set("ready")
        self._renew(lease)
        return child

    def _wait_within_limit(self, child: ChildProcess, control: Control) -> None:
        deadline = time.monotonic() + self.options.start_s
        check = self._checker(child, control)

        def within_limit() -> None:
            check()
            if time.monotonic() > deadline:
                raise EngineError("The model did not start in time.")

        try:
            self.wait_ready(child, within_limit)
        except EngineError:
            # No job was sent to this child, so its log holds no prompt.
            log.error("the model did not start; its last lines:\n%s", child.tail())
            raise

    def _checker(self, child: ChildProcess, control: Control) -> Check:
        lease = self._lease

        def check() -> None:
            if control.stop.is_set():
                raise StoppedByUser
            if lease is None or lease.lost.is_set():
                raise NoCard("another app needs the card")
            if not child.alive():
                raise EngineError(f"The model process ended (code {child.exit_code}).")

        return check

    def _set(self, state: CardState) -> None:
        self._state = state
        self._since = int(time.time())

    def _unload(self) -> None:
        with self._lock:
            child, lease = self._child, self._lease
            if child is None and lease is None:
                return
            self._set("unloading")
            if child is not None:
                child.kill(self.options.kill_grace_s)
            if lease is not None:
                self.cards.release(lease)
            self._child = self._lease = self._model = None
            self._set("stopped")

    def _renew(self, lease: Lease) -> None:
        try:
            self.cards.renew(lease, loaded=self._state == "ready")
        except LeaseLost:
            lease.lost.set()

    def _keep(self) -> None:
        """Renew the lease, and end a child that is idle, dead or has to leave the card."""
        while not self._closing.wait(self.options.poll_s):
            lease = self._lease
            if lease is not None and time.monotonic() >= self._renew_at:
                self._renew_at = time.monotonic() + self.options.ttl_s / 3
                self._renew(lease)
            with self._lock:
                child, lease = self._child, self._lease
                if self._busy or child is None or lease is None:
                    continue
                idle = time.monotonic() - self._used >= self.options.idle_s
                if idle or lease.lost.is_set() or not child.alive():
                    self._unload()

    # For the worker.

    def state(self) -> WorkerState:
        at, pools = self._pools
        if time.monotonic() - at > POOLS_EVERY_S:
            pools = list(self.cards.pools())
            self._pools = (time.monotonic(), pools)
        lease, state = self._lease, self._state
        return WorkerState(
            model=self._model,
            state=state,
            gpu=lease.gpu if lease else None,
            since=self._since,
            busy=self._busy,
            load_s=dict(self._load_s),
            cards=pools,
        )

    def close(self) -> None:
        self._closing.set()
        self._unload()
