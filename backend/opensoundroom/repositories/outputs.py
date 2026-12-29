"""SQL for the finished files."""

from __future__ import annotations

import uuid

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import OutputRow


def one_statement(public_id: uuid.UUID) -> Select[str]:
    """uq_outputs_public_id."""
    return select(OutputRow.media_type).where(OutputRow.public_id == public_id)


async def media_type(session: AsyncSession, public_id: uuid.UUID) -> str | None:
    """The type of a file, or nothing when there is no such file."""
    return (await session.execute(one_statement(public_id))).scalar_one_or_none()


def used_statement() -> Select[int, int]:
    """ix_outputs_bytes, without reading the table."""
    size = func.coalesce(func.sum(OutputRow.bytes), 0)
    return select(func.count(OutputRow.bytes), size)


async def used(session: AsyncSession) -> tuple[int, int]:
    """How many files there are, and their bytes."""
    count, size = (await session.execute(used_statement())).one()
    return count, int(size)
