"""A stand-in for the suite's gpu-lease tool, which `gpu/suite.py` loads by this file's name.

The names, arguments and answers `SuiteCards` uses; ``raises`` makes the next call fail and
``calls`` keeps what was asked.
"""

from __future__ import annotations

from typing import Any


class LeaseError(Exception):
    """The tool failed."""


class NoRoom(LeaseError):
    """No card has the memory."""


class Reserved(LeaseError):
    """Another holder wants the card."""


class NotHeld(LeaseError):
    """The lease is gone."""


calls: list[tuple[Any, ...]] = []
raises: list[LeaseError] = []


def _asked(*call: Any) -> None:
    calls.append(call)
    if raises:
        raise raises.pop()


def acquire(holder: str, mib: int, gpus: list[int] | None, ttl: float) -> dict[str, Any]:
    _asked("acquire", holder, mib, gpus, ttl)
    return {"gpu": 2, "uuid": "GPU-two", "lease_id": "lease-1"}


def renew(lease_id: str, *, loaded: bool) -> None:
    _asked("renew", lease_id, loaded)


def release(lease_id: str | None = None, *, holder: str | None = None) -> None:
    _asked("release", lease_id, holder)


def status() -> dict[str, Any]:
    _asked("status")
    return {
        "gpus": [
            {"gpu": 1, "name": "Small", "total_mib": 12_000, "free_mib": 11_000},
            {"gpu": 2, "name": "Large", "total_mib": 48_000, "free_mib": 40_000},
            {"gpu": 3, "name": "Silent", "total_mib": 48_000, "free_mib": None},
        ]
    }
