"""What an engine needs from a card sharer. ``choose.py`` picks the one of this install."""

from __future__ import annotations

import threading
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from ..schemas.status import FeedPool

# Seconds a lease lasts without a renewal: a worker that died frees its card after this.
TTL_S = 120.0


class LeaseLost(Exception):
    """The card is wanted by another holder, or the lease is gone: stop using it."""


@dataclass
class Lease:
    """One card held. ``lost`` is set when it has to be given back."""

    gpu: int
    uuid: str
    handle: Any
    lost: threading.Event = field(default_factory=threading.Event)


class Cards(Protocol):
    """Every method is short and safe to call from any thread."""

    def acquire(self, mib: int) -> Lease:
        """A card with ``mib`` free, or :class:`~opensoundroom.workers.engine.NoCard`."""

    def renew(self, lease: Lease, *, loaded: bool) -> None:
        """Keep the lease; ``loaded`` says that the model is in memory. Raises LeaseLost."""

    def release(self, lease: Lease) -> None:
        """Give the card back; a lease that is already gone is not an error."""

    def release_left_over(self) -> None:
        """Give back what an earlier run of this worker never released."""

    def pools(self) -> Sequence[FeedPool]:
        """The cards this worker may use, for the status feed."""
