"""Drafts: jobs that wait until a person approves them.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-27
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _time(name: str) -> sa.Column[object]:
    return sa.Column(name, sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())


def upgrade() -> None:
    op.create_table(
        "drafts",
        sa.Column("id", sa.BigInteger, sa.Identity(always=True), nullable=False),
        sa.Column("public_id", sa.Uuid, server_default=sa.text("uuidv7()"), nullable=False),
        sa.Column("operation", sa.Text, nullable=False),
        sa.Column("params", postgresql.JSONB, nullable=False),
        sa.Column("source", postgresql.JSONB, nullable=True),
        sa.Column("state", sa.Text, server_default="draft", nullable=False),
        sa.Column("version", sa.Integer, server_default=sa.text("1"), nullable=False),
        sa.Column("job_id", sa.BigInteger, nullable=True),
        _time("created_at"),
        _time("updated_at"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_drafts")),
        # Every route that names a draft.
        sa.UniqueConstraint("public_id", name=op.f("uq_drafts_public_id")),
        # One draft per job, and the cascade: a deleted job takes its draft and its words with it.
        sa.UniqueConstraint("job_id", name=op.f("uq_drafts_job_id")),
        sa.ForeignKeyConstraint(
            ["job_id"], ["jobs.id"], name=op.f("fk_drafts_job_id_jobs"), ondelete="CASCADE"
        ),
        sa.CheckConstraint(
            "operation IN ('music', 'sound_effect')", name=op.f("ck_drafts_operation")
        ),
        sa.CheckConstraint(
            "state IN ('draft', 'approved', 'discarded')", name=op.f("ck_drafts_state")
        ),
    )
    # The unapproved drafts: the ones that wait, as the page lists them and as their number is
    # bounded, and the ones old enough to remove.
    op.create_index(
        op.f("ix_drafts_unapproved"),
        "drafts",
        ["created_at", "public_id"],
        postgresql_where=sa.text("state <> 'approved'"),
    )


def downgrade() -> None:
    op.drop_table("drafts")
