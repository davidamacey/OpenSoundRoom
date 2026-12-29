"""Every query uses its index at 50,000 jobs (the db tier).

The statements are the repositories' own; EXPLAIN gets the SQL and parameters exactly as they
would be sent. Provenance: ``explain`` is OpenPapers' tests/db/test_query_plans_core.py (commit
18bf766).
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from pg_database import migrated_database
from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.pool import NullPool

from opensoundroom.repositories import downloads, drafts, jobs, licences, outputs
from opensoundroom.repositories.jobs import After

pytestmark = [pytest.mark.db, pytest.mark.timeout(600)]

JOBS = 50_000
NOBODY = uuid.UUID(int=0)
NOW = datetime.now(UTC)

# Many models in `downloads`: with a handful of them the planner rightly walks the primary key
# back to the newest match instead of using the model's index.
SEED = f"""
INSERT INTO jobs (operation, queue, status, summary, params, idempotency_key, request_sha256,
                  heartbeat_at, created_at)
SELECT CASE WHEN mod(n, 100) = 0 THEN 'library_import' WHEN mod(n, 2) = 0 THEN 'music'
            ELSE 'sound_effect' END,
       CASE WHEN mod(n, 2) = 0 THEN 'gpu.music' ELSE 'gpu.effects' END,
       CASE WHEN n > {JOBS} - 50 THEN 'queued' WHEN n > {JOBS} - 53 THEN 'running'
            WHEN mod(n, 500) = 0 THEN 'failed' ELSE 'succeeded' END,
       'x', jsonb_build_object('prompt', repeat('a word ', 40)), 'key-' || n,
       sha256(n::text::bytea), now(), now() - ({JOBS} - n) * interval '1 minute'
  FROM generate_series(1, {JOBS}) n;
INSERT INTO outputs (public_id, job_id, sha256, media_type, bytes, origin, measured)
SELECT uuidv7(), id, request_sha256, 'audio/flac', id, params, '{{"seconds": 30}}'::jsonb
  FROM jobs WHERE status = 'succeeded';
INSERT INTO downloads (model, state, bytes_total)
SELECT 'model-' || mod(n, 1000), 'done', 1 FROM generate_series(1, 5000) n;
INSERT INTO licence_acceptances (model, revision, text_sha256)
SELECT 'model-' || mod(n, 1000), 'r', sha256(n::text::bytea) FROM generate_series(1, 5000) n;
INSERT INTO drafts (operation, params, state, job_id, created_at)
SELECT 'music', params, 'approved', id, created_at FROM jobs WHERE mod(id, 5) = 0;
INSERT INTO drafts (operation, params, state, created_at)
SELECT 'music', '{{}}'::jsonb, CASE WHEN n <= 100 THEN 'draft' ELSE 'discarded' END,
       now() - n * interval '1 minute'
  FROM generate_series(1, 200) n;
"""


def vacuum_until_visible(connection: Any, table: str) -> None:
    """VACUUM ANALYZE until every page of ``table`` is marked visible to all.

    Only then may an index alone answer, and one VACUUM is not enough while autovacuum of the rows
    just inserted still holds an old snapshot (seen on a fresh database in CI).
    """
    for _ in range(60):
        connection.exec_driver_sql("VACUUM ANALYZE")
        pages, visible = connection.execute(
            text("SELECT relpages, relallvisible FROM pg_class WHERE oid = CAST(:t AS regclass)"),
            {"t": table},
        ).one()
        if visible >= pages:
            return
        time.sleep(0.5)
    pytest.fail(f"{table}: {visible} of {pages} pages are visible to all after 60 vacuums")


@pytest.fixture(scope="module")
def engine() -> Iterator[Engine]:
    with migrated_database() as url:
        made = create_engine(url, poolclass=NullPool)
        with made.begin() as connection:
            connection.exec_driver_sql(SEED)
        with made.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
            vacuum_until_visible(connection, "outputs")
        yield made
        made.dispose()


def explain(engine: Engine, statement: Any) -> list[dict[str, Any]]:
    """Every node of the statement's plan."""
    plans: list[Any] = []

    def capture(_c: Any, cursor: Any, sql: str, parameters: Any, _x: Any, _m: bool) -> None:
        cursor.execute("EXPLAIN (FORMAT JSON) " + sql, parameters)
        plans.append(cursor.fetchone()[0][0]["Plan"])

    with engine.connect() as connection:
        event.listen(connection, "before_cursor_execute", capture)
        connection.execute(statement)
        connection.rollback()

    nodes, waiting = [], [plans[0]]
    while waiting:
        node = waiting.pop()
        nodes.append(node)
        waiting.extend(node.get("Plans", ()))
    return nodes


PAGE = "ix_jobs_created_at_public_id"
BY_STATUS = "ix_jobs_status_created_at_public_id"
BY_OPERATION = "ix_jobs_operation_created_at_public_id"
MIDDLE = After(NOW - timedelta(minutes=JOBS // 2), NOBODY)


@pytest.mark.parametrize(
    ("statement", "indexes"),
    [
        (jobs.one_statement(NOBODY), {"uq_jobs_public_id"}),
        (jobs.status_statement(NOBODY), {"uq_jobs_public_id"}),
        (jobs.by_key_statement("key-7"), {"uq_jobs_idempotency_key"}),
        (jobs.cancel_statement(NOBODY), {"uq_jobs_public_id"}),
        (jobs.page_statement(None, 31, None, None), {PAGE}),
        (jobs.page_statement(MIDDLE, 31, None, None), {PAGE}),
        (jobs.page_statement(MIDDLE, 31, None, "failed"), {BY_STATUS}),
        (jobs.page_statement(MIDDLE, 31, "library_import", None), {BY_OPERATION}),
        (jobs.page_statement(MIDDLE, 31, "library_import", "failed"), {BY_STATUS, BY_OPERATION}),
        (jobs.waiting_statement("music"), {"ix_jobs_waiting", BY_STATUS}),
        (jobs.waiting_queues_statement(), {"ix_jobs_waiting", BY_STATUS}),
        (jobs.claim_statement("gpu.music"), {"ix_jobs_waiting"}),
        (jobs.give_up_statement(NOW, 2), {"ix_jobs_held"}),
        (jobs.ended_statement([NOBODY]), {"uq_jobs_public_id"}),
        (outputs.one_statement(NOBODY), {"uq_outputs_public_id"}),
        (outputs.used_statement(), {"ix_outputs_bytes"}),
        (downloads.latest_statement("model-1"), {"ix_downloads_model_id"}),
        (downloads.advance_statement("model-1", {"bytes_done": 5}), {"uq_downloads_active"}),
        (downloads.open_statement(), {"uq_downloads_active"}),
        (downloads.take_still_statement(NOW), {"uq_downloads_active"}),
        (
            licences.accepted_statement("model-1", b"x" * 32),
            {"uq_licence_acceptances_model_text_sha256"},
        ),
        (drafts.one_statement(NOBODY), {"uq_drafts_public_id"}),
        (drafts.open_count_statement(), {"ix_drafts_unapproved"}),
        (drafts.change_statement(NOBODY, 1, {}), {"uq_drafts_public_id"}),
        (drafts.approve_statement(NOBODY, 1, NOBODY), {"uq_drafts_public_id"}),
        (drafts.discard_statement(NOBODY), {"uq_drafts_public_id"}),
        (drafts.page_statement(None, 31), {"ix_drafts_unapproved"}),
        (drafts.page_statement(MIDDLE, 31), {"ix_drafts_unapproved"}),
        (drafts.purge_statement(NOW - timedelta(days=30)), {"ix_drafts_unapproved"}),
    ],
)
def test_a_query_is_served_by_its_index(engine: Engine, statement: Any, indexes: set[str]) -> None:
    nodes = explain(engine, statement)

    used = {node["Index Name"] for node in nodes if "Index Name" in node}
    assert used & indexes, f"none of {indexes} is used; indexes in the plan: {used}"
    assert not [n["Relation Name"] for n in nodes if n["Node Type"].endswith("Seq Scan")]


def test_a_page_reads_its_own_rows_only(engine: Engine) -> None:
    """The order comes from the index: nothing is sorted."""
    nodes = explain(engine, jobs.page_statement(MIDDLE, 31, None, None))

    assert "Sort" not in {node["Node Type"] for node in nodes}


def test_the_outputs_of_a_page_are_read_by_their_index(engine: Engine) -> None:
    """`selectinload` reads them with one statement for the page."""
    statement = text("SELECT * FROM outputs WHERE job_id IN (1, 2, 3, 4, 5)")

    assert "ix_outputs_job_id" in {node.get("Index Name") for node in explain(engine, statement)}
