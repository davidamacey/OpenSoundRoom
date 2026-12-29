"""The tables. Integer identity keys inside; ``public_id`` is what leaves the backend.

The list is in docs/design/00_plan.md section 6. Every change here comes with a revision in
``backend/alembic/versions`` in the same commit. The naming convention names every constraint: wrap
an explicitly named one in ``op.f()``. Each index names the query it serves in ``0001_initial``.

Provenance: the convention is OpenPapers' backend/openpapers/db/models.py (commit 18bf766).
"""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, ClassVar, get_args

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Double,
    ForeignKey,
    Identity,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    SmallInteger,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from ..queue import QueueName
from ..schemas.drafts import DraftState
from ..schemas.jobs import JobStatus
from ..schemas.library import LibrarySource
from ..schemas.models import DownloadState
from ..schemas.operations import OperationId, SoundOperation

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """The parent of every table."""

    metadata: ClassVar[MetaData] = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map: ClassVar[dict[Any, Any]] = {
        str: Text,
        int: BigInteger,
        float: Double,
        bytes: LargeBinary,
        datetime: DateTime(timezone=True),
        dict[str, Any]: JSONB,
    }


def _key() -> Mapped[int]:
    return mapped_column(BigInteger, Identity(always=True), primary_key=True)


def _public_id() -> Mapped[uuid.UUID]:
    return mapped_column(server_default=func.uuidv7(), unique=True)


def _now() -> Mapped[datetime]:
    return mapped_column(server_default=func.now())


def _one_of(column: str, values: Any) -> CheckConstraint:
    """The column holds one of the words of a wire type."""
    listed = ", ".join(f"'{value}'" for value in get_args(values))
    return CheckConstraint(f"{column} IN ({listed})", name=column)


class JobRow(Base):
    """One job: what was asked, where it is and which worker holds it."""

    __tablename__ = "jobs"
    __table_args__ = (
        _one_of("operation", OperationId),
        _one_of("status", JobStatus),
        _one_of("queue", QueueName),
        Index(None, "created_at", "public_id"),
        Index(None, "status", "created_at", "public_id"),
        Index(None, "operation", "created_at", "public_id"),
        Index("ix_jobs_waiting", "queue", "id", postgresql_where=text("status = 'queued'")),
        Index(
            "ix_jobs_held",
            "heartbeat_at",
            postgresql_where=text("status IN ('running', 'cancelling')"),
        ),
    )

    id: Mapped[int] = _key()
    public_id: Mapped[uuid.UUID] = _public_id()
    operation: Mapped[str]
    queue: Mapped[str]
    status: Mapped[str] = mapped_column(server_default="queued")
    progress: Mapped[float] = mapped_column(server_default=text("0"))
    summary: Mapped[str]
    error: Mapped[str | None]
    params: Mapped[dict[str, Any]]
    # The model, its revision and its licence as the job was accepted; null for an import.
    model: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    idempotency_key: Mapped[str | None] = mapped_column(unique=True)
    # Of the whole request, to tell a repeated one from another one under the same key.
    request_sha256: Mapped[bytes]
    # How often a worker took it. A worker whose attempt is not the last one may not write.
    attempt: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    heartbeat_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = _now()
    finished_at: Mapped[datetime | None]

    outputs: Mapped[list[OutputRow]] = relationship(
        order_by="OutputRow.id", passive_deletes=True, lazy="raise"
    )


class DraftRow(Base):
    """A job that waits for a person's yes; then the job it became."""

    __tablename__ = "drafts"
    __table_args__ = (
        _one_of("operation", SoundOperation),
        _one_of("state", DraftState),
        Index(
            "ix_drafts_unapproved",
            "created_at",
            "public_id",
            postgresql_where=text("state <> 'approved'"),
        ),
    )

    id: Mapped[int] = _key()
    public_id: Mapped[uuid.UUID] = _public_id()
    operation: Mapped[str]
    params: Mapped[dict[str, Any]]
    source: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    state: Mapped[str] = mapped_column(server_default="draft")
    version: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    job_id: Mapped[int | None] = mapped_column(
        ForeignKey("jobs.id", ondelete="CASCADE"), unique=True
    )
    created_at: Mapped[datetime] = _now()
    updated_at: Mapped[datetime] = _now()

    job: Mapped[JobRow | None] = relationship(lazy="raise")


class OutputRow(Base):
    """One finished file. Its name on disk is the public id with the ending of its type."""

    __tablename__ = "outputs"
    __table_args__ = (Index(None, "job_id"), Index(None, "bytes"))

    id: Mapped[int] = _key()
    public_id: Mapped[uuid.UUID] = mapped_column(unique=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    sha256: Mapped[bytes]
    media_type: Mapped[str]
    bytes: Mapped[int]
    # Model, revision, licence and what was asked; null for an import, which has a library item.
    origin: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
    measured: Mapped[dict[str, Any]]

    library_item: Mapped[LibraryItemRow | None] = relationship(passive_deletes=True, lazy="raise")


class LibraryItemRow(Base):
    """Where an imported file comes from, and its credit and licence as they were that day."""

    __tablename__ = "library_items"
    __table_args__ = (_one_of("source", LibrarySource),)

    id: Mapped[int] = _key()
    output_id: Mapped[int] = mapped_column(
        ForeignKey("outputs.id", ondelete="CASCADE"), unique=True
    )
    source: Mapped[str]
    item_id: Mapped[str]
    title: Mapped[str]
    creator: Mapped[str | None]
    page_url: Mapped[str]
    licence: Mapped[dict[str, Any]]
    attribution: Mapped[str]
    preview: Mapped[bool]
    bpm: Mapped[float | None]


class LicenceAcceptanceRow(Base):
    """That this very licence text was accepted, and for which revision that was."""

    __tablename__ = "licence_acceptances"
    __table_args__ = (UniqueConstraint("model", "text_sha256"),)

    id: Mapped[int] = _key()
    model: Mapped[str]
    revision: Mapped[str]
    text_sha256: Mapped[bytes]
    accepted_at: Mapped[datetime] = _now()


class DownloadRow(Base):
    """One download of a model. A model has at most one that has not ended."""

    __tablename__ = "downloads"
    __table_args__ = (
        _one_of("state", DownloadState),
        Index(None, "model", "id"),
        Index(
            "uq_downloads_active",
            "model",
            unique=True,
            postgresql_where=text("state IN ('queued', 'running')"),
        ),
    )

    id: Mapped[int] = _key()
    model: Mapped[str]
    state: Mapped[str] = mapped_column(server_default="queued")
    bytes_done: Mapped[int] = mapped_column(server_default=text("0"))
    bytes_total: Mapped[int]
    error: Mapped[str | None]
    created_at: Mapped[datetime] = _now()
    updated_at: Mapped[datetime] = _now()


class SettingRow(Base):
    """One setting of the Settings page. The names are in ``services/preferences.py``."""

    __tablename__ = "settings"

    name: Mapped[str] = mapped_column(primary_key=True)
    value: Mapped[Any] = mapped_column(JSONB)
