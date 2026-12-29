"""SQL for the downloads of the models. A model has at most one that has not ended."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime
from typing import Any

from sqlalchemy import Executable, Select, func, literal_column, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import DownloadRow
from ..schemas.models import DownloadState

# Written out in the SQL and not bound: the planner matches it to uq_downloads_active.
_OPEN = DownloadRow.state.in_([literal_column("'queued'"), literal_column("'running'")])


def latest_statement(model: str) -> Select[DownloadRow]:
    """ix_downloads_model_id, read backwards."""
    return (
        select(DownloadRow)
        .where(DownloadRow.model == model)
        .order_by(DownloadRow.id.desc())
        .limit(1)
    )


async def latest(session: AsyncSession, model: str) -> DownloadRow | None:
    """The newest download of a model."""
    return (await session.execute(latest_statement(model))).scalar_one_or_none()


async def add(session: AsyncSession, model: str, bytes_total: int) -> bool:
    """Queue a download. False: one of this model has not ended (uq_downloads_active)."""
    made = await session.execute(
        insert(DownloadRow)
        .values(model=model, bytes_total=bytes_total)
        .on_conflict_do_nothing()
        .returning(DownloadRow.id)
    )
    return made.scalar_one_or_none() is not None


def advance_statement(model: str, values: dict[str, Any]) -> Executable:
    """uq_downloads_active."""
    return (
        update(DownloadRow)
        .where(DownloadRow.model == model, _OPEN)
        .values(**values, updated_at=func.now())
        .returning(DownloadRow.id)
    )


async def advance(
    session: AsyncSession,
    model: str,
    state: DownloadState,
    bytes_done: int,
    error: str | None = None,
) -> bool:
    """Change the open download. False: there is none, for example because it was cancelled."""
    values = {"state": state, "bytes_done": bytes_done, "error": error}
    changed = await session.execute(advance_statement(model, values))
    return changed.scalar_one_or_none() is not None


async def cancel(session: AsyncSession, model: str) -> None:
    """End the open download. How far it came stays."""
    await session.execute(advance_statement(model, {"state": "cancelled"}))


def open_statement() -> Select[str]:
    """uq_downloads_active, which holds only the open ones."""
    return select(DownloadRow.model).where(_OPEN).order_by(DownloadRow.model)


async def open_models(session: AsyncSession) -> Sequence[str]:
    """The models whose download has not ended."""
    return (await session.execute(open_statement())).scalars().all()


def take_still_statement(before: datetime) -> Executable:
    """uq_downloads_active."""
    return (
        update(DownloadRow)
        .where(_OPEN, DownloadRow.updated_at < before)
        .values(updated_at=func.now())
        .returning(DownloadRow.model)
    )


async def take_still(session: AsyncSession, before: datetime) -> Sequence[str]:
    """The models whose open download did not move since ``before``. They count as moved now, so the
    next look leaves them alone for as long."""
    return (await session.execute(take_still_statement(before))).scalars().all()
