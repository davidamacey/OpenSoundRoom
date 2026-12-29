"""The models: licence, acceptance, download and limits."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from .common import Given, Licence, Sha256
from .operations import Capability, Limits, SoundOperation

DownloadState = Literal["queued", "running", "failed", "cancelled", "done"]


class Download(BaseModel):
    """The latest download of a model."""

    state: DownloadState
    bytes_done: int
    bytes_total: int
    error: str | None = None


class ModelLicence(Licence):
    """The licence of a model and whether its present text was accepted."""

    text_sha256: Sha256
    accepted_at: datetime | None = Field(
        description="Null until this very text is accepted; a changed text asks again"
    )


class ModelInfo(BaseModel):
    """One model of the registry."""

    id: str
    name: str
    best_for: str
    operations: list[SoundOperation]
    default_for: list[SoundOperation]
    capabilities: list[Capability]
    limits: Limits
    revision: str
    bytes: int = Field(description="Size of the download")
    vram_mb: int
    gated: bool = Field(description="The publisher asks for an account that accepted its terms")
    licence: ModelLicence
    installed: bool = Field(description="Every file is there and its hash was checked")
    download: Download | None


class Models(BaseModel):
    """The registry, as this server has it."""

    models: list[ModelInfo]
    free_bytes: int = Field(description="Free space where the models are kept")


class LicenceText(BaseModel):
    """The text to read before accepting."""

    model: str
    licence: Licence
    text: str
    text_sha256: Sha256


class LicenceAcceptance(Given):
    """Accept exactly the text that was read."""

    text_sha256: Sha256
