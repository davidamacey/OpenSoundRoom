"""The status feed a gateway merges with its own.

The shape is OpenSpeakers' ``/v1/status`` (backend/app/schemas/models.py, commit 701c710) with the
fields a sound model adds.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from .common import Licence
from .operations import Capability, Limits


class FeedModel(BaseModel):
    """One model."""

    id: str
    name: str
    kind: Literal["sound"] = "sound"
    state: Literal["stopped", "loading", "ready", "unloading"]
    gpu: int | None = Field(description="The card it is on; null while it is stopped")
    vram_mb: int
    expected_load_s: float | None = Field(description="Null until measured")
    since: int | None = Field(description="Epoch seconds of the last state change")
    busy: bool
    available: bool
    reason: str | None = Field(default=None, description="Why it is not available")
    source: Literal["opensoundroom"] = "opensoundroom"
    licence: Licence
    home_use_only: bool
    capabilities: list[Capability]
    limits: Limits
    best_for: str


class FeedPool(BaseModel):
    """One graphics card. Sizes are null when no worker has reported them."""

    name: str
    gpu: int
    limit_mb: int | None
    used_mb: int | None


class StatusFeed(BaseModel):
    """Every model of the registry."""

    updated_at: int
    pools: list[FeedPool]
    models: list[FeedModel]
