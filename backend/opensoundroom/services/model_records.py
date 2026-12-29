"""The registry's records in PostgreSQL: accepted licence texts and downloads."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractAsyncContextManager
from datetime import datetime
from typing import cast

from sqlalchemy.ext.asyncio import AsyncSession

from ..repositories import downloads, licences
from ..schemas.models import Download, DownloadState


class StoredRecords:
    """``registry.state.ModelRecords`` on the repositories. Each call is one transaction."""

    def __init__(self, sessions: Callable[[], AbstractAsyncContextManager[AsyncSession]]) -> None:
        self.sessions = sessions

    async def accepted_at(self, model_id: str, text_sha256: str) -> datetime | None:
        """When this very text was accepted."""
        async with self.sessions() as session:
            return await licences.accepted_at(session, model_id, bytes.fromhex(text_sha256))

    async def accept(self, model_id: str, revision: str, text_sha256: str) -> None:
        """Keep the acceptance."""
        async with self.sessions() as session:
            await licences.accept(session, model_id, revision, bytes.fromhex(text_sha256))
            await session.commit()

    async def latest_download(self, model_id: str) -> Download | None:
        """The newest download, open or ended."""
        async with self.sessions() as session:
            row = await downloads.latest(session, model_id)
        if row is None:
            return None
        return Download(
            state=cast("DownloadState", row.state),
            bytes_done=row.bytes_done,
            bytes_total=row.bytes_total,
            error=row.error,
        )

    async def open_download(self, model_id: str, bytes_total: int) -> Download | None:
        """A new queued download, unless one is open."""
        async with self.sessions() as session:
            made = await downloads.add(session, model_id, bytes_total)
            await session.commit()
        return Download(state="queued", bytes_done=0, bytes_total=bytes_total) if made else None

    async def advance_download(
        self, model_id: str, state: DownloadState, bytes_done: int, error: str | None = None
    ) -> bool:
        """Change the open download."""
        async with self.sessions() as session:
            changed = await downloads.advance(session, model_id, state, bytes_done, error)
            await session.commit()
        return changed

    async def cancel_download(self, model_id: str) -> Download | None:
        """End the open download; the downloader sees it at its next step."""
        async with self.sessions() as session:
            await downloads.cancel(session, model_id)
            await session.commit()
        return await self.latest_download(model_id)
