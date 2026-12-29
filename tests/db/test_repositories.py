"""The repositories on PostgreSQL: what SQLite cannot show, two sessions at once (the db tier)."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import AsyncIterator, Iterator
from datetime import UTC, datetime, timedelta

import pytest
from pg_database import migrated_database
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from opensoundroom.db.models import DownloadRow, JobRow, SettingRow
from opensoundroom.repositories import downloads, jobs, licences, outputs, results, settings
from opensoundroom.repositories.jobs import End, NewJob

pytestmark = pytest.mark.db

Sessions = async_sessionmaker[AsyncSession]
LICENCE = {"id": "CC0-1.0", "url": "https://example.test", "home_use_only": False}


@pytest.fixture(scope="module")
def url() -> Iterator[str]:
    with migrated_database() as made:
        yield made


@pytest.fixture
async def sessions(url: str) -> AsyncIterator[Sessions]:
    engine = create_async_engine(url, poolclass=NullPool)
    made = async_sessionmaker(engine, expire_on_commit=False)
    async with made.begin() as session:
        for table in (JobRow, DownloadRow, SettingRow):
            await session.execute(delete(table))
    yield made
    await engine.dispose()


def new_job(key: str | None = None) -> NewJob:
    return NewJob("music", "gpu.music", {"prompt": "x"}, None, "Waiting", key, b"x" * 32)


async def stored(sessions: Sessions, key: str | None = None) -> uuid.UUID:
    async with sessions.begin() as session:
        made = await jobs.add(session, new_job(key))
    assert made is not None
    return made


async def test_two_requests_at_once_with_one_key_make_one_job(sessions: Sessions) -> None:
    async with sessions() as one, sessions() as two:
        first = await jobs.add(one, new_job("same"))
        # The second insert waits for the first transaction.
        second = asyncio.create_task(jobs.add(two, new_job("same")))
        await asyncio.sleep(0.2)
        assert not second.done()
        await one.commit()
        assert await second is None
        known = await jobs.by_key(two, "same")

    assert known is not None
    assert (known.public_id, known.status, known.request_sha256) == (first, "queued", b"x" * 32)


async def test_the_bound_of_the_queue_holds_for_requests_at_once(sessions: Sessions) -> None:
    async def submit() -> bool:
        async with sessions.begin() as session:
            await jobs.lock_submissions(session, "music")
            if await jobs.waiting(session, "music") >= 3:
                return False
            await jobs.add(session, new_job())
            return True

    async with asyncio.TaskGroup() as group:
        asked = [group.create_task(submit()) for _ in range(8)]

    assert sum(task.result() for task in asked) == 3


async def test_two_workers_never_take_the_same_job(sessions: Sessions) -> None:
    first, second = await stored(sessions), await stored(sessions)
    async with sessions() as one, sessions() as two, sessions() as three:
        taken = [await jobs.claim(session, "gpu.music") for session in (one, two, three)]
        await one.commit()
        await two.commit()

    assert [job.public_id if job else None for job in taken] == [first, second, None]


async def test_a_cancel_and_a_claim_do_not_both_win(sessions: Sessions) -> None:
    public_id = await stored(sessions)
    async with sessions() as person, sessions() as worker:
        await jobs.cancel(person, public_id)
        # The row is locked: the worker passes it over instead of waiting.
        assert await jobs.claim(worker, "gpu.music") is None
        await person.commit()
        assert await jobs.claim(worker, "gpu.music") is None
        assert await jobs.status(worker, public_id) == "cancelled"


async def test_a_job_from_claim_to_its_files(sessions: Sessions) -> None:
    public_id = await stored(sessions)
    output_id = uuid.uuid4()
    async with sessions.begin() as session:
        job = await jobs.claim(session, "gpu.music")
        assert job is not None
        assert await jobs.beat(session, job.id, 1, 0.5, "Making it") == "running"
        assert await jobs.beat(session, job.id, 2, 0.9, "Not mine") is None
        assert await jobs.finish(session, job.id, 1, End("succeeded", "1 file")) == "succeeded"
        item = {
            "source": "openverse",
            "item_id": "7",
            "title": "Rain",
            "creator": None,
            "page_url": "https://example.test/7",
            "licence": LICENCE,
            "attribution": "Rain, CC0",
            "preview": False,
            "bpm": None,
        }
        new = results.NewOutput(output_id, b"s" * 32, "audio/flac", 9, {}, library_item=item)
        await results.add(session, job.id, new)

    async with sessions.begin() as session:
        row = await jobs.one(session, public_id)
        assert row is not None
        assert (row.progress, row.outputs[0].origin) == (1, None)
        assert row.outputs[0].library_item is not None
        assert row.outputs[0].library_item.licence == LICENCE
        assert await outputs.used(session) == (1, 9)
        assert await jobs.remove(session, row.id)
        assert await outputs.media_type(session, output_id) is None


async def test_the_sweep_takes_a_job_back_once_and_then_ends_it(sessions: Sessions) -> None:
    public_id = await stored(sessions)
    later = datetime.now(UTC) + timedelta(minutes=5)
    states = []
    for _ in range(2):
        async with sessions.begin() as session:
            assert await jobs.claim(session, "gpu.music") is not None
        async with sessions.begin() as session:
            assert await jobs.give_up(session, later - timedelta(minutes=10), 2) == 0
            assert await jobs.give_up(session, later, 2) == 1
            states.append(await jobs.status(session, public_id))

    assert states == ["queued", "failed"]


async def test_a_model_has_one_download_at_a_time(sessions: Sessions) -> None:
    async with sessions() as one, sessions() as two:
        assert await downloads.add(one, "one", 100)
        # The second insert waits for the first transaction.
        second = asyncio.create_task(downloads.add(two, "one", 100))
        await asyncio.sleep(0.2)
        assert not second.done()
        await one.commit()
        assert await second is False
    async with sessions.begin() as session:
        assert await downloads.advance(session, "one", "running", 40)
        assert await downloads.open_models(session) == ["one"]
        await downloads.cancel(session, "one")
        assert not await downloads.advance(session, "one", "running", 60)
        cancelled = await downloads.latest(session, "one")
        assert cancelled is not None
        assert (cancelled.state, cancelled.bytes_done) == ("cancelled", 40)
        assert await downloads.add(session, "one", 100)
        assert await downloads.advance(session, "one", "failed", 50, "no space")
    async with sessions() as session:
        latest = await downloads.latest(session, "one")
        assert latest is not None
        assert (latest.state, latest.error) == ("failed", "no space")
        assert await downloads.latest(session, "two") is None


async def test_a_download_that_stands_still_is_taken_once(sessions: Sessions) -> None:
    async with sessions.begin() as session:
        assert await downloads.add(session, "one", 100)
        assert await downloads.advance(session, "one", "running", 40)
    async with sessions.begin() as session:
        moving = await downloads.take_still(session, datetime.now(UTC) - timedelta(minutes=10))
        still = await downloads.take_still(session, datetime.now(UTC) + timedelta(minutes=10))
    async with sessions.begin() as session:
        again = await downloads.take_still(session, datetime.now(UTC) - timedelta(minutes=10))

    assert (moving, still, again) == ([], ["one"], [])


async def test_a_licence_text_is_accepted_once(sessions: Sessions) -> None:
    async with sessions.begin() as session:
        await licences.accept(session, "one", "r1", b"t" * 32)
    async with sessions.begin() as session:
        first = await licences.accepted_at(session, "one", b"t" * 32)
        await licences.accept(session, "one", "r2", b"t" * 32)
        again = await licences.accepted_at(session, "one", b"t" * 32)
        other = await licences.accepted_at(session, "one", b"u" * 32)

    assert first is not None
    assert (again, other) == (first, None)


async def test_a_setting_is_written_over(sessions: Sessions) -> None:
    for value in (True, None, {"a": 1}):
        async with sessions.begin() as session:
            await settings.write(session, {"one": value, "two": "kept"})
    async with sessions() as session:
        assert await settings.read(session) == {"one": {"a": 1}, "two": "kept"}
