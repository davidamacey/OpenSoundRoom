"""What one API process holds: the database pool, Redis and the queue.

Provenance: adapted from OpenPapers' backend/openpapers/resources.py (commit 18bf766).
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from .db.session import create_engine, session_factory
from .errors import SoundError, not_ready
from .queue import CeleryQueue, WorkQueue
from .repositories import health
from .settings import Settings

log = logging.getLogger(__name__)

REDIS_TIMEOUT_S = 2.0
_READY_TIMEOUT_S = 3.0


@dataclass
class Resources:
    """Shared clients. Nothing connects until first use.

    ``sessions()`` opens one database session; a service opens it for its own work and closes it
    before it waits for anything slow.
    """

    settings: Settings
    sessions: Callable[[], AbstractAsyncContextManager[AsyncSession]]
    redis: Redis
    queue: WorkQueue

    async def check_ready(self) -> None:
        """503 until the database, Redis and the folder of the outputs answer."""
        try:
            async with asyncio.timeout(_READY_TIMEOUT_S):
                async with self.sessions() as session:
                    await health.ping(session)
                await self.redis.get("opensoundroom:ready")
                if not await asyncio.to_thread(self.settings.output_dir.is_dir):
                    raise not_ready()
        except (OSError, TimeoutError, RedisError, SQLAlchemyError, SoundError) as error:
            log.warning("not ready: %s", type(error).__name__)
            raise not_ready() from None


@asynccontextmanager
async def build_resources(settings: Settings) -> AsyncIterator[Resources]:
    """Build the clients and close them at the end."""
    engine = create_engine(settings)
    redis = Redis.from_url(
        settings.redis_url,
        socket_connect_timeout=REDIS_TIMEOUT_S,
        socket_timeout=REDIS_TIMEOUT_S,
    )
    queue = CeleryQueue(settings)
    try:
        yield Resources(settings, session_factory(engine), redis, queue)
    finally:
        await asyncio.to_thread(queue.close)
        await redis.aclose()
        await engine.dispose()
