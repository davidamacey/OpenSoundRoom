"""SQL that stores what a job made."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import LibraryItemRow, OutputRow


@dataclass(frozen=True)
class NewOutput:
    """One finished file. Either ``origin`` or ``library_item`` says where it comes from."""

    public_id: uuid.UUID
    sha256: bytes
    media_type: str
    bytes: int
    measured: dict[str, Any]
    origin: dict[str, Any] | None = None
    library_item: dict[str, Any] | None = None


async def add(session: AsyncSession, job: int, new: NewOutput) -> None:
    """Store a file of a job, with the credit of an import in the same transaction."""
    made = await session.execute(
        insert(OutputRow)
        .values(
            public_id=new.public_id,
            job_id=job,
            sha256=new.sha256,
            media_type=new.media_type,
            bytes=new.bytes,
            origin=new.origin,
            measured=new.measured,
        )
        .returning(OutputRow.id)
    )
    if new.library_item is not None:
        await session.execute(
            insert(LibraryItemRow).values(output_id=made.scalar_one(), **new.library_item)
        )
