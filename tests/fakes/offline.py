"""The real services without a server: an in-memory SQLite, a dict for Redis, a list for the queue.

The repositories' own statements run; only what SQLite lacks is replaced (column defaults that call
PostgreSQL functions, the advisory lock) or ignored (row locks). PostgreSQL itself is the db tier's.

Provenance: the shape of OpenPapers' tests/unit/api_harness.py (commit 18bf766).
"""

from __future__ import annotations

import asyncio
import contextlib
import threading
import uuid
from collections.abc import AsyncIterator, Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from fastapi import FastAPI
from sqlalchemy import Engine, Table, UniqueConstraint, create_engine, event, text
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from fake_api import FakeModels
from opensoundroom.api import deps
from opensoundroom.db.models import Base
from opensoundroom.main import create_app
from opensoundroom.presence import WorkerState
from opensoundroom.queue import QueueName, QueueUnavailable
from opensoundroom.resources import Resources
from opensoundroom.schemas.status import StatusFeed
from opensoundroom.services.drafts import Drafts
from opensoundroom.services.jobs import Jobs
from opensoundroom.services.models import ModelRegistry
from opensoundroom.services.preferences import PreferenceStore
from opensoundroom.settings import Settings
from opensoundroom.workers.engine import Control, Sound, Task
from opensoundroom.workers.runner import Worker
from tone import write_tone

TOKEN = "offline-token"
PAGE_TOKEN = "offline-page-token"


def _now() -> str:
    """Microseconds, as PostgreSQL has them, in the form SQLAlchemy reads from SQLite."""
    return datetime.now(UTC).strftime("%Y-%m-%d %H:%M:%S.%f")


def _create_table(table: Table) -> str:
    parts = []
    for column in table.columns:
        if column.name == "id":
            parts.append("id INTEGER PRIMARY KEY")
            continue
        given = column.server_default
        default = ""
        if given is not None:
            value = cast("Any", given).arg
            shown = f"'{value}'" if isinstance(value, str) else str(value)
            default = f" DEFAULT ({shown})"
        parts.append(f"{column.name}{'' if column.nullable else ' NOT NULL'}{default}")
    if "id" not in table.columns:
        parts.append(f"PRIMARY KEY ({', '.join(c.name for c in table.primary_key)})")
    unique = [c for c in table.constraints if isinstance(c, UniqueConstraint)]
    parts += [f"UNIQUE ({', '.join(c.name for c in one.columns)})" for one in unique]
    parts += [
        f"FOREIGN KEY ({key.parent.name}) REFERENCES {key.column.table.name} ON DELETE CASCADE"
        for key in table.foreign_keys
    ]
    return f"CREATE TABLE {table.name} ({', '.join(parts)})"


def _connected(connection: Any, _record: object) -> None:
    # The pragma does nothing inside a transaction, which autocommit=False has always open.
    connection.autocommit = True
    connection.execute("PRAGMA foreign_keys=ON")
    connection.autocommit = False
    connection.create_function("now", 0, _now)
    connection.create_function("uuidv7", 0, lambda: uuid.uuid4().hex)
    connection.create_function("pg_advisory_xact_lock", 2, lambda _one, _two: None)


def database() -> Engine:
    """A fresh database with every table."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False, "autocommit": False},
        poolclass=StaticPool,
    )
    event.listen(engine, "connect", _connected)
    with engine.begin() as connection:
        for table in Base.metadata.sorted_tables:
            connection.execute(text(_create_table(table)))
            for index in table.indexes:
                if index.unique:
                    names = ", ".join(column.name for column in index.columns)
                    where = index.dialect_options["postgresql"]["where"]
                    made = f"CREATE UNIQUE INDEX {index.name} ON {table.name} ({names})"
                    connection.execute(text(f"{made} WHERE {where}"))
    return engine


class SyncSession:
    """The part of ``AsyncSession`` the app uses, on a synchronous session."""

    def __init__(self, engine: Engine) -> None:
        self._session = Session(engine, expire_on_commit=False)

    async def execute(self, statement: Any) -> Any:
        return self._session.execute(statement)

    async def commit(self) -> None:
        self._session.commit()

    def close(self) -> None:
        self._session.close()


class FakeRedis:
    """The keys the workers write."""

    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    async def mget(self, names: Sequence[str]) -> list[str | None]:
        return [self.values.get(name) for name in names]


class FakeQueue:
    """The queues that were woken, and the models to download."""

    def __init__(self) -> None:
        self.downloads: list[str] = []
        self.woken: list[QueueName] = []
        self.down = False

    async def wake(self, queue: QueueName) -> None:
        if self.down:
            raise QueueUnavailable("ConnectionError")
        self.woken.append(queue)

    async def send_download(self, model_id: str) -> None:
        if self.down:
            raise QueueUnavailable("ConnectionError")
        self.downloads.append(model_id)


class OfflineModels(FakeModels):
    """The fake registry with the real feed."""

    async def feed(self) -> StatusFeed:
        return await ModelRegistry.feed(self)

    def queue_of(self, model_id: str) -> QueueName:
        return "gpu.music" if model_id == "fake-music" else "gpu.effects"


class FakeEngine:
    """An engine that writes tones, or does what the test says."""

    def __init__(self, act: Callable[[Task, Control], list[Sound]] | None = None) -> None:
        self.tasks: list[Task] = []
        self.act = act

    def run(self, task: Task, control: Control) -> list[Sound]:
        self.tasks.append(task)
        if self.act is not None:
            return self.act(task, control)
        made = []
        for number in range(getattr(task.params, "count", 1)):
            path = task.folder / f"made-{number}.wav"
            write_tone(path, 1.5)
            made.append(Sound(path, seed=40 + number))
        return made

    def state(self) -> WorkerState:
        return WorkerState()

    def close(self) -> None:
        return


class Offline:
    """One app with its database, files, Redis and queue, and the worker's view of them."""

    def __init__(self, folder: Path) -> None:
        self.engine = database()
        self.open_sessions = 0
        # There is one connection: a second session would see the first one's transaction and end
        # it: a session of another task or thread waits its turn.
        self.turn = threading.Lock()
        self.redis = FakeRedis()
        self.queue = FakeQueue()
        self.settings = Settings(api_token=TOKEN, page_token=PAGE_TOKEN, output_dir=folder)
        self.resources = Resources(
            self.settings, self.sessions, cast("Any", self.redis), self.queue
        )
        self.models = OfflineModels(self.resources)
        self.app: FastAPI = create_app(resources=self.resources)
        self.app.dependency_overrides |= {
            deps.get_models: lambda: self.models,
            deps.get_jobs: lambda: Jobs(self.resources, self.models),
            deps.get_preferences: lambda: PreferenceStore(self.resources, self.models),
            deps.get_drafts: lambda: Drafts(self.resources, Jobs(self.resources, self.models)),
        }
        self.jobs = Jobs(self.resources, self.models)

    @contextlib.asynccontextmanager
    async def sessions(self) -> AsyncIterator[AsyncSession]:
        for _ in range(5000):
            if self.turn.acquire(blocking=False):
                break
            await asyncio.sleep(0.001)
        else:
            raise AssertionError("a session was opened inside another one, or never ended")
        session = SyncSession(self.engine)
        self.open_sessions += 1
        try:
            yield cast("AsyncSession", session)
        finally:
            session.close()
            self.open_sessions -= 1
            self.turn.release()

    def worker(self, *, beat_s: float = 0.02, longest_s: float = 30) -> Worker:
        return Worker(self.sessions, self.settings.output_dir, threading.Event(), beat_s, longest_s)

    def sql(self, statement: str) -> None:
        with self.engine.begin() as connection:
            connection.execute(text(statement))

    def files(self) -> list[Path]:
        """Every file in the output folder, the job folders' included."""
        return [path for path in self.settings.output_dir.rglob("*") if path.is_file()]
