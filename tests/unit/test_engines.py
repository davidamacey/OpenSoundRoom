"""The engines on fake servers and a fake card: what starts, what ends, and what is given back."""

from __future__ import annotations

import json
import socket
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fake_cards import FakeCards

from opensoundroom.engines.ace_step import AceStep, Server
from opensoundroom.engines.moss_sfx import MossSfx
from opensoundroom.engines.warm import Host, Options, WarmEngine
from opensoundroom.registry import files
from opensoundroom.registry.catalogue import Catalogue, load_catalogue
from opensoundroom.schemas.jobs import MusicParams, SoundEffectParams
from opensoundroom.workers.engine import Control, EngineError, NoCard, Sound, Stopped, Task

FAKES = Path(__file__).resolve().parents[1] / "fakes"
FAST = Options(idle_s=60, start_s=15, ttl_s=0.3, kill_grace_s=0.3, poll_s=0.02)


def small_catalogue() -> Catalogue:
    """The real registry with its files cut to a few bytes each."""
    real = load_catalogue()
    models = []
    for model in real.models:
        parts = [
            part.model_copy(
                update={"files": [f.model_copy(update={"bytes": 4}) for f in part.files]}
            )
            for part in model.parts
        ]
        models.append(model.model_copy(update={"parts": parts}))
    return Catalogue(models=models)


def store(folder: Path, catalogue: Catalogue) -> Path:
    """A model store that looks installed."""
    for model in catalogue.models:
        for part in model.parts:
            for file in part.files:
                path = files.folder(folder, part) / file.path
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"data")
            lines = "".join(f"{f.sha256}  {part.revision}/{f.path}\n" for f in part.files)
            files.marker(folder, part).write_text(lines, encoding="utf-8")
    return folder


class Rig:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.catalogue = small_catalogue()
        self.models = store(root / "models", self.catalogue)
        self.cards = FakeCards()
        self.log = root / "requests.jsonl"
        self.grandchild = root / "grandchild.pid"
        self.engines: list[WarmEngine] = []
        self.job = 0

    def host(self) -> Host:
        return Host(self.cards, self.models, self.catalogue)

    def moss(self, mode: str = "ok", options: Options = FAST, *extra: str) -> MossSfx:
        command = [sys.executable, str(FAKES / "fake_moss_runner.py"), "--mode", mode]
        command += ["--request-log", str(self.log), *extra]
        engine = MossSfx(self.host(), options, command)
        self.engines.append(engine)
        return engine

    def ace(self, mode: str = "ok", options: Options = FAST, *extra: str) -> AceStep:
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        command = [sys.executable, str(FAKES / "fake_ace_step.py"), "--port", str(port)]
        command += ["--mode", mode, "--request-log", str(self.log), *extra]
        engine = AceStep(self.host(), options, Server(self.root / "ace", port, command))
        self.engines.append(engine)
        return engine

    def task(self, params: SoundEffectParams) -> Task:
        self.job += 1
        folder = self.root / f"job-{self.job}"
        folder.mkdir()
        music = isinstance(params, MusicParams)
        model = self.catalogue.models[0 if music else 1]
        return Task(params, folder, model.id, model.revision)

    def requests(self) -> list[dict[str, Any]]:
        return [json.loads(line) for line in self.log.read_text().splitlines()]


@pytest.fixture
def rig(tmp_path: Path) -> Iterator[Rig]:
    made = Rig(tmp_path)
    yield made
    for engine in made.engines:
        engine.close()


def effect(**more: Any) -> SoundEffectParams:
    return SoundEffectParams(prompt="a door", seconds=2, **more)


def music(**more: Any) -> MusicParams:
    return MusicParams(prompt="a calm piano", seconds=10, **more)


def run(engine: WarmEngine, task: Task, control: Control | None = None) -> list[Sound]:
    return engine.run(task, control or Control())


def alive(pid: int) -> bool:
    """A process that runs; an ended one that nobody has reaped yet does not count."""
    try:
        status = Path(f"/proc/{pid}/status").read_text()
    except (FileNotFoundError, ProcessLookupError):
        return False
    return "State:\tZ" not in status


def until(condition: Any, seconds: float = 5) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.01)
    return False


def in_thread(
    engine: WarmEngine, task: Task, control: Control
) -> tuple[threading.Thread, list[BaseException]]:
    seen: list[BaseException] = []

    def work() -> None:
        try:
            engine.run(task, control)
        except (EngineError, NoCard, Stopped) as error:
            seen.append(error)

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    return thread, seen


def test_the_child_starts_only_with_a_lease(rig: Rig) -> None:
    rig.cards.full = "no card has 18000 MiB free"
    engine = rig.moss()

    with pytest.raises(NoCard, match="no card has 18000 MiB free"):
        run(engine, rig.task(effect()))

    assert not rig.log.exists()
    assert engine.state().state == "stopped"
    assert rig.cards.asked == [rig.catalogue.models[1].vram_mb]


def test_a_job_makes_its_variants_on_the_leased_card_and_keeps_the_model_warm(rig: Rig) -> None:
    engine = rig.moss()
    control = Control()

    sounds = run(engine, rig.task(effect(count=2, seed=7)), control)
    run(engine, rig.task(effect(seed=None)))

    assert [sound.seed for sound in sounds] == [7, 8]
    assert all(sound.path.is_file() for sound in sounds)
    assert [r["seed"] for r in rig.requests()[:2]] == [7, 8]
    assert {r["gpu"] for r in rig.requests()} == {"GPU-fake"}
    assert len(rig.cards.asked) == 1, "a warm model takes no second lease"
    assert len(rig.cards.held) == 1
    state = engine.state()
    assert (state.state, state.gpu, state.busy) == ("ready", 2, False)
    assert state.model == "moss-soundeffect-v2"
    assert "moss-soundeffect-v2" in state.load_s, "how long it took is told"
    assert True in rig.cards.loaded, "the lease is told that the model is in memory"


def test_an_idle_model_is_unloaded_and_the_lease_given_back(rig: Rig) -> None:
    engine = rig.moss(options=Options(idle_s=0.2, start_s=15, ttl_s=5, poll_s=0.02))
    run(engine, rig.task(effect()))
    child = engine.child_pid
    assert child is not None

    assert until(lambda: engine.state().state == "stopped")
    assert not alive(child)
    assert rig.cards.held == []

    run(engine, rig.task(effect()))
    assert len(rig.cards.asked) == 2


def test_a_reserved_card_is_given_back_at_once(rig: Rig) -> None:
    engine = rig.moss()
    run(engine, rig.task(effect()))

    rig.cards.reserved = True

    assert until(lambda: rig.cards.held == [])
    assert engine.state().state == "stopped"


def test_a_card_reserved_in_mid_job_stops_the_child_and_the_job_waits(rig: Rig) -> None:
    engine = rig.moss("hang")
    control = Control()
    thread, seen = in_thread(engine, rig.task(effect()), control)
    assert until(rig.log.exists)
    child = engine.child_pid
    assert child is not None

    rig.cards.reserved = True
    thread.join(5)

    assert not thread.is_alive()
    assert isinstance(seen[0], NoCard)
    assert not alive(child)
    assert rig.cards.held == []


@pytest.mark.parametrize("kind", ["moss", "ace"])
def test_a_cancel_ends_the_whole_process_group_although_sigterm_is_ignored(
    rig: Rig, kind: str
) -> None:
    extra = ("--grandchild", str(rig.grandchild), "--ignore-term")
    engine = rig.moss("hang", FAST, *extra) if kind == "moss" else rig.ace("hang", FAST, *extra)
    params = effect() if kind == "moss" else music()
    control = Control()
    thread, seen = in_thread(engine, rig.task(params), control)
    assert until(rig.log.exists, 15)
    child, grandchild = engine.child_pid, int(rig.grandchild.read_text())
    assert child is not None

    control.stop.set()
    thread.join(10)

    assert not thread.is_alive()
    assert isinstance(seen[0], Stopped)
    assert not alive(child)
    assert until(lambda: not alive(grandchild))
    assert rig.cards.held == []
    assert engine.state().state == "stopped"


def test_a_child_that_never_gets_ready_fails_within_its_limit(rig: Rig) -> None:
    engine = rig.moss("unready", Options(start_s=0.5, ttl_s=5, kill_grace_s=0.2, poll_s=0.02))

    started = time.monotonic()
    with pytest.raises(EngineError, match="did not start"):
        run(engine, rig.task(effect()))

    assert time.monotonic() - started < 8
    assert rig.cards.held == []


def test_a_server_that_never_gets_healthy_fails_within_its_limit(rig: Rig) -> None:
    engine = rig.ace("unhealthy", Options(start_s=1, ttl_s=5, kill_grace_s=0.2, poll_s=0.02))

    with pytest.raises(EngineError, match="did not start"):
        run(engine, rig.task(music()))

    assert rig.cards.held == []


@pytest.mark.parametrize("kind", ["moss", "ace"])
def test_the_lease_is_released_after_a_crash(rig: Rig, kind: str) -> None:
    engine = rig.moss("crash") if kind == "moss" else rig.ace("crash")

    with pytest.raises(EngineError, match="ended"):
        run(engine, rig.task(effect() if kind == "moss" else music()))

    assert rig.cards.held == []
    assert engine.state().state == "stopped"


def test_a_failed_sound_keeps_the_model_warm(rig: Rig) -> None:
    engine = rig.moss("fail")

    with pytest.raises(EngineError, match="could not make"):
        run(engine, rig.task(effect()))

    assert engine.state().state == "ready"
    assert len(rig.cards.held) == 1


def test_a_model_that_is_not_in_the_store_takes_no_card(rig: Rig) -> None:
    engine = rig.moss()
    part = rig.catalogue.models[1].parts[0]
    files.marker(rig.models, part).unlink()

    with pytest.raises(EngineError, match="not downloaded"):
        run(engine, rig.task(effect()))

    assert rig.cards.asked == []


def test_closing_ends_the_child_and_gives_the_card_back(rig: Rig) -> None:
    engine = rig.moss()
    run(engine, rig.task(effect()))
    child = engine.child_pid

    engine.close()

    assert child is not None
    assert not alive(child)
    assert rig.cards.held == []


def test_ace_step_is_sent_what_was_asked(rig: Rig) -> None:
    engine = rig.ace()

    sounds = run(
        engine,
        rig.task(music(bpm=120, key="F# minor", seed=4_294_967_295, count=2, format="wav")),
    )
    run(engine, rig.task(music(lyrics="[Verse]\nHello", instrumental=False)))

    first, second = rig.requests()
    assert first["prompt"] == "a calm piano"
    assert (first["audio_duration"], first["bpm"], first["key_scale"]) == (10, 120, "F# minor")
    assert first["lyrics"] == "[Instrumental]"
    assert (first["batch_size"], first["use_random_seed"]) == (2, False)
    assert first["seed"] == "4294967295,0"
    assert (first["thinking"], first["inference_steps"]) == (False, 8)
    assert first["audio_format"] == "wav32"
    assert second["lyrics"] == "[Verse]\nHello"
    assert "bpm" not in second
    assert [sound.seed for sound in sounds] == [4_294_967_295, 0]
    assert all(sound.path.stat().st_size > 1000 for sound in sounds)


def test_ace_step_s_own_copies_are_removed_between_jobs(rig: Rig) -> None:
    """The server never deletes a track it made, and its folder is a small one in memory."""
    kept = rig.root / "ace" / ".cache" / "acestep" / "tmp"
    own = kept / "api_audio"
    own.mkdir(parents=True)
    (own / "of-a-cancelled-job.wav").write_bytes(b"x")
    (kept / "compiled.bin").write_bytes(b"x")
    engine = rig.ace("hang", FAST, "--folder", str(own))
    thread, _ = in_thread(engine, rig.task(music()), control := Control())
    assert until(rig.log.exists, 15)
    before_the_first_job = sorted(own.iterdir())
    control.stop.set()
    thread.join(10)

    fresh = rig.ace("ok", FAST, "--folder", str(own))
    sounds = run(fresh, rig.task(music(count=2)))
    between = sorted(own.iterdir())
    again = run(fresh, rig.task(music()))

    assert before_the_first_job == []
    assert between == []
    assert sorted(own.iterdir()) == []
    assert all(sound.path.stat().st_size > 1000 for sound in [*sounds, *again])
    assert (kept / "compiled.bin").is_file()


def test_ace_step_gets_a_writable_folder_of_links_and_copies(rig: Rig) -> None:
    run(rig.ace(), rig.task(music()))

    checkpoints = rig.root / "ace" / "checkpoints"
    weights = checkpoints / "acestep-v15-xl-turbo" / "model-00001-of-00004.safetensors"
    code = checkpoints / "acestep-v15-xl-turbo" / "modeling_acestep_v15_xl_turbo.py"
    assert weights.is_symlink()
    assert weights.resolve().is_relative_to(rig.models)
    assert code.is_file()
    assert not code.is_symlink()
    assert (checkpoints / "vae" / "diffusion_pytorch_model.safetensors").is_symlink()
    assert (checkpoints / "Qwen3-Embedding-0.6B" / "config.json").is_file()
