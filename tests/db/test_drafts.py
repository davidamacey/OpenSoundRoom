"""Two approvals of one draft at once, on PostgreSQL (the db tier)."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any, cast

import pytest
from offline import FakeQueue
from pg_database import migrated_database
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from fake_api import FakeModels
from opensoundroom.db.models import DraftRow, JobRow
from opensoundroom.errors import SoundError
from opensoundroom.resources import Resources
from opensoundroom.schemas.drafts import MusicDraftRequest
from opensoundroom.services.drafts import Drafts
from opensoundroom.services.jobs import Jobs
from opensoundroom.settings import Settings

pytestmark = pytest.mark.db

Sessions = async_sessionmaker[AsyncSession]
REQUEST = MusicDraftRequest.model_validate(
    {"operation": "music", "params": {"prompt": "x", "seconds": 30}}
)


class Models(FakeModels):
    def queue_of(self, model_id: str) -> Any:
        return "gpu.music"


@pytest.fixture(scope="module")
def url() -> Iterator[str]:
    with migrated_database() as made:
        yield made


@pytest.fixture
async def sessions(url: str) -> AsyncIterator[Sessions]:
    engine = create_async_engine(url, poolclass=NullPool)
    made = async_sessionmaker(engine, expire_on_commit=False)
    async with made.begin() as session:
        for table in (DraftRow, JobRow):
            await session.execute(delete(table))
    yield made
    await engine.dispose()


async def test_two_approvals_at_once_make_one_job(sessions: Sessions, tmp_path: Path) -> None:
    queue = FakeQueue()
    settings = Settings(output_dir=tmp_path)
    resources = Resources(settings, sessions, cast("Any", None), queue)
    drafts = Drafts(resources, Jobs(resources, Models(resources)))
    draft = await drafts.create(REQUEST)

    both = await asyncio.gather(
        drafts.approve(draft.draft_id, 1), drafts.approve(draft.draft_id, 1)
    )

    async with sessions() as session:
        made = (await session.execute(select(func.count()).select_from(JobRow))).scalar_one()
    assert made == 1
    assert both[0].job is not None
    assert both[1].job is not None
    assert both[0].job.job_id == both[1].job.job_id
    assert queue.woken == ["gpu.music"]


async def test_an_approval_of_an_old_copy_stores_no_job(sessions: Sessions, tmp_path: Path) -> None:
    resources = Resources(Settings(output_dir=tmp_path), sessions, cast("Any", None), FakeQueue())
    drafts = Drafts(resources, Jobs(resources, Models(resources)))
    draft = await drafts.create(REQUEST)

    with pytest.raises(SoundError, match="changed"):
        await drafts.approve(draft.draft_id, 2)

    async with sessions() as session:
        assert (await session.execute(select(func.count()).select_from(JobRow))).scalar_one() == 0
