"""The API with made-up services: the frozen contract, no database, no model, no network.

    PYTHONPATH=backend:tests/fakes .venv/bin/python tests/fakes/fake_api.py

It serves `127.0.0.1:5774` with the token ``fake-token`` and the page key
``fake-page-token``, so the page can be built and tested before
the real services exist. It is the real application (routes, checks, error answers) with every
service replaced through ``dependency_overrides``. Everything is forgotten when it stops.

A job takes about ``STEP_S`` seconds per state. Words in the prompt choose what happens: ``fail``
ends the job as failed, ``slow`` keeps it running until it is cancelled, ``full`` is refused as a
full queue.
"""

from __future__ import annotations

import asyncio
import hashlib
import tempfile
import time
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast, get_args

import uvicorn
from fastapi import FastAPI

from opensoundroom.api import deps
from opensoundroom.errors import SoundError, not_found
from opensoundroom.main import create_app
from opensoundroom.resources import Resources
from opensoundroom.schemas.common import Licence
from opensoundroom.schemas.drafts import (
    Draft,
    DraftChange,
    DraftLinks,
    DraftPage,
    DraftRequest,
)
from opensoundroom.schemas.jobs import (
    Asked,
    GeneratedOrigin,
    HistoryJob,
    Job,
    JobAccepted,
    JobPage,
    JobRequest,
    JobStatus,
    LibraryImportParams,
    LibraryOrigin,
    Measured,
    MusicParams,
    MusicRequest,
    Output,
    SoundEffectRequest,
)
from opensoundroom.schemas.library import (
    LibraryItem,
    LibraryKind,
    LibraryPage,
    LibrarySearch,
    LibrarySource,
)
from opensoundroom.schemas.models import (
    Download,
    LicenceText,
    ModelInfo,
    ModelLicence,
    Models,
)
from opensoundroom.schemas.operations import (
    Limits,
    OperationId,
    Operations,
    OptionalParam,
    Range,
)
from opensoundroom.schemas.preferences import (
    LibrarySourceState,
    Preferences,
    PreferencesChange,
    Storage,
)
from opensoundroom.schemas.status import FeedModel, FeedPool, StatusFeed
from opensoundroom.services.drafts import KEPT, Drafts
from opensoundroom.services.job_views import links
from opensoundroom.services.jobs import Jobs, ServedFile
from opensoundroom.services.library import Library
from opensoundroom.services.models import ModelRegistry
from opensoundroom.services.operations import describe, model_for
from opensoundroom.services.preferences import PreferenceStore
from opensoundroom.settings import Settings
from tone import CHANNELS, SAMPLE_RATE, write_tone

TOKEN = "fake-token"
PAGE_TOKEN = "fake-page-token"
STEP_S = 1.0
POLL_S = 0.02
GIB = 2**30
ENDED: tuple[JobStatus, ...] = ("succeeded", "failed", "cancelled")
FREE_LICENCE = Licence(id="MIT", url="https://example.test/mit", home_use_only=False)
HOME_LICENCE = Licence(id="LicenseRef-home", url="https://example.test/home", home_use_only=True)
CC_BY = Licence(
    id="CC-BY-4.0", url="https://creativecommons.org/licenses/by/4.0/", home_use_only=False
)


def licence_text(model_id: str) -> str:
    return f"The made-up licence of {model_id}.\n"


def _model(
    model_id: str, *, music: bool, licence: Licence, installed: bool, default: bool
) -> ModelInfo:
    accepts: list[OptionalParam] = ["bpm", "key", "lyrics", "seed"] if music else ["seed"]
    return ModelInfo(
        id=model_id,
        name=model_id.replace("-", " ").title(),
        best_for="Music, sung or not" if music else "Effects and ambience",
        operations=["music" if music else "sound_effect"],
        default_for=["music" if music else "sound_effect"] if default else [],
        capabilities=["music", "vocals", "tempo"] if music else ["sound-effects"],
        limits=Limits(
            min_seconds=10 if music else 1,
            max_seconds=600 if music else 30,
            max_count=4,
            bpm=Range(min=30, max=300) if music else None,
            accepts=accepts,
        ),
        revision="0" * 40,
        bytes=10 * GIB,
        vram_mb=20_000 if music else 11_000,
        gated=licence.home_use_only,
        licence=ModelLicence(
            **licence.model_dump(),
            text_sha256=hashlib.sha256(licence_text(model_id).encode()).hexdigest(),
            accepted_at=datetime.now(UTC) if installed else None,
        ),
        installed=installed,
        download=None,
    )


class FakeModels(ModelRegistry):
    """Two installed models and one behind a licence that nobody accepted yet."""

    def __init__(self, resources: Resources) -> None:
        super().__init__(resources)
        made = [
            _model("fake-music", music=True, licence=FREE_LICENCE, installed=True, default=True),
            _model("fake-effects", music=False, licence=FREE_LICENCE, installed=True, default=True),
            _model("fake-home", music=False, licence=HOME_LICENCE, installed=False, default=False),
        ]
        self.known = {model.id: model for model in made}

    def named(self, model_id: str) -> ModelInfo:
        if model_id not in self.known:
            raise not_found()
        return self.known[model_id]

    async def feed(self) -> StatusFeed:
        return StatusFeed(
            updated_at=int(time.time()),
            pools=[FeedPool(name="GPU 0", gpu=0, limit_mb=48_000, used_mb=0)],
            models=[
                FeedModel(
                    id=model.id,
                    name=model.name,
                    state="stopped",
                    gpu=None,
                    vram_mb=model.vram_mb,
                    expected_load_s=None,
                    since=None,
                    busy=False,
                    available=model.installed,
                    reason=None if model.installed else "not downloaded",
                    licence=Licence(**model.licence.model_dump(include=set(Licence.model_fields))),
                    home_use_only=model.licence.home_use_only,
                    capabilities=model.capabilities,
                    limits=model.limits,
                    best_for=model.best_for,
                )
                for model in self.known.values()
            ],
        )

    async def cards(self) -> Sequence[ModelInfo]:
        return [*self.known.values()]

    async def list(self) -> Models:
        return Models(models=list(self.known.values()), free_bytes=500 * GIB)

    async def licence(self, model_id: str) -> LicenceText:
        model = self.named(model_id)
        return LicenceText(
            model=model.id,
            licence=Licence(**model.licence.model_dump(include=set(Licence.model_fields))),
            text=licence_text(model_id),
            text_sha256=model.licence.text_sha256,
        )

    async def accept(self, model_id: str, text_sha256: str) -> ModelInfo:
        model = self.named(model_id)
        if text_sha256 != model.licence.text_sha256:
            raise SoundError(409, "licence_changed", "The licence text changed. Read it again.")
        model.licence.accepted_at = datetime.now(UTC)
        return model

    async def download(self, model_id: str) -> Download:
        model = self.named(model_id)
        if model.licence.accepted_at is None:
            raise SoundError(409, "licence_not_accepted", "Accept the licence first.")
        model.installed = True
        model.download = Download(state="done", bytes_done=model.bytes, bytes_total=model.bytes)
        return model.download

    async def cancel_download(self, model_id: str) -> Download:
        model = self.named(model_id)
        if model.download is None:
            raise not_found()
        return model.download


@dataclass
class _Made:
    """One fake job."""

    request: JobRequest
    key: str | None
    id: uuid.UUID = field(default_factory=uuid.uuid4)
    created: datetime = field(default_factory=lambda: datetime.now(UTC))
    status: JobStatus = "queued"
    ended: datetime | None = None
    stop: asyncio.Event = field(default_factory=asyncio.Event)
    outputs: list[Output] = field(default_factory=list)


class FakeJobs(Jobs):
    """Jobs in memory, their files in a temporary folder."""

    def __init__(self, resources: Resources, models: FakeModels, step_s: float) -> None:
        super().__init__(resources, models)
        self.step_s = step_s
        self.made: dict[uuid.UUID, _Made] = {}
        self.running: set[asyncio.Task[None]] = set()

    async def operations(self) -> Operations:
        return describe(
            await self.models.cards(),
            {},
            lambda model: None if model.installed else "not downloaded",
            None,
        )

    async def submit(self, request: JobRequest, idempotency_key: str | None) -> JobAccepted:
        same = next(
            (job for job in self.made.values() if idempotency_key and job.key == idempotency_key),
            None,
        )
        if same is not None:
            if same.request != request:
                message = "That Idempotency-Key was used for another request."
                raise SoundError(409, "idempotency_conflict", message)
            return self._accepted(same)
        model = None
        if request.operation != "library_import":
            # The checks of the real service.
            model = model_for(request, await self.models.cards(), {})
        if "full" in getattr(request.params, "prompt", ""):
            raise SoundError(429, "queue_full", "The queue is full.", retry_after=30)
        job = _Made(request, idempotency_key)
        self.made[job.id] = job
        task = asyncio.create_task(self._run(job, model))
        self.running.add(task)
        task.add_done_callback(self.running.discard)
        return self._accepted(job)

    @staticmethod
    def _accepted(job: _Made) -> JobAccepted:
        return JobAccepted(job_id=job.id, status=job.status, poll=f"/v1/jobs/{job.id}")

    async def _run(self, job: _Made, model: ModelInfo | None) -> None:
        prompt = getattr(job.request.params, "prompt", "")
        await asyncio.sleep(self.step_s)
        if job.status != "queued":
            return
        job.status = "running"
        await asyncio.sleep(self.step_s)
        if "slow" in prompt:
            await job.stop.wait()
        if job.stop.is_set():
            self._end(job, "cancelled")
        elif "fail" in prompt:
            self._end(job, "failed")
        else:
            for _ in range(getattr(job.request.params, "count", 1)):
                job.outputs.append(await asyncio.to_thread(self._write, job, model))
            self._end(job, "succeeded")

    @staticmethod
    def _end(job: _Made, status: JobStatus) -> None:
        job.status = status
        job.ended = datetime.now(UTC)

    def _path(self, output_id: uuid.UUID) -> Path:
        return self.resources.settings.output_dir / f"{output_id}.wav"

    def _write(self, job: _Made, model: ModelInfo | None) -> Output:
        """Always a WAV, whatever format was asked for: the fake has no encoder."""
        params = job.request.params
        seconds = 12.0 if isinstance(params, LibraryImportParams) else params.seconds
        output_id = uuid.uuid4()
        path = self._path(output_id)
        write_tone(path, seconds, 220 + 55 * len(job.outputs))
        origin: GeneratedOrigin | LibraryOrigin
        if isinstance(params, LibraryImportParams):
            item = fake_item(params.source, params.item_id)
            origin = LibraryOrigin(
                **item.model_dump(include=set(LibraryOrigin.model_fields)), preview=True
            )
        elif model is None:
            raise AssertionError("a generated sound has a model")
        else:
            music = params if isinstance(params, MusicParams) else None
            origin = GeneratedOrigin(
                model=model.id,
                revision=model.revision,
                licence=Licence(**model.licence.model_dump(include=set(Licence.model_fields))),
                prompt=params.prompt,
                seed=params.seed if params.seed is not None else 7,
                asked=Asked(
                    seconds=seconds,
                    bpm=music.bpm if music else None,
                    key=music.key if music else None,
                    lyrics=music.lyrics if music else None,
                    loudness_lufs=params.loudness_lufs,
                ),
            )
        content = path.read_bytes()
        kind: LibraryKind = (
            params.kind
            if isinstance(params, LibraryImportParams)
            else cast("LibraryKind", job.request.operation)
        )
        return Output(
            kind=kind,
            links=links(job.id, f"/v1/outputs/{output_id}"),
            id=output_id,
            asset=hashlib.sha256(content).hexdigest(),
            url=f"/v1/outputs/{output_id}",
            media_type="audio/wav",
            bytes=len(content),
            origin=origin,
            measured=Measured(
                seconds=seconds,
                sample_rate=SAMPLE_RATE,
                channels=CHANNELS,
                loudness_lufs=-23.0,
                peak_dbtp=-20.0,
            ),
        )

    def _named(self, job_id: uuid.UUID) -> _Made:
        if job_id not in self.made:
            raise not_found()
        return self.made[job_id]

    @staticmethod
    def _shown(job: _Made) -> HistoryJob:
        progress = {"queued": 0.0, "running": 0.5, "cancelling": 0.5}
        return HistoryJob(
            job_id=job.id,
            operation=job.request.operation,
            status=job.status,
            progress=progress.get(job.status, 1.0),
            summary=f"Made-up job: {job.status}",
            outputs=job.outputs,
            error="The made-up model failed." if job.status == "failed" else None,
            created_at=job.created,
            finished_at=job.ended,
            params=job.request.params,
        )

    async def finished(self, job_id: uuid.UUID, within_s: float) -> Job | None:
        job = self._named(job_id)
        until = time.monotonic() + within_s
        while job.status not in ENDED:
            if time.monotonic() >= until:
                return None
            await asyncio.sleep(POLL_S)
        return await self.get(job_id)

    async def read(self, job_id: uuid.UUID) -> HistoryJob:
        return self._shown(self._named(job_id))

    async def get(self, job_id: uuid.UUID) -> Job:
        shown = self._shown(self._named(job_id))
        return Job(**shown.model_dump(include=set(Job.model_fields)))

    async def cancel(self, job_id: uuid.UUID) -> Job:
        job = self._named(job_id)
        if job.status == "queued":
            self._end(job, "cancelled")
        elif job.status == "running":
            job.status = "cancelling"
            job.stop.set()
        return await self.get(job_id)

    async def output(self, output_id: uuid.UUID) -> ServedFile:
        path = self._path(output_id)
        if not path.is_file():
            raise not_found()
        return ServedFile(path, "audio/wav", path.name)

    async def history(
        self,
        cursor: str | None,
        limit: int,
        operation: OperationId | None,
        status: JobStatus | None,
    ) -> JobPage:
        """The cursor is the id of the last job shown."""
        jobs = [
            job
            for job in reversed(self.made.values())
            if operation in {None, job.request.operation} and status in {None, job.status}
        ]
        ids = [str(job.id) for job in jobs]
        start = ids.index(cursor) + 1 if cursor in ids else 0
        page = jobs[start : start + limit]
        more = start + limit < len(jobs)
        return JobPage(
            items=[self._shown(job) for job in page],
            next_cursor=str(page[-1].id) if more else None,
        )

    async def delete(self, job_id: uuid.UUID) -> None:
        job = self._named(job_id)
        if job.status not in ENDED:
            raise SoundError(409, "job_not_finished", "Cancel the job first.")
        for output in job.outputs:
            await asyncio.to_thread(self._path(output.id).unlink)
        del self.made[job_id]


def fake_item(source: LibrarySource, item_id: str) -> LibraryItem:
    """A library item with a credit."""
    page_url = f"https://example.test/{source}/{item_id}"
    return LibraryItem(
        source=source,
        item_id=item_id,
        title=f"Made-up sound {item_id}",
        creator="Nobody",
        page_url=page_url,
        preview_url=None,
        seconds=12.0,
        bpm=None,
        licence=CC_BY,
        attribution=f'"Made-up sound {item_id}" by Nobody, CC BY 4.0, {page_url}',
    )


class FakeLibrary(Library):
    """Forty items for any words."""

    async def search(self, search: LibrarySearch) -> LibraryPage:
        start = int(search.cursor) if search.cursor and search.cursor.isdigit() else 0
        end = min(start + search.limit, 40)
        return LibraryPage(
            items=[fake_item(search.source, str(number)) for number in range(start, end)],
            next_cursor=str(end) if end < 40 else None,
        )


class FakePreferences(PreferenceStore):
    """Settings in memory."""

    def __init__(self, resources: Resources, models: FakeModels) -> None:
        super().__init__(resources, models)
        self.present = Preferences(
            music_model=None,
            sound_effect_model=None,
            show_noncommercial=False,
            show_sharealike=False,
            sources=[
                LibrarySourceState(source=source, enabled=True, key_set=False)
                for source in get_args(LibrarySource)
            ],
        )

    async def read(self) -> Preferences:
        return self.present

    async def change(self, change: PreferencesChange) -> Preferences:
        sent = change.model_dump(exclude_unset=True, exclude={"sources"})
        self.present = self.present.model_copy(update=sent)
        for wanted in change.sources:
            state = next(one for one in self.present.sources if one.source == wanted.source)
            if wanted.enabled is not None:
                state.enabled = wanted.enabled
            if wanted.key is not None:
                state.key_set = bool(wanted.key.get_secret_value())
        return self.present

    async def storage(self) -> Storage:
        files = await asyncio.to_thread(
            lambda: [f.stat().st_size for f in self.resources.settings.output_dir.glob("*.wav")]
        )
        return Storage(outputs=len(files), outputs_bytes=sum(files), free_bytes=500 * GIB)


class FakeDrafts(Drafts):
    """Drafts in memory, with the checks of the fake jobs."""

    def __init__(self, resources: Resources, jobs: FakeJobs) -> None:
        super().__init__(resources, jobs)
        self.fake_jobs = jobs
        self.made: dict[uuid.UUID, Draft] = {}
        self.jobs_of: dict[uuid.UUID, uuid.UUID] = {}

    async def _named_draft(self, draft_id: uuid.UUID) -> Draft:
        if draft_id not in self.made:
            raise not_found()
        draft = self.made[draft_id]
        if draft_id in self.jobs_of:
            job = await self.fake_jobs.read(self.jobs_of[draft_id])
            return draft.model_copy(update={"job": job})
        return draft

    async def get(self, draft_id: uuid.UUID) -> Draft:
        return await self._named_draft(draft_id)

    async def create(self, request: DraftRequest) -> Draft:
        model_for(_job(request), await self.fake_jobs.models.cards(), {})
        draft_id, now = uuid.uuid4(), datetime.now(UTC)
        chat = request.source.chat_id if request.source else None
        self.made[draft_id] = Draft(
            draft_id=draft_id,
            operation=request.operation,
            params=request.params,
            state="draft",
            version=1,
            source=request.source,
            chat_url=f"https://chat.example.test/c/{chat}" if chat else None,
            links=DraftLinks(ui=f"/drafts/{draft_id}"),
            job=None,
            created_at=now,
            updated_at=now,
            expires_at=now + KEPT,
        )
        return self.made[draft_id]

    def _open(self, draft: Draft, version: int) -> None:
        if draft.state != "draft":
            raise SoundError(409, "draft_closed", "This draft was approved or discarded already.")
        if draft.version != version:
            raise SoundError(409, "draft_changed", "This draft was changed meanwhile.")

    async def change(self, draft_id: uuid.UUID, wanted: DraftChange) -> Draft:
        draft = await self._named_draft(draft_id)
        self._open(draft, wanted.version)
        model_for(_job(wanted), await self.fake_jobs.models.cards(), {})
        self.made[draft_id] = draft.model_copy(
            update={"params": wanted.params, "version": draft.version + 1}
        )
        return self.made[draft_id]

    async def approve(self, draft_id: uuid.UUID, version: int) -> Draft:
        draft = await self._named_draft(draft_id)
        if draft.state != "approved":
            self._open(draft, version)
            accepted = await self.fake_jobs.submit(_job(draft), None)
            self.jobs_of[draft_id] = accepted.job_id
            self.made[draft_id] = draft.model_copy(update={"state": "approved", "expires_at": None})
        return await self._named_draft(draft_id)

    async def discard(self, draft_id: uuid.UUID) -> None:
        draft = await self._named_draft(draft_id)
        if draft.state == "approved":
            raise SoundError(409, "draft_closed", "This draft was approved already.")
        self.made[draft_id] = draft.model_copy(update={"state": "discarded"})

    async def list(self, cursor: str | None, limit: int) -> DraftPage:
        """The cursor is the id of the last draft shown."""
        found = [draft for draft in reversed(self.made.values()) if draft.state == "draft"]
        ids = [str(draft.draft_id) for draft in found]
        start = ids.index(cursor) + 1 if cursor in ids else 0
        page = found[start : start + limit]
        more = start + limit < len(found)
        return DraftPage(items=page, next_cursor=str(page[-1].draft_id) if more else None)


def _job(draft: DraftRequest | DraftChange | Draft) -> MusicRequest | SoundEffectRequest:
    """The draft as the job it would be."""
    kind = MusicRequest if draft.operation == "music" else SoundEffectRequest
    return kind.model_validate({"operation": draft.operation, "params": draft.params.model_dump()})


class FakeResources(Resources):
    """Always ready: there is nothing to connect to."""

    async def check_ready(self) -> None:
        return


def create_fake_app(folder: Path, step_s: float = STEP_S) -> FastAPI:
    """The application on fakes, its files under ``folder``."""
    settings = Settings(api_token=TOKEN, page_token=PAGE_TOKEN, output_dir=folder)

    def nothing() -> object:
        raise AssertionError("the fake API has no database, Redis or queue")

    unused = cast("Any", nothing)
    resources = FakeResources(settings, unused, unused, unused)
    app = create_app(resources=resources)
    models = FakeModels(resources)
    jobs = FakeJobs(resources, models, step_s)
    library = FakeLibrary(resources)
    preferences = FakePreferences(resources, models)
    drafts = FakeDrafts(resources, jobs)
    app.dependency_overrides |= {
        deps.get_models: lambda: models,
        deps.get_jobs: lambda: jobs,
        deps.get_library: lambda: library,
        deps.get_drafts: lambda: drafts,
        # No passphrase: the page on the fake API needs no sign-in.
        deps.get_household: lambda: None,
        deps.get_preferences: lambda: preferences,
    }
    return app


def main() -> None:
    """Serve on loopback until the process is ended."""
    with tempfile.TemporaryDirectory(prefix="fake-opensoundroom-") as folder:
        uvicorn.run(create_fake_app(Path(folder)), host="127.0.0.1", port=5774)


if __name__ == "__main__":
    main()
