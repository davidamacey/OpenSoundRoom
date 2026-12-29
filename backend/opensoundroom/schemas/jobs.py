"""Jobs and the files they make: the suite's job contract."""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .common import Cursor, Fraction, Given, Licence, Sha256, Words
from .library import LibraryKind, LibrarySource
from .operations import OperationId

MAX_WAIT_S = 120
MAX_SEED = 2**32 - 1

JobStatus = Literal["queued", "running", "cancelling", "succeeded", "failed", "cancelled"]
AudioFormat = Literal["flac", "wav"]
Bpm = Annotated[int, Field(ge=30, le=300)]
Loudness = Annotated[float, Field(ge=-30, le=-9)]
Manifest = Literal["opensuite.media-output/1"]


class SoundEffectParams(Given):
    """A sound described in words. The chosen model's own limits are narrower: see
    `/v1/operations`."""

    prompt: Words = Field(min_length=1, max_length=2000)
    seconds: float = Field(gt=0, le=600)
    model: str | None = Field(default=None, description="Default: the operation's default model")
    seed: int | None = Field(default=None, ge=0, le=MAX_SEED, description="Default: a random one")
    count: int = Field(default=1, ge=1, le=4, description="How many variants")
    format: AudioFormat = "flac"
    loudness_lufs: Loudness | None = Field(
        default=None, description="Integrated loudness, EBU R 128. Default: the server's"
    )


class MusicParams(SoundEffectParams):
    """A piece of music described in words."""

    bpm: Bpm | None = Field(default=None, description="The tempo to ask for")
    key: str | None = Field(
        default=None, pattern=r"^[A-G][#b]? (major|minor)$", description="For example `F# minor`"
    )
    lyrics: Words | None = Field(default=None, min_length=1, max_length=4000)
    instrumental: bool = Field(default=True, description="False is needed to send lyrics")

    @model_validator(mode="after")
    def _lyrics_are_sung(self) -> Self:
        if self.lyrics is not None and self.instrumental:
            raise ValueError("lyrics need instrumental set to false")
        return self


class LibraryImportParams(Given):
    """One item of a library search."""

    source: LibrarySource
    item_id: str = Field(min_length=1, max_length=200)
    kind: LibraryKind = Field(default="music", description="What it was searched as")


class _JobRequest(Given):
    wait_s: float = Field(
        default=0,
        ge=0,
        le=MAX_WAIT_S,
        description="Answer the finished job if it ends by then",
    )


class MusicRequest(_JobRequest):
    """Make music."""

    operation: Literal["music"]
    params: MusicParams


class SoundEffectRequest(_JobRequest):
    """Make a sound effect."""

    operation: Literal["sound_effect"]
    params: SoundEffectParams


class LibraryImportRequest(_JobRequest):
    """Fetch a library item with its credit."""

    operation: Literal["library_import"]
    params: LibraryImportParams


JobRequest = MusicRequest | SoundEffectRequest | LibraryImportRequest


class JobAccepted(BaseModel):
    """The job is stored and queued."""

    job_id: UUID
    status: JobStatus
    poll: str = Field(description="Path of the job")


class Asked(BaseModel):
    """What the model was asked for, which is not what it made: see `measured`."""

    seconds: float
    bpm: int | None = None
    key: str | None = None
    lyrics: str | None = None
    loudness_lufs: float | None = None


class GeneratedOrigin(BaseModel):
    """Made here by a model."""

    type: Literal["generated"] = "generated"
    model: str
    revision: str
    licence: Licence = Field(description="As it was when the file was made")
    prompt: str
    seed: int | None
    asked: Asked


class LibraryOrigin(BaseModel):
    """Imported from a library."""

    type: Literal["library"] = "library"
    source: LibrarySource
    item_id: str
    title: str
    creator: str | None
    page_url: str
    licence: Licence
    attribution: str = Field(description="The credit line, ready to use")
    preview: bool = Field(description="The source's preview, not its original file")
    bpm: float | None = Field(default=None, description="The tempo the source states")


class Measured(BaseModel):
    """Read from the finished file."""

    seconds: float
    sample_rate: int
    channels: int
    loudness_lufs: float | None = Field(description="Null for silence or a very short file")
    peak_dbtp: float | None = Field(description="Null for silence")


class Links(BaseModel):
    """Paths below the app's own address."""

    ui: str = Field(description="The page that shows the job")
    content: str = Field(description="The file")


class Output(BaseModel):
    """One finished file, described as the suite's manifest (opensuite.media-output/1) does."""

    model_config = ConfigDict(serialize_by_alias=True, validate_by_name=True)

    schema_: Manifest = Field(default="opensuite.media-output/1", alias="schema")
    kind: LibraryKind
    links: Links

    id: UUID
    asset: Sha256
    url: str
    media_type: Literal["audio/flac", "audio/wav", "audio/mpeg", "audio/ogg"]
    bytes: int
    origin: Annotated[GeneratedOrigin | LibraryOrigin, Field(discriminator="type")]
    measured: Measured


class Job(BaseModel):
    """A job as it is now."""

    job_id: UUID
    operation: OperationId
    status: JobStatus
    progress: Fraction
    summary: str = Field(description="One line: what it does, or why it waits")
    outputs: list[Output]
    error: str | None = None


class HistoryJob(Job):
    """A job as the page lists it, with what was asked."""

    created_at: datetime
    finished_at: datetime | None
    params: MusicParams | SoundEffectParams | LibraryImportParams


class JobPage(BaseModel):
    """Newest first."""

    items: list[HistoryJob]
    next_cursor: Cursor
