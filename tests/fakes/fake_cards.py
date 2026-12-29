"""`gpu.cards.Cards` in memory: one card, which a test can take away."""

from __future__ import annotations

from opensoundroom.gpu.cards import Lease, LeaseLost
from opensoundroom.schemas.status import FeedPool
from opensoundroom.workers.engine import NoCard


class FakeCards:
    def __init__(self) -> None:
        self.full: str | None = None
        self.reserved = False
        self.held: list[Lease] = []
        self.asked: list[int] = []
        self.loaded: list[bool] = []

    def acquire(self, mib: int) -> Lease:
        self.asked.append(mib)
        if self.full is not None:
            raise NoCard(self.full)
        lease = Lease(gpu=2, uuid="GPU-fake", handle=len(self.asked))
        self.held.append(lease)
        return lease

    def renew(self, lease: Lease, *, loaded: bool) -> None:
        if self.reserved:
            raise LeaseLost
        self.loaded.append(loaded)

    def release(self, lease: Lease) -> None:
        self.held.remove(lease)

    def release_left_over(self) -> None:
        self.held.clear()

    def pools(self) -> list[FeedPool]:
        return [FeedPool(name="GPU 2 fake", gpu=2, limit_mb=48_000, used_mb=0)]
