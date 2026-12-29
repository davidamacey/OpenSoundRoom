"""Drafts: a job that waits until a person on the app's page says yes.

The options are a job's own, checked the same way. A draft is a row of its own, so workers and the
job list never see an unapproved one.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from .common import Cursor, Given
from .jobs import HistoryJob, MusicParams, SoundEffectParams
from .operations import SoundOperation

DraftState = Literal["draft", "approved", "discarded"]


class DraftSource(Given):
    """Where a draft comes from."""

    app: str = Field(pattern=r"^[a-z][a-z0-9-]{0,39}$", description="For example `hearth`")
    chat_id: str | None = Field(
        default=None,
        pattern=r"^[A-Za-z0-9-]{1,64}$",
        description="The chat to link back to, below the address in the server's settings",
    )


class _DraftRequest(Given):
    source: DraftSource | None = None


class MusicDraftRequest(_DraftRequest):
    """Prepare music."""

    operation: Literal["music"]
    params: MusicParams


class SoundEffectDraftRequest(_DraftRequest):
    """Prepare a sound effect."""

    operation: Literal["sound_effect"]
    params: SoundEffectParams


DraftRequest = MusicDraftRequest | SoundEffectDraftRequest


class _Version(Given):
    version: int = Field(ge=1, description="The `version` of the copy this is based on")


class MusicDraftChange(_Version):
    """Replace the options of a music draft."""

    operation: Literal["music"]
    params: MusicParams


class SoundEffectDraftChange(_Version):
    """Replace the options of a sound effect draft."""

    operation: Literal["sound_effect"]
    params: SoundEffectParams


DraftChange = MusicDraftChange | SoundEffectDraftChange


class DraftApproval(_Version):
    """Approve exactly this version."""


class DraftLinks(BaseModel):
    """Paths below the app's own address."""

    ui: str = Field(description="The page to edit and approve it, and later to hear it")


class Draft(BaseModel):
    """A draft, and the job it became."""

    draft_id: UUID
    operation: SoundOperation
    params: MusicParams | SoundEffectParams = Field(description="Once approved: what was approved")
    state: DraftState
    version: int
    source: DraftSource | None
    chat_url: str | None = Field(description="Back to the chat it came from")
    links: DraftLinks
    job: HistoryJob | None = Field(description="Null until it is approved")
    created_at: datetime
    updated_at: datetime
    expires_at: datetime | None = Field(description="When an unapproved draft is removed")


class DraftPage(BaseModel):
    """The drafts that wait for a yes, newest first."""

    items: list[Draft]
    next_cursor: Cursor
