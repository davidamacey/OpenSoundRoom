"""The worker's side of a job, with a made-up engine: cancel, restart, no card, errors, files."""

from __future__ import annotations

import asyncio
import errno
import logging
import threading
import time
import wave
from array import array
from pathlib import Path
from typing import Any

import pytest
from offline import FakeEngine, Offline
from sqlalchemy.exc import OperationalError

from opensoundroom.repositories import jobs as rows
from opensoundroom.repositories import results
from opensoundroom.schemas.jobs import (
    GeneratedOrigin,
    Job,
    LibraryImportRequest,
    LibraryOrigin,
    MusicRequest,
    SoundEffectRequest,
)
from opensoundroom.workers import audio, runner, tasks
from opensoundroom.workers.engine import Control, EngineError, NoCard, Sound, Stopped, Task
from tone import write_bursts, write_float_tone, write_tone

PROMPT = "a door that nobody should read about"


@pytest.fixture
def offline(tmp_path: Path) -> Offline:
    return Offline(tmp_path)


async def effect(offline: Offline, **params: Any) -> Any:
    sent = {"prompt": PROMPT, "seconds": 5, **params}
    request = SoundEffectRequest(operation="sound_effect", params=sent)
    return (await offline.jobs.submit(request, None)).job_id


def until_stopped(task: Task, control: Control) -> list[Sound]:
    """An engine at work; it stops when it is told to."""
    control.report(0.4, "Making it")
    assert control.stop.wait(5), "nobody stopped the engine"
    raise Stopped


async def state(offline: Offline, job_id: Any, wanted: str) -> Job:
    """The job once it is in a state."""
    until = time.monotonic() + 5
    while time.monotonic() < until:
        job = await offline.jobs.get(job_id)
        if job.status == wanted:
            return job
        await asyncio.sleep(0.01)
    raise AssertionError(f"the job is {job.status} and not {wanted}")


async def test_the_oldest_job_runs_and_its_files_say_how_they_were_made(offline: Offline) -> None:
    sent = {"prompt": PROMPT, "seconds": 30, "bpm": 120, "count": 2, "format": "wav"}
    request = MusicRequest(operation="music", params=sent)
    first = (await offline.jobs.submit(request, None)).job_id
    second = (await offline.jobs.submit(request, None)).job_id
    # The licence changes after the job was accepted.
    offline.models.known["fake-music"].licence.id = "Another"
    engine = FakeEngine()

    assert await runner.run_next(offline.worker(), "gpu.effects", engine) is False
    assert await runner.run_next(offline.worker(), "gpu.music", engine) is True

    job = await offline.jobs.get(first)
    assert (job.status, job.progress, job.summary) == ("succeeded", 1, "2 files")
    assert (await offline.jobs.get(second)).status == "queued"
    assert [task.revision for task in engine.tasks] == ["0" * 40]
    origin = job.outputs[1].origin
    assert isinstance(origin, GeneratedOrigin)
    assert (origin.licence.id, origin.seed, origin.asked.bpm) == ("MIT", 41, 120)
    # The engine made 1.5 seconds where 30 were asked for.
    measured = job.outputs[0].measured
    assert (origin.asked.seconds, measured.seconds) == (30, 1.5)
    assert (measured.sample_rate, measured.channels) == (48_000, 2)
    assert measured.loudness_lufs is not None
    assert -30 < measured.loudness_lufs < -10
    served = await offline.jobs.output(job.outputs[0].id)
    assert (served.media_type, served.path.read_bytes()[:4]) == ("audio/wav", b"RIFF")
    assert len(offline.files()) == 2


async def test_a_cancelled_waiting_job_never_starts_an_engine(offline: Offline) -> None:
    job_id = await effect(offline)
    cancelled = await offline.jobs.cancel(job_id)
    engine = FakeEngine()
    ran = await runner.run_next(offline.worker(), "gpu.effects", engine)

    assert cancelled.status == "cancelled"
    assert (ran, engine.tasks) == (False, [])
    assert (await offline.jobs.cancel(job_id)).status == "cancelled"


async def test_a_running_job_is_stopped_and_ends_cancelled(offline: Offline) -> None:
    job_id = await effect(offline)
    stopped = threading.Event()

    def work(task: Task, control: Control) -> list[Sound]:
        try:
            return until_stopped(task, control)
        except Stopped:
            stopped.set()
            raise

    running = asyncio.create_task(
        runner.run_next(offline.worker(), "gpu.effects", FakeEngine(work))
    )
    await state(offline, job_id, "running")
    await asyncio.sleep(0.1)
    shown = await offline.jobs.get(job_id)
    asked = await offline.jobs.cancel(job_id)
    await running

    assert (shown.progress, shown.summary) == (0.4, "Making it")
    assert asked.status == "cancelling"
    assert stopped.is_set()
    job = await offline.jobs.get(job_id)
    assert (job.status, job.error, job.outputs) == ("cancelled", None, [])


async def test_a_job_cancelled_at_the_last_moment_keeps_no_file(offline: Offline) -> None:
    job_id = await effect(offline)

    def cancel_then_finish(task: Task, _control: Control) -> list[Sound]:
        asyncio.run(offline.jobs.cancel(job_id))
        path = task.folder / "one.wav"
        write_tone(path, 1)
        return [Sound(path, seed=1)]

    await runner.run_next(offline.worker(beat_s=60), "gpu.effects", FakeEngine(cancel_then_finish))

    job = await offline.jobs.get(job_id)
    assert (job.status, job.outputs) == ("cancelled", [])
    assert offline.files() == []


async def test_files_that_cannot_be_stored_do_not_stay(
    offline: Offline, monkeypatch: pytest.MonkeyPatch
) -> None:
    job_id = await effect(offline, count=2)
    add = results.add
    stored: list[results.NewOutput] = []

    async def add_one(session: Any, job: int, new: results.NewOutput) -> None:
        if stored:
            assert len(list(offline.settings.output_dir.glob("*.flac"))) == 1
            raise OperationalError("INSERT", {}, Exception("the database went away"))
        stored.append(new)
        await add(session, job, new)

    monkeypatch.setattr(results, "add", add_one)
    with pytest.raises(OperationalError):
        await runner.run_next(offline.worker(), "gpu.effects", FakeEngine())

    assert offline.files() == []
    job = await offline.jobs.get(job_id)
    assert (job.status, job.outputs) == ("running", []), "the sweep gives it back"


async def test_a_dead_worker_does_not_leave_its_job_running(offline: Offline) -> None:
    """The worker takes the job and is killed; the sweep gives it to the next one, once."""
    job_id = await effect(offline)

    async def die() -> None:
        async with offline.sessions() as session:
            assert await rows.claim(session, "gpu.effects") is not None
            await session.commit()

    await die()
    await runner.sweep(offline.sessions, offline.queue, {"gpu.effects"})
    alive = (await offline.jobs.get(job_id)).status
    offline.queue.woken.clear()
    offline.sql("UPDATE jobs SET heartbeat_at = '2020-01-01 00:00:00.000000'")
    await runner.sweep(offline.sessions, offline.queue, {"gpu.effects"})

    assert alive == "running", "a worker that gave a sign of life keeps its job"
    assert (await offline.jobs.get(job_id)).status == "queued"
    assert offline.queue.woken == ["gpu.effects"]

    await die()
    offline.sql("UPDATE jobs SET heartbeat_at = '2020-01-01 00:00:00.000000'")
    await runner.sweep(offline.sessions, offline.queue, {"gpu.effects"})
    job = await offline.jobs.get(job_id)
    assert (job.status, job.error) == ("failed", "The worker stopped while it ran this.")


async def test_the_sweep_wakes_only_a_queue_that_a_worker_serves(offline: Offline) -> None:
    """A message for a queue with no worker stays in Redis: one at every sweep would fill it."""
    await effect(offline)
    offline.queue.woken.clear()

    await runner.sweep(offline.sessions, offline.queue, set())
    unserved = list(offline.queue.woken)
    await runner.sweep(offline.sessions, offline.queue, {"gpu.effects"})

    assert unserved == []
    assert offline.queue.woken == ["gpu.effects"]


async def test_a_worker_that_was_given_up_changes_nothing(offline: Offline) -> None:
    job_id = await effect(offline)

    def lose_the_job(task: Task, control: Control) -> list[Sound]:
        offline.sql("UPDATE jobs SET heartbeat_at = '2020-01-01 00:00:00.000000'")
        asyncio.run(runner.sweep(offline.sessions, offline.queue, {"gpu.effects"}))
        return FakeEngine().run(task, control)

    await runner.run_next(offline.worker(beat_s=60), "gpu.effects", FakeEngine(lose_the_job))

    job = await offline.jobs.get(job_id)
    assert (job.status, job.outputs) == ("queued", [])
    assert offline.files() == []


async def test_a_worker_that_has_to_stop_gives_its_job_back(offline: Offline) -> None:
    job_id = await effect(offline)
    worker = offline.worker()
    running = asyncio.create_task(runner.drain(worker, "gpu.effects", FakeEngine(until_stopped)))
    await state(offline, job_id, "running")
    worker.closing.set()
    await running

    job = await offline.jobs.get(job_id)
    assert (job.status, job.summary) == ("queued", "Waiting: the worker restarts")
    async with offline.sessions() as session:
        again = await rows.claim(session, "gpu.effects")
    assert again is not None
    assert again.attempt == 1, "a restart does not count as a try"


async def test_without_a_card_the_job_waits_and_says_why(offline: Offline) -> None:
    job_id = await effect(offline)

    def no_card(_task: Task, _control: Control) -> list[Sound]:
        raise NoCard("no card has 11 GB free")

    engine = FakeEngine(no_card)
    for _ in range(3):
        await runner.drain(offline.worker(), "gpu.effects", engine)

    job = await offline.jobs.get(job_id)
    assert (job.status, job.summary) == ("queued", "Waiting: no card has 11 GB free")
    assert len(engine.tasks) == 3, "a job that waits is not tried again at once"


async def test_a_job_that_takes_too_long_is_stopped(offline: Offline) -> None:
    job_id = await effect(offline)
    await runner.run_next(offline.worker(longest_s=0.05), "gpu.effects", FakeEngine(until_stopped))

    job = await offline.jobs.get(job_id)
    assert (job.status, job.error) == ("failed", "It took too long and was stopped.")


async def test_an_error_ends_the_job_and_quotes_no_prompt(
    offline: Offline, caplog: pytest.LogCaptureFixture
) -> None:
    known, unknown = await effect(offline), await effect(offline)

    def fail(task: Task, _control: Control) -> list[Sound]:
        if len(engine.tasks) == 1:
            raise EngineError("The model gave no sound.")
        raise ValueError(f"cannot read {task.params}")

    engine = FakeEngine(fail)
    with caplog.at_level(logging.DEBUG):
        await runner.drain(offline.worker(), "gpu.effects", engine)

    assert (await offline.jobs.get(known)).error == "The model gave no sound."
    job = await offline.jobs.get(unknown)
    assert (job.status, job.error) == ("failed", "The engine stopped with an error.")
    assert "ValueError" in caplog.text
    assert PROMPT not in caplog.text


async def test_a_file_that_is_no_sound_fails_the_job(offline: Offline) -> None:
    job_id = await effect(offline)

    def nonsense(task: Task, _control: Control) -> list[Sound]:
        """A playlist that names a sound: it is not followed."""
        write_tone(task.folder / "two.wav", 1)
        path = task.folder / "one.wav"
        path.write_text("ffconcat version 1.0\nfile two.wav\n", encoding="utf-8")
        return [Sound(path)]

    await runner.run_next(offline.worker(), "gpu.effects", FakeEngine(nonsense))

    job = await offline.jobs.get(job_id)
    assert (job.status, job.error) == ("failed", "The sound file cannot be read.")
    assert offline.files() == []


async def test_an_import_keeps_its_file_and_its_credit(offline: Offline) -> None:
    item_id = "0192f0c1-1111-7333-8444-555566667777"
    sent = {"source": "openverse", "item_id": item_id}
    request = LibraryImportRequest(operation="library_import", params=sent)
    job_id = (await offline.jobs.submit(request, None)).job_id
    origin = LibraryOrigin(
        source="openverse",
        item_id=item_id,
        title="Rain",
        creator=None,
        page_url="https://example.test/7",
        licence=offline.models.known["fake-music"].licence,
        attribution='"Rain", CC0',
        preview=False,
        bpm=92.5,
    )

    def fetch(task: Task, _control: Control) -> list[Sound]:
        path = task.folder / "download"
        write_tone(path, 1)
        return [Sound(path, library=origin)]

    await runner.run_next(offline.worker(), "io", FakeEngine(fetch))

    job = await offline.jobs.get(job_id)
    assert job.status == "succeeded"
    assert job.outputs[0].media_type == "audio/wav"
    assert job.outputs[0].origin.model_dump() == {
        **origin.model_dump(),
        "licence": {"id": "MIT", "url": "https://example.test/mit", "home_use_only": False},
    }


def test_a_message_while_a_job_runs_is_dropped(monkeypatch: pytest.MonkeyPatch) -> None:
    """One job at a time, although the worker has a second thread for messages."""
    ran = threading.Event()

    async def drain(_queue: str, _engine: object) -> None:
        ran.set()

    held = tasks.Held(FakeEngine())
    monkeypatch.setitem(tasks._engines, "gpu.music", held)
    monkeypatch.setattr(tasks, "_drain", drain)
    with held.turn:
        tasks.run_waiting("gpu.music")
        assert not ran.is_set()
    tasks.run_waiting("gpu.music")
    assert ran.is_set()


async def made(offline: Offline, write: Any, file_format: str = "wav", **params: Any) -> Any:
    """The one output made from what ``write`` puts in the file."""
    job_id = await effect(offline, format=file_format, **params)

    def work(task: Task, _control: Control) -> list[Sound]:
        path = task.folder / "made.wav"
        write(path)
        return [Sound(path, seed=1)]

    await runner.run_next(offline.worker(), "gpu.effects", FakeEngine(work))
    job = await offline.jobs.get(job_id)
    assert job.status == "succeeded"
    return job.outputs[0]


@pytest.mark.parametrize(
    ("seconds", "peak"),
    [(5, 0.02), (5, 0.3), (5, 1.6), (2, 0.02)],
    ids=["quiet", "medium", "above-full-scale", "short"],
)
async def test_every_sound_is_brought_to_the_same_loudness(
    offline: Offline, seconds: int, peak: float
) -> None:
    file_format = "flac" if seconds < 3 else "wav"
    output = await made(offline, lambda path: write_float_tone(path, seconds, peak), file_format)

    measured = output.measured
    assert measured.loudness_lufs == pytest.approx(-14, abs=1)
    assert measured.peak_dbtp is not None
    assert measured.peak_dbtp <= -1
    assert (measured.sample_rate, measured.seconds) == (48_000, seconds)
    if file_format == "wav":
        served = await offline.jobs.output(output.id)
        with wave.open(str(served.path)) as opened:
            samples = array("h", opened.readframes(opened.getnframes()))
        assert max(samples) < 32_000, "no flat tops: the wave was scaled, not cut"


async def test_a_job_can_ask_for_its_own_loudness(offline: Offline) -> None:
    output = await made(offline, lambda path: write_float_tone(path, 6, 0.9), loudness_lufs=-18)

    assert output.measured.loudness_lufs == pytest.approx(-18, abs=1)
    assert output.origin.asked.loudness_lufs == -18


async def test_a_sharp_sound_gets_loud_without_passing_the_peak_limit(offline: Offline) -> None:
    """A click over a faint tone: plain gain to -14 LUFS would take the click past full scale."""
    output = await made(offline, lambda path: write_float_tone(path, 6, 0.01, click=0.9))

    assert output.measured.loudness_lufs is not None
    assert output.measured.loudness_lufs > -24
    assert output.measured.peak_dbtp is not None
    assert output.measured.peak_dbtp <= -1


@pytest.mark.parametrize(
    ("every_s", "decay_s"),
    [(1.0, 0.005), (0.2, 0.003), (0.05, 0.001)],
    ids=["knocks", "taps", "rattle"],
)
async def test_a_sparse_sound_is_still_made_loud_and_stays_under_the_peak_limit(
    offline: Offline, every_s: float, decay_s: float
) -> None:
    """loudnorm alone leaves such a sound many LU short, or lets a peak pass -1 dBTP."""
    output = await made(offline, lambda path: write_bursts(path, every_s, decay_s))

    assert output.measured.loudness_lufs is not None
    assert output.measured.loudness_lufs > -20
    assert output.measured.peak_dbtp is not None
    assert output.measured.peak_dbtp <= -1
    assert output.measured.seconds == 6


async def test_a_silent_sound_is_kept_as_it_is(offline: Offline) -> None:
    output = await made(offline, lambda path: write_float_tone(path, 1, 0.0))

    assert output.measured.loudness_lufs is None
    assert output.measured.seconds == 1


async def test_a_cancel_while_the_sound_is_measured_ends_the_job_at_once(
    offline: Offline, monkeypatch: pytest.MonkeyPatch
) -> None:
    job_id = await effect(offline)
    ended = threading.Event()

    async def endless(_path: Path) -> Any:
        try:
            await asyncio.sleep(20)
        finally:
            ended.set()

    monkeypatch.setattr(audio, "measure", endless)
    monkeypatch.setattr(audio, "normalise", lambda source, *_: endless(source))
    running = asyncio.create_task(runner.run_next(offline.worker(), "gpu.effects", FakeEngine()))
    until = time.monotonic() + 5
    while (await offline.jobs.get(job_id)).summary != "Measuring":
        assert time.monotonic() < until
        await asyncio.sleep(0.01)
    began = time.monotonic()
    await offline.jobs.cancel(job_id)
    await running

    assert time.monotonic() - began < 5
    assert ended.is_set(), "the measuring itself was stopped"
    job = await offline.jobs.get(job_id)
    assert (job.status, job.outputs) == ("cancelled", [])
    assert offline.files() == []


@pytest.mark.parametrize("place", ["_empty", "_digest"])
@pytest.mark.parametrize(
    "failure",
    [
        (OSError(errno.ENOSPC, PROMPT), "There is no space left for the sound files."),
        (PermissionError(errno.EACCES, PROMPT), "The sound could not be measured or stored."),
        (ValueError(PROMPT), "The sound could not be measured or stored."),
    ],
    ids=["full-disk", "no-permission", "unreadable"],
)
async def test_an_error_beside_the_engine_ends_the_job_and_says_what_it_was(
    offline: Offline,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    place: str,
    failure: tuple[Exception, str],
) -> None:
    raised, said = failure
    job_id = await effect(offline)

    def fail(_path: Path) -> None:
        raise raised

    monkeypatch.setattr(runner, place, fail)
    await runner.run_next(offline.worker(), "gpu.effects", FakeEngine())

    job = await offline.jobs.get(job_id)
    assert (job.status, job.error) == ("failed", said)
    assert type(raised).__name__ in caplog.text
    assert PROMPT not in caplog.text


async def test_the_work_folders_of_ended_jobs_are_removed(offline: Offline) -> None:
    """A worker that was killed leaves its folder, and nobody runs that job again."""
    ended, held, waiting = [await effect(offline) for _ in range(3)]
    await offline.jobs.cancel(ended)
    async with offline.sessions() as session:
        taken = await rows.claim(session, "gpu.effects")
        await session.commit()
    assert taken is not None
    assert taken.public_id == held
    work = offline.settings.output_dir / runner.WORK_FOLDER
    nobody = "0192f0c1-2222-7333-8444-555566667777"
    for name in (str(ended), str(held), str(waiting), nobody, "notes", ended.hex):
        (work / name).mkdir(parents=True)
        (work / name / "made.wav").write_bytes(b"x")
    beside = offline.settings.output_dir / f"{ended}.flac"
    beside.write_bytes(b"x")

    await runner.clear_work(offline.sessions, offline.settings.output_dir)

    left = {path.name for path in work.iterdir()}
    assert left == {str(held), str(waiting), nobody, "notes", ended.hex}
    assert beside.is_file()


async def test_without_a_work_folder_there_is_nothing_to_clear(offline: Offline) -> None:
    before = offline.files()
    await runner.clear_work(offline.sessions, offline.settings.output_dir)
    assert offline.files() == before
