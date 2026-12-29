"""What the owner sets on the Settings page."""

from __future__ import annotations

from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, SecretStr

from .common import Given, Words, storable
from .library import LibrarySource


class LibrarySourceState(BaseModel):
    """One library. Its key can be set and never read back."""

    source: LibrarySource
    enabled: bool
    key_set: bool


class Preferences(BaseModel):
    """The present settings."""

    music_model: str | None = Field(description="Default model; null: the registry's")
    sound_effect_model: str | None = Field(description="Default model; null: the registry's")
    show_noncommercial: bool = Field(description="List library items under an NC licence")
    show_sharealike: bool = Field(description="List library items under an SA licence")
    sources: list[LibrarySourceState]


def _storable_key(value: SecretStr) -> SecretStr:
    storable(value.get_secret_value())
    return value


Key = Annotated[SecretStr, AfterValidator(_storable_key)]


class LibrarySourceChange(Given):
    """Change one library; a field left out stays as it is."""

    source: LibrarySource
    enabled: bool | None = None
    client_id: Words | None = Field(default=None, max_length=200)
    key: Key | None = Field(default=None, max_length=500, description="Empty removes the key")


class PreferencesChange(Given):
    """A field left out stays as it is."""

    music_model: str | None = None
    sound_effect_model: str | None = None
    show_noncommercial: bool | None = None
    show_sharealike: bool | None = None
    sources: list[LibrarySourceChange] = Field(default_factory=list, max_length=2)


class Storage(BaseModel):
    """The space the files use."""

    outputs: int = Field(description="How many files")
    outputs_bytes: int
    free_bytes: int
