"""SQL for the accepted licence texts."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Select, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import LicenceAcceptanceRow as Row


def accepted_statement(model: str, text_sha256: bytes) -> Select[datetime]:
    """uq_licence_acceptances_model_text_sha256."""
    return select(Row.accepted_at).where(Row.model == model, Row.text_sha256 == text_sha256)


async def accepted_at(session: AsyncSession, model: str, text_sha256: bytes) -> datetime | None:
    """When this very text was accepted for a model."""
    return (await session.execute(accepted_statement(model, text_sha256))).scalar_one_or_none()


async def accept(session: AsyncSession, model: str, revision: str, text_sha256: bytes) -> None:
    """Record an acceptance; the first one of a text stays as it is."""
    await session.execute(
        insert(Row)
        .values(model=model, revision=revision, text_sha256=text_sha256)
        .on_conflict_do_nothing(index_elements=[Row.model, Row.text_sha256])
    )
