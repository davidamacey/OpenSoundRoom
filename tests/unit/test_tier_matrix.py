"""Every tier of scripts/guards/tiers.toml is a step of scripts/wave.sh.

The kit's guard checks that each test file has a tier, not that the tier is ever run.
"""

from __future__ import annotations

import re
import tomllib

import pytest

from conftest import ROOT


def commands(script: str) -> str:
    """The script without its comment lines and its ``timeout N`` bounds."""
    code = "\n".join(line for line in script.splitlines() if not line.lstrip().startswith("#"))
    return re.sub(r"\btimeout \d+ ", "", code)


TIERS = tomllib.loads((ROOT / "scripts/guards/tiers.toml").read_text(encoding="utf-8"))["tier"]
WAVE = commands((ROOT / "scripts/wave.sh").read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", sorted(TIERS))
def test_the_wave_runs_the_tier(name: str) -> None:
    assert TIERS[name]["runs"] in WAVE


@pytest.mark.parametrize(
    ("script", "runs"),
    [("# cd web && npm test\n", False), ("(cd web && timeout 600 npm test)\n", True)],
    ids=["a comment is not a run", "a bounded step is"],
)
def test_comments_and_bounds_are_not_part_of_a_command(script: str, runs: bool) -> None:
    assert ("cd web && npm test" in commands(script)) is runs
