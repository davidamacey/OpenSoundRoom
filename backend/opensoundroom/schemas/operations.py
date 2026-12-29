"""What the app can make, with which model, inside which limits."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

OperationId = Literal["music", "sound_effect", "library_import"]
SoundOperation = Literal["music", "sound_effect"]
# The words Hearth's registry uses.
Capability = Literal["music", "sound-effects", "vocals", "tempo"]
# Parameters a model may lack. Sending one to such a model is refused.
OptionalParam = Literal["bpm", "key", "lyrics", "seed"]


class Range(BaseModel):
    """Both ends are allowed."""

    min: int
    max: int


class Limits(BaseModel):
    """What one model accepts, from the registry."""

    min_seconds: float
    max_seconds: float
    max_count: int
    bpm: Range | None = Field(default=None, description="Null: the model takes no tempo")
    accepts: list[OptionalParam]


class OperationModel(BaseModel):
    """A model an operation can use."""

    id: str
    name: str
    default: bool
    ready: bool
    reason: str | None = Field(default=None, description="Why it is not ready")
    limits: Limits


class Operation(BaseModel):
    """One thing a job can do."""

    id: OperationId
    summary: str
    params: dict[str, Any] = Field(description="JSON Schema of `params`")
    ready: bool
    reason: str | None = Field(default=None, description="Why it is not ready")
    models: list[OperationModel] = Field(description="Empty for an operation without a model")


class Operations(BaseModel):
    """Everything a job can do."""

    operations: list[Operation]
