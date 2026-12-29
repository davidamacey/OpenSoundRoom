"""SQL for the settings of the Settings page: a name and a JSON value per row."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from ..db.models import SettingRow


async def read(session: AsyncSession) -> dict[str, Any]:
    """Every setting that was ever changed: a dozen rows at most, so the whole table is read."""
    rows = await session.execute(select(SettingRow.name, SettingRow.value))
    return {name: value for name, value in rows}


async def write(session: AsyncSession, values: Mapping[str, Any]) -> None:
    """Set these, whether or not they were set before. pk_settings."""
    if not values:
        return
    made = insert(SettingRow).values([{"name": n, "value": v} for n, v in values.items()])
    await session.execute(
        made.on_conflict_do_update(
            index_elements=[SettingRow.name], set_={"value": made.excluded.value}
        )
    )
