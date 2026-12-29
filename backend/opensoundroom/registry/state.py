"""What the registry needs kept and queued, as interfaces.

`services/model_records.py` implements `ModelRecords` on the tables, and the app's queue
(`queue.py`) is the `DownloadQueue`.
"""

from __future__ import annotations

from datetime import datetime
from typing import Protocol

from ..schemas.models import Download, DownloadState


class ModelRecords(Protocol):
    """Acceptances and downloads. Every method is one short transaction."""

    async def accepted_at(self, model_id: str, text_sha256: str) -> datetime | None:
        """When this very text was accepted; null if never."""

    async def accept(self, model_id: str, revision: str, text_sha256: str) -> None:
        """Keep the acceptance; a second one of the same text keeps the first time."""

    async def latest_download(self, model_id: str) -> Download | None: ...

    async def open_download(self, model_id: str, bytes_total: int) -> Download | None:
        """A new queued download, or null when one is already queued or running (atomic)."""

    async def advance_download(
        self, model_id: str, state: DownloadState, bytes_done: int, error: str | None = None
    ) -> bool:
        """Change the open download; false when none is queued or running (it was cancelled)."""

    async def cancel_download(self, model_id: str) -> Download | None:
        """Mark the open download cancelled; the latest one either way, null when there is none."""


class DownloadQueue(Protocol):
    """Hands a download to the `downloader` worker."""

    async def send_download(self, model_id: str) -> None: ...
