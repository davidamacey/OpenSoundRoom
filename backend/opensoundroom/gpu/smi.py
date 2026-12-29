"""The cards this container sees, from ``nvidia-smi``."""

from __future__ import annotations

import logging
import subprocess
from dataclasses import dataclass

log = logging.getLogger(__name__)

TIMEOUT_S = 20
_QUERY = "--query-gpu=index,uuid,memory.total,memory.free,name"


@dataclass(frozen=True)
class Card:
    index: int
    uuid: str
    total_mib: int
    free_mib: int
    name: str


class Unreadable(Exception):
    """The driver cannot be asked."""


def query() -> list[Card]:
    """Every visible card."""
    try:
        out = subprocess.run(
            ["nvidia-smi", _QUERY, "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=TIMEOUT_S,
            check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError) as error:
        raise Unreadable(type(error).__name__) from error
    cards = []
    for line in out.splitlines():
        if not line.strip():
            continue
        try:
            index, uuid, total, free, name = (part.strip() for part in line.split(",", 4))
            cards.append(Card(int(index), uuid, int(total), int(free), name))
        except ValueError:
            # A lost card, or one without memory of its own ("[N/A]"): the others still work.
            log.warning("this card is not readable: %s", line.strip())
    return cards
