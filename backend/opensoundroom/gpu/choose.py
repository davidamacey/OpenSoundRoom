"""Which card sharer this install uses.

With the suite's gpu-lease tool mounted (``compose/gpu-lease.yaml`` sets ``GPU_LEASE_DIR``) the
leases are shared with every app that uses the tool. Without it, a Redis lock per card keeps this
app's own workers apart.
"""

from __future__ import annotations

import os
from pathlib import Path

from redis import Redis

from ..settings import Settings
from .cards import Cards
from .redis_lock import RedisCards
from .suite import SuiteCards

# Where compose/gpu-lease.yaml mounts the tool.
TOOL_DIR = Path("/opt/gpu-lease")


def from_settings(settings: Settings, holder: str) -> Cards:
    """The suite's tool when its state folder is given, else the Redis lock."""
    if os.environ.get("GPU_LEASE_DIR"):
        return SuiteCards(holder, settings.gpu_list, TOOL_DIR)
    return RedisCards(Redis.from_url(settings.redis_url, socket_timeout=5), settings.gpu_list)
