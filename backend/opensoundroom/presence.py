"""What each worker says about itself in Redis: that it runs, and what its model is doing.

A worker writes its queue's key again and again; the key expires, so a worker that died is soon
nobody. Provenance: the idea of OpenSpeakers' backend/app/gpu/state.py (commit 701c710).
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Literal, get_args

from pydantic import BaseModel, Field, ValidationError
from redis import Redis
from redis.asyncio import Redis as AsyncRedis
from redis.exceptions import RedisError

from .queue import QueueName
from .schemas.status import FeedPool

log = logging.getLogger(__name__)

PREFIX = "opensoundroom:worker:"
EVERY_S = 10
EXPIRES_S = 30


class WorkerState(BaseModel):
    """One worker. The defaults are a worker without a model in memory."""

    model: str | None = Field(default=None, description="The model that is loaded or loading")
    state: Literal["stopped", "loading", "ready", "unloading"] = "stopped"
    gpu: int | None = None
    since: int | None = None
    busy: bool = False
    # Load times that were measured, by model.
    load_s: dict[str, float] = Field(default_factory=dict)
    cards: list[FeedPool] = Field(default_factory=list)


def publish(redis: Redis, queue: QueueName, state: WorkerState) -> None:
    """Say it once more. A failure is logged: the next one follows in seconds."""
    try:
        redis.set(PREFIX + queue, state.model_dump_json(), ex=EXPIRES_S)
    except RedisError as error:
        log.warning("cannot say that the worker runs: %s", type(error).__name__)


async def read(redis: AsyncRedis) -> Mapping[QueueName, WorkerState]:
    """The workers that run. Without Redis nobody is known to run."""
    queues: tuple[QueueName, ...] = get_args(QueueName)
    try:
        values = await redis.mget([PREFIX + queue for queue in queues])
    except RedisError as error:
        log.warning("cannot read which workers run: %s", type(error).__name__)
        return {}
    found: dict[QueueName, WorkerState] = {}
    for queue, value in zip(queues, values, strict=True):
        if value is None:
            continue
        try:
            found[queue] = WorkerState.model_validate_json(value)
        except ValidationError:
            log.warning("the state of the %s worker is not readable", queue)
    return found
