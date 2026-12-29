"""The suite's gpu-lease tool (``open-suite/tools/gpu-lease``), mounted by compose/gpu-lease.yaml.

Its README says how a worker uses it: acquire before loading, renew every third of the time to live,
release on unload, and leave a card that another holder reserved.
"""

from __future__ import annotations

import importlib.util
import logging
from collections.abc import Sequence
from pathlib import Path
from types import ModuleType

from ..schemas.status import FeedPool
from ..workers.engine import NoCard
from .cards import TTL_S, Lease, LeaseLost

log = logging.getLogger(__name__)


def load_tool(folder: Path) -> ModuleType:
    """``gpu_lease.py`` of the mounted folder. A missing tool stops the worker: a lock of our own
    beside the other apps' leases would put two models on one card."""
    path = folder / "gpu_lease.py"
    spec = importlib.util.spec_from_file_location("gpu_lease", path)
    if spec is None or spec.loader is None or not path.is_file():
        raise ImportError(f"no gpu-lease tool at {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SuiteCards:
    def __init__(self, holder: str, gpus: Sequence[int], folder: Path) -> None:
        self._tool = load_tool(folder)
        self._holder = holder
        self._gpus = list(gpus) or None

    def acquire(self, mib: int) -> Lease:
        try:
            got = self._tool.acquire(self._holder, mib, self._gpus, TTL_S)
        except self._tool.NoRoom:
            raise NoCard(f"no card has {mib} MiB free") from None
        except self._tool.Reserved:
            raise NoCard("another app has reserved the card") from None
        except self._tool.LeaseError as error:
            log.error("gpu-lease: %s", error)
            raise NoCard("the lease tool failed") from None
        return Lease(got["gpu"], got["uuid"], got["lease_id"])

    def renew(self, lease: Lease, *, loaded: bool) -> None:
        try:
            self._tool.renew(lease.handle, loaded=loaded)
        except (self._tool.Reserved, self._tool.NotHeld):
            raise LeaseLost from None
        except self._tool.LeaseError as error:
            log.warning("gpu-lease: %s", error)

    def release(self, lease: Lease) -> None:
        try:
            self._tool.release(lease.handle)
        except self._tool.LeaseError as error:
            log.warning("gpu-lease: %s", error)

    def release_left_over(self) -> None:
        try:
            self._tool.release(holder=self._holder)
        except self._tool.LeaseError as error:
            log.warning("gpu-lease: %s", error)

    def pools(self) -> Sequence[FeedPool]:
        try:
            status = self._tool.status()
        except self._tool.LeaseError as error:
            log.warning("gpu-lease: %s", error)
            return []
        return [
            FeedPool(
                name=gpu["name"],
                gpu=gpu["gpu"],
                limit_mb=gpu["total_mib"],
                used_mb=None if gpu["free_mib"] is None else gpu["total_mib"] - gpu["free_mib"],
            )
            for gpu in status["gpus"]
            if self._gpus is None or gpu["gpu"] in self._gpus
        ]
