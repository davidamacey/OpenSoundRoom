"""One lock per card in Redis: the lease of an install without the suite's gpu-lease tool.

It keeps this app's own workers off one another's card, not other apps': the free memory that
``nvidia-smi`` reports is all it knows about them.

Provenance: the pattern of OpenSpeakers' backend/app/gpu/lease.py, redis-py's Lock
(https://redis.io/docs/latest/develop/clients/patterns/distributed-locks/).
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence

from redis import Redis
from redis.exceptions import LockError, RedisError

from ..schemas.status import FeedPool
from ..workers.engine import NoCard
from . import smi
from .cards import TTL_S, Lease, LeaseLost

log = logging.getLogger(__name__)

PREFIX = "opensoundroom:gpu-lease:"


class RedisCards:
    def __init__(
        self,
        redis: Redis,
        gpus: Sequence[int] = (),
        query: Callable[[], list[smi.Card]] = smi.query,
    ) -> None:
        self._redis = redis
        self._gpus = set(gpus)
        self._query = query

    def _visible(self) -> list[smi.Card]:
        try:
            cards = self._query()
        except smi.Unreadable as error:
            log.warning("nvidia-smi failed: %s", error)
            raise NoCard("the graphics driver does not answer") from None
        return [card for card in cards if not self._gpus or card.index in self._gpus]

    def acquire(self, mib: int) -> Lease:
        fitting = sorted(
            (card for card in self._visible() if card.free_mib >= mib),
            key=lambda card: -card.free_mib,
        )
        if not fitting:
            raise NoCard(f"no card has {mib} MiB free")
        for card in fitting:
            # thread_local=False: the thread that renews must see the token the job's thread took.
            lock = self._redis.lock(f"{PREFIX}{card.uuid}", timeout=TTL_S, thread_local=False)
            try:
                if lock.acquire(blocking=False):
                    return Lease(card.index, card.uuid, lock)
            except RedisError as error:
                log.warning("cannot lock a card: %s", type(error).__name__)
                raise NoCard("the cards cannot be locked: Redis does not answer") from None
        raise NoCard("another model of this app is using the card")

    def renew(self, lease: Lease, *, loaded: bool) -> None:
        try:
            lease.handle.reacquire()
        except LockError:
            raise LeaseLost from None
        except RedisError as error:
            # The lock stays for its time to live; the next renewal tries again.
            log.warning("cannot renew a card lock: %s", type(error).__name__)

    def release(self, lease: Lease) -> None:
        try:
            lease.handle.release()
        except RedisError as error:
            log.warning("cannot release a card lock: %s", type(error).__name__)

    def release_left_over(self) -> None:
        """Nothing to do: the lock of a worker that died expires by itself."""

    def pools(self) -> Sequence[FeedPool]:
        try:
            cards = self._visible()
        except NoCard:
            return []
        return [
            FeedPool(
                name=card.name,
                gpu=card.index,
                limit_mb=card.total_mib,
                used_mb=card.total_mib - card.free_mib,
            )
            for card in cards
        ]
