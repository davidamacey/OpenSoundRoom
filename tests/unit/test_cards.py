"""The two card sharers and what they know from `nvidia-smi`, without a card, Redis or the tool."""

from __future__ import annotations

import logging
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast

import pytest
from fake_lock_redis import LockRedis

from opensoundroom.gpu import choose, smi
from opensoundroom.gpu.cards import TTL_S, LeaseLost
from opensoundroom.gpu.redis_lock import PREFIX, RedisCards
from opensoundroom.gpu.suite import SuiteCards, load_tool
from opensoundroom.presence import WorkerState
from opensoundroom.settings import Settings
from opensoundroom.workers import tasks
from opensoundroom.workers.engine import NoCard

FAKES = Path(__file__).resolve().parents[1] / "fakes"
SMALL = smi.Card(0, "GPU-small", 12_000, 11_000, "Small")
LARGE = smi.Card(1, "GPU-large", 48_000, 40_000, "Large")
BUSY = smi.Card(2, "GPU-busy", 48_000, 20_000, "Busy")


def redis_cards(redis: LockRedis, *gpus: int, seen: list[smi.Card] | None = None) -> RedisCards:
    cards = [SMALL, LARGE, BUSY] if seen is None else seen
    return RedisCards(cast("Any", redis), gpus, lambda: cards)


# The Redis lock of an install without the suite.


def test_the_card_with_the_most_room_is_locked() -> None:
    redis = LockRedis()
    lease = redis_cards(redis).acquire(16_000)

    assert (lease.gpu, lease.uuid) == (1, "GPU-large")
    assert redis.held() == [f"{PREFIX}GPU-large"]


def test_two_workers_never_get_the_same_card() -> None:
    redis = LockRedis()
    first = redis_cards(redis).acquire(16_000)
    second = redis_cards(redis).acquire(16_000)

    assert (first.gpu, second.gpu) == (1, 2)
    with pytest.raises(NoCard, match="another model of this app"):
        redis_cards(redis).acquire(16_000)


def test_only_the_named_cards_are_used() -> None:
    cards = redis_cards(LockRedis(), 0, 2)

    assert [pool.gpu for pool in cards.pools()] == [0, 2]
    assert cards.acquire(16_000).gpu == 2
    with pytest.raises(NoCard, match="no card has 30000 MiB free"):
        cards.acquire(30_000)


def test_a_card_is_free_again_once_it_was_released() -> None:
    redis = LockRedis()
    cards = redis_cards(redis, 1)
    lease = cards.acquire(16_000)
    cards.release(lease)

    assert redis.held() == []
    assert cards.acquire(16_000).gpu == 1
    cards.release(lease)
    assert redis.held() == [f"{PREFIX}GPU-large"], "an old lease does not take the new one away"


def test_a_renewal_from_another_thread_keeps_the_card() -> None:
    redis = LockRedis()
    cards = redis_cards(redis)
    lease = cards.acquire(16_000)
    lost: list[LeaseLost] = []

    def keep() -> None:
        try:
            cards.renew(lease, loaded=True)
        except LeaseLost as error:
            lost.append(error)

    for _ in range(3):
        redis.now += TTL_S - 1
        keeper = threading.Thread(target=keep)
        keeper.start()
        keeper.join(5)

    assert lost == []
    assert redis.held() == [f"{PREFIX}GPU-large"]


def test_a_lock_that_ran_out_is_a_lost_lease() -> None:
    redis = LockRedis()
    cards = redis_cards(redis, 1)
    late = cards.acquire(16_000)
    redis.now += TTL_S + 1
    cards.acquire(16_000)

    with pytest.raises(LeaseLost):
        cards.renew(late, loaded=True)
    cards.release(late)
    assert redis.held() == [f"{PREFIX}GPU-large"], "the next holder keeps its lock"


def test_redis_that_is_away_gives_no_card_and_takes_none_away() -> None:
    redis = LockRedis()
    cards = redis_cards(redis)
    lease = cards.acquire(16_000)
    redis.down = True

    with pytest.raises(NoCard, match="Redis does not answer"):
        cards.acquire(16_000)
    cards.renew(lease, loaded=True)
    cards.release(lease)
    redis.down = False
    assert redis.held() == [f"{PREFIX}GPU-large"], "the lock ends by itself after its time"


def test_a_driver_that_does_not_answer_gives_no_card() -> None:
    def broken() -> list[smi.Card]:
        raise smi.Unreadable("CalledProcessError")

    cards = RedisCards(cast("Any", LockRedis()), query=broken)

    assert cards.pools() == []
    with pytest.raises(NoCard, match="driver does not answer"):
        cards.acquire(1)


# The suite's tool.


@pytest.fixture
def tool() -> Any:
    """A tool of its own for each test: the module is loaded anew."""
    return SuiteCards("opensoundroom:music", [1, 2], FAKES)


def test_a_lease_of_the_tool_is_taken_kept_and_given_back(tool: Any) -> None:
    tool.release_left_over()
    lease = tool.acquire(16_000)
    tool.renew(lease, loaded=True)
    tool.release(lease)

    assert (lease.gpu, lease.uuid) == (2, "GPU-two")
    assert tool._tool.calls == [
        ("release", None, "opensoundroom:music"),
        ("acquire", "opensoundroom:music", 16_000, [1, 2], TTL_S),
        ("renew", "lease-1", True),
        ("release", "lease-1", None),
    ]


@pytest.mark.parametrize(
    ("raised", "why"),
    [("NoRoom", "no card has 5 MiB"), ("Reserved", "reserved"), ("LeaseError", "tool failed")],
)
def test_a_refusal_of_the_tool_makes_the_job_wait(tool: Any, raised: str, why: str) -> None:
    tool._tool.raises.append(getattr(tool._tool, raised)("x"))

    with pytest.raises(NoCard, match=why):
        tool.acquire(5)


@pytest.mark.parametrize("raised", ["Reserved", "NotHeld"])
def test_a_card_the_tool_wants_back_is_a_lost_lease(tool: Any, raised: str) -> None:
    lease = tool.acquire(5)
    tool._tool.raises.append(getattr(tool._tool, raised)("x"))

    with pytest.raises(LeaseLost):
        tool.renew(lease, loaded=True)


def test_a_tool_that_fails_does_not_take_a_card_away(
    tool: Any, caplog: pytest.LogCaptureFixture
) -> None:
    lease = tool.acquire(5)
    calls: list[Callable[[], object]] = [
        lambda: tool.renew(lease, loaded=True),
        lambda: tool.release(lease),
        tool.release_left_over,
        tool.pools,
    ]
    answers = []
    for call in calls:
        tool._tool.raises.append(tool._tool.LeaseError("the state file is locked"))
        answers.append(call())

    assert answers == [None, None, None, []]
    assert caplog.text.count("the state file is locked") == 4


def test_the_tool_s_cards_are_shown_as_this_worker_may_use_them(tool: Any) -> None:
    every = SuiteCards("x", [], FAKES)

    assert [(pool.gpu, pool.used_mb) for pool in tool.pools()] == [(1, 1_000), (2, 8_000)]
    assert [(pool.gpu, pool.used_mb) for pool in every.pools()][2] == (3, None)


def test_a_missing_tool_stops_the_worker(tmp_path: Path) -> None:
    with pytest.raises(ImportError, match="no gpu-lease tool"):
        load_tool(tmp_path)


def test_the_tool_is_used_only_where_its_state_folder_is_given(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(choose, "TOOL_DIR", FAKES)
    monkeypatch.delenv("GPU_LEASE_DIR", raising=False)
    alone = choose.from_settings(Settings(), "x")
    monkeypatch.setenv("GPU_LEASE_DIR", "/anywhere")

    assert isinstance(alone, RedisCards)
    assert isinstance(choose.from_settings(Settings(), "x"), SuiteCards)


# nvidia-smi.


def driver(folder: Path, monkeypatch: pytest.MonkeyPatch, script: str) -> None:
    """An `nvidia-smi` that does this."""
    program = folder / "nvidia-smi"
    program.write_text(f"#!/bin/sh\n{script}\n", encoding="utf-8")
    program.chmod(0o755)
    monkeypatch.setenv("PATH", str(folder), prepend=":")


def test_the_cards_are_read_from_nvidia_smi(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    driver(tmp_path, monkeypatch, "echo '1, GPU-large, 48000, 40000, Card, with a comma'")

    assert smi.query() == [smi.Card(1, "GPU-large", 48_000, 40_000, "Card, with a comma")]


def test_a_card_that_cannot_be_read_does_not_hide_the_others(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    rows = (
        "0, GPU-shared, [N/A], [N/A], Shared memory",
        "1, GPU-large, 48000, 40000, Large",
        "[GPU is lost]",
    )
    driver(tmp_path, monkeypatch, "\n".join(f"echo '{row}'" for row in rows))

    assert [card.index for card in smi.query()] == [1]
    assert caplog.text.count("not readable") == 2


def test_a_driver_that_fails_is_unreadable(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    driver(tmp_path, monkeypatch, "exit 9")

    with pytest.raises(smi.Unreadable, match="CalledProcessError"):
        smi.query()


def test_a_worker_whose_state_cannot_be_read_still_says_that_it_runs(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Without that, its model looks gone and the sweep wakes its queue no more."""
    said: list[tuple[str, WorkerState]] = []
    closing = threading.Event()

    class Odd:
        def state(self) -> WorkerState:
            raise ValueError("a word that nobody should read")

    class Once:
        def wait(self, _seconds: float) -> bool:
            closing.set()
            return len(said) >= 2

    monkeypatch.setattr(tasks, "_engines", {"gpu.music": tasks.Held(cast("Any", Odd()))})
    monkeypatch.setattr(tasks, "_closing", Once())
    monkeypatch.setattr(tasks, "publish", lambda _redis, queue, state: said.append((queue, state)))
    with caplog.at_level(logging.WARNING):
        tasks._say_that_it_runs(Settings())

    assert said == [("gpu.music", WorkerState())] * 2
    assert "ValueError" in caplog.text
    assert "nobody should read" not in caplog.text
