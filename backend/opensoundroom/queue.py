"""Handing work to the workers. A message only wakes a queue: the jobs are rows in PostgreSQL, and
the worker takes the oldest one that waits. So a lost message loses nothing, and a second one does
nothing.

Tasks are named by string: the API imports no worker code.

Provenance: the client is OpenPapers' backend/openpapers/queue.py (commit 18bf766).
"""

from __future__ import annotations

import asyncio
from typing import Literal, Protocol

from celery import Celery

from .settings import Settings

# One queue per worker image, and `io` for the work that needs no card.
QueueName = Literal["gpu.music", "gpu.effects", "gpu.stable", "io"]

RUN_TASK = "opensoundroom.run_waiting"
DOWNLOAD_TASK = "opensoundroom.download"
DOWNLOAD_QUEUE = "download"
# The sweep wakes a queue again and again: an old message is dropped.
WAKE_EXPIRES_S = 60

_TIMEOUT_S = 2.0
_RETRY_POLICY = {"max_retries": 2, "interval_start": 0.1, "interval_step": 0.2, "interval_max": 0.5}


class QueueUnavailable(Exception):
    """The broker did not take the message."""


class WorkQueue(Protocol):
    """Where the API leaves word that there is work."""

    async def wake(self, queue: QueueName) -> None:
        """Have the worker of this queue look for a job."""

    async def send_download(self, model_id: str) -> None:
        """Have the downloader fetch a model."""


class CeleryQueue:
    """:class:`WorkQueue` on the Celery broker."""

    def __init__(self, settings: Settings) -> None:
        self._app = Celery(broker=settings.redis_url)
        self._app.conf.update(
            broker_connection_timeout=_TIMEOUT_S,
            broker_transport_options={
                "socket_timeout": _TIMEOUT_S,
                "socket_connect_timeout": _TIMEOUT_S,
            },
        )

    async def _send(self, task: str, argument: str, queue: str, expires: int | None) -> None:
        """Publish off the event loop; the client library blocks."""
        try:
            await asyncio.to_thread(
                self._app.send_task,
                task,
                args=[argument],
                queue=queue,
                expires=expires,
                ignore_result=True,
                retry=True,
                retry_policy=_RETRY_POLICY,
            )
        except Exception as error:
            raise QueueUnavailable(type(error).__name__) from error

    async def wake(self, queue: QueueName) -> None:
        """Have the worker of this queue look for a job."""
        await self._send(RUN_TASK, queue, queue, WAKE_EXPIRES_S)

    async def send_download(self, model_id: str) -> None:
        """Have the downloader fetch a model, however long it takes to get to it."""
        await self._send(DOWNLOAD_TASK, model_id, DOWNLOAD_QUEUE, None)

    def close(self) -> None:
        """Release the broker connections."""
        self._app.close()
