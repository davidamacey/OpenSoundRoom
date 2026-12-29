"""The first tables: jobs, outputs, library items, licence acceptances, downloads and settings.

Revision ID: 0001
Revises:
Create Date: 2026-12-26

The value lists are frozen here: a later change of the code does not change this revision.
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Children before their parents.
TABLES = (
    "settings",
    "downloads",
    "licence_acceptances",
    "library_items",
    "outputs",
    "jobs",
)


def _key(table: str) -> tuple[sa.Column[int], sa.PrimaryKeyConstraint]:
    return (
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
    )


def _text(name: str, *, nullable: bool = False, default: str | None = None) -> sa.Column[str]:
    return sa.Column(name, sa.Text, nullable=nullable, server_default=default)


def _json(name: str, *, nullable: bool = False) -> sa.Column[object]:
    return sa.Column(name, postgresql.JSONB, nullable=nullable)


def _time(name: str, *, nullable: bool = False) -> sa.Column[object]:
    default = None if nullable else sa.func.now()
    return sa.Column(name, sa.DateTime(timezone=True), nullable=nullable, server_default=default)


def _one_of(table: str, column: str, values: str) -> sa.CheckConstraint:
    return sa.CheckConstraint(f"{column} IN ({values})", name=op.f(f"ck_{table}_{column}"))


def _unique(table: str, *columns: str) -> sa.UniqueConstraint:
    return sa.UniqueConstraint(*columns, name=op.f(f"uq_{table}_{'_'.join(columns)}"))


def _parent(table: str, column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], [f"{target}.id"], name=op.f(f"fk_{table}_{column}_{target}"), ondelete="CASCADE"
    )


def upgrade() -> None:
    op.create_table(
        "jobs",
        *_key("jobs"),
        sa.Column("public_id", sa.Uuid, server_default=sa.text("uuidv7()"), nullable=False),
        _text("operation"),
        _text("queue"),
        _text("status", default="queued"),
        sa.Column("progress", sa.Double, server_default=sa.text("0"), nullable=False),
        _text("summary"),
        _text("error", nullable=True),
        _json("params"),
        _json("model", nullable=True),
        _text("idempotency_key", nullable=True),
        sa.Column("request_sha256", sa.LargeBinary, nullable=False),
        sa.Column("attempt", sa.SmallInteger, server_default=sa.text("0"), nullable=False),
        _time("heartbeat_at", nullable=True),
        _time("created_at"),
        _time("finished_at", nullable=True),
        # GET /v1/jobs/{id} and everything else that names a job.
        _unique("jobs", "public_id"),
        # One job per Idempotency-Key.
        _unique("jobs", "idempotency_key"),
        _one_of("jobs", "operation", "'music', 'sound_effect', 'library_import'"),
        _one_of(
            "jobs",
            "status",
            "'queued', 'running', 'cancelling', 'succeeded', 'failed', 'cancelled'",
        ),
        _one_of("jobs", "queue", "'gpu.music', 'gpu.effects', 'gpu.stable', 'io'"),
    )
    # The history, whole and by each of its filters; keyset (created_at, public_id).
    op.create_index(op.f("ix_jobs_created_at_public_id"), "jobs", ["created_at", "public_id"])
    op.create_index(
        op.f("ix_jobs_status_created_at_public_id"), "jobs", ["status", "created_at", "public_id"]
    )
    op.create_index(
        op.f("ix_jobs_operation_created_at_public_id"),
        "jobs",
        ["operation", "created_at", "public_id"],
    )
    # The oldest waiting job of a queue, the queues with one, and how many wait.
    op.create_index(
        op.f("ix_jobs_waiting"),
        "jobs",
        ["queue", "id"],
        postgresql_where=sa.text("status = 'queued'"),
    )
    # The jobs whose worker gave no sign of life.
    op.create_index(
        op.f("ix_jobs_held"),
        "jobs",
        ["heartbeat_at"],
        postgresql_where=sa.text("status IN ('running', 'cancelling')"),
    )

    op.create_table(
        "outputs",
        *_key("outputs"),
        sa.Column("public_id", sa.Uuid, nullable=False),
        sa.Column("job_id", sa.BigInteger, nullable=False),
        sa.Column("sha256", sa.LargeBinary, nullable=False),
        _text("media_type"),
        sa.Column("bytes", sa.BigInteger, nullable=False),
        _json("origin", nullable=True),
        _json("measured"),
        # GET /v1/outputs/{id}.
        _unique("outputs", "public_id"),
        _parent("outputs", "job_id", "jobs"),
    )
    # The outputs of a page of jobs, and the cascade.
    op.create_index(op.f("ix_outputs_job_id"), "outputs", ["job_id"])
    # How many files there are and their size (GET /api/storage), from the index alone.
    op.create_index(op.f("ix_outputs_bytes"), "outputs", ["bytes"])

    op.create_table(
        "library_items",
        *_key("library_items"),
        sa.Column("output_id", sa.BigInteger, nullable=False),
        _text("source"),
        _text("item_id"),
        _text("title"),
        _text("creator", nullable=True),
        _text("page_url"),
        _json("licence"),
        _text("attribution"),
        sa.Column("preview", sa.Boolean, nullable=False),
        sa.Column("bpm", sa.Double, nullable=True),
        # The item of an output, and the cascade.
        _unique("library_items", "output_id"),
        _parent("library_items", "output_id", "outputs"),
        _one_of("library_items", "source", "'openverse', 'freesound'"),
    )

    op.create_table(
        "licence_acceptances",
        *_key("licence_acceptances"),
        _text("model"),
        _text("revision"),
        sa.Column("text_sha256", sa.LargeBinary, nullable=False),
        _time("accepted_at"),
        # When a text was accepted; a second acceptance changes nothing.
        _unique("licence_acceptances", "model", "text_sha256"),
    )

    op.create_table(
        "downloads",
        *_key("downloads"),
        _text("model"),
        _text("state", default="queued"),
        sa.Column("bytes_done", sa.BigInteger, server_default=sa.text("0"), nullable=False),
        sa.Column("bytes_total", sa.BigInteger, nullable=False),
        _text("error", nullable=True),
        _time("created_at"),
        _time("updated_at"),
        _one_of("downloads", "state", "'queued', 'running', 'failed', 'cancelled', 'done'"),
    )
    # The latest download of a model.
    op.create_index(op.f("ix_downloads_model_id"), "downloads", ["model", "id"])
    # One download at a time for a model, the change of that one, and the open ones at a restart.
    op.create_index(
        op.f("uq_downloads_active"),
        "downloads",
        ["model"],
        unique=True,
        postgresql_where=sa.text("state IN ('queued', 'running')"),
    )

    op.create_table(
        "settings",
        _text("name"),
        _json("value"),
        sa.PrimaryKeyConstraint("name", name=op.f("pk_settings")),
    )


def downgrade() -> None:
    for table in TABLES:
        op.drop_table(table)
