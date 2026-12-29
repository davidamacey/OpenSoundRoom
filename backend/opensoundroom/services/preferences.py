"""What the owner set, and the space the files use."""

from __future__ import annotations

import asyncio
import shutil
from collections.abc import Mapping
from typing import Any, get_args

from sqlalchemy.ext.asyncio import AsyncSession

from ..errors import bad_params
from ..library.model import LibraryAccess
from ..repositories import outputs
from ..repositories import settings as rows
from ..resources import Resources
from ..schemas.library import LibrarySource
from ..schemas.operations import SoundOperation
from ..schemas.preferences import (
    LibrarySourceState,
    Preferences,
    PreferencesChange,
    Storage,
)
from .models import ModelRegistry

# The setting that names the default model of each operation.
_MODEL_OF: dict[SoundOperation, str] = {
    "music": "music_model",
    "sound_effect": "sound_effect_model",
}


def _library(source: LibrarySource, field: str) -> str:
    """The stored name of a library's `enabled`, `client_id` or `key`. One row each, so that two
    changes at once do not undo each other."""
    return f"library.{source}.{field}"


async def preferred_models(session: AsyncSession) -> dict[SoundOperation, str | None]:
    """The owner's default model of each operation; nothing: the registry's."""
    stored = await rows.read(session)
    return {operation: stored.get(name) for operation, name in _MODEL_OF.items()}


async def library_access(session: AsyncSession, source: LibrarySource) -> LibraryAccess:
    """What the owner set for one library, its key included: never sent to a caller."""
    stored = await rows.read(session)
    return LibraryAccess(
        source,
        enabled=stored.get(_library(source, "enabled"), True),
        client_id=stored.get(_library(source, "client_id")) or None,
        key=stored.get(_library(source, "key")) or None,
        noncommercial=stored.get("show_noncommercial", False),
        sharealike=stored.get("show_sharealike", False),
    )


def _shown(stored: Mapping[str, Any]) -> Preferences:
    return Preferences(
        music_model=stored.get("music_model"),
        sound_effect_model=stored.get("sound_effect_model"),
        show_noncommercial=stored.get("show_noncommercial", False),
        show_sharealike=stored.get("show_sharealike", False),
        sources=[
            LibrarySourceState(
                source=source,
                enabled=stored.get(_library(source, "enabled"), True),
                key_set=bool(stored.get(_library(source, "key"))),
            )
            for source in get_args(LibrarySource)
        ],
    )


class PreferenceStore:
    """The settings service."""

    def __init__(self, resources: Resources, models: ModelRegistry) -> None:
        self.resources = resources
        self.models = models

    async def read(self) -> Preferences:
        """The present settings; keys are never among them."""
        async with self.resources.sessions() as session:
            return _shown(await rows.read(session))

    async def change(self, change: PreferencesChange) -> Preferences:
        """Change the fields that were sent."""
        values: dict[str, Any] = {}
        for operation, name in _MODEL_OF.items():
            if name in change.model_fields_set:
                values[name] = getattr(change, name)
                await self._check_model(operation, name, values[name])
        for name in ("show_noncommercial", "show_sharealike"):
            if getattr(change, name) is not None:
                values[name] = getattr(change, name)
        for wanted in change.sources:
            key = None if wanted.key is None else wanted.key.get_secret_value()
            sent = {"enabled": wanted.enabled, "client_id": wanted.client_id, "key": key}
            values |= {
                _library(wanted.source, field): value
                for field, value in sent.items()
                if value is not None
            }
        async with self.resources.sessions() as session:
            await rows.write(session, values)
            await session.commit()
            return _shown(await rows.read(session))

    async def _check_model(self, operation: SoundOperation, name: str, wanted: str | None) -> None:
        if wanted is None:
            return
        known = await self.models.cards()
        if not any(model.id == wanted and operation in model.operations for model in known):
            raise bad_params("No such model for this operation.", name)

    async def storage(self) -> Storage:
        """How much the files use."""
        async with self.resources.sessions() as session:
            count, size = await outputs.used(session)
        disk = await asyncio.to_thread(shutil.disk_usage, self.resources.settings.output_dir)
        return Storage(outputs=count, outputs_bytes=size, free_bytes=disk.free)
