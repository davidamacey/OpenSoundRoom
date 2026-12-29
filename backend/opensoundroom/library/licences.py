"""Which licences are offered, by Creative Commons code (https://creativecommons.org/cc-licenses/).

CC0, public domain and CC BY always; NC and SA only when switched on; ND and everything else, such
as Sampling+, never: a sound is cut and mixed, and ND forbids changed copies.
"""

from __future__ import annotations

import re

from ..schemas.common import Licence

_DEEDS = "https://creativecommons.org"
_PATH = re.compile(
    r"^https?://creativecommons\.org/(?:licenses/(?P<code>[a-z+-]+)/(?P<version>\d\.\d)"
    r"|publicdomain/(?P<free>zero|mark)/\d\.\d)(?:/|$)"
)


def allowed(noncommercial: bool, sharealike: bool) -> list[str]:
    """The codes that may be offered."""
    codes = ["cc0", "pdm", "by"]
    if noncommercial:
        codes.append("by-nc")
    if sharealike:
        codes.append("by-sa")
    if noncommercial and sharealike:
        codes.append("by-nc-sa")
    return codes


def needs_credit(code: str) -> bool:
    return code.startswith("by")


def licence(code: str, version: str | None, url: str) -> Licence:
    """A licence as it is stored with the file."""
    if code == "cc0":
        name = "CC0-1.0"
    elif code == "pdm":
        name = "LicenseRef-PDM-1.0"
    else:
        name = "-".join(filter(None, ["CC", code.upper(), version]))
    return Licence(id=name, url=url, home_use_only="nc" in code.split("-"))


def of_url(url: str) -> tuple[str, str | None] | None:
    """The code and version that a Creative Commons address names."""
    found = _PATH.match(url)
    if found is None:
        return None
    if found["free"]:
        return "cc0" if found["free"] == "zero" else "pdm", None
    return found["code"], found["version"]


def deed(code: str) -> str:
    """The address of CC0, for a source that names it without one."""
    return f"{_DEEDS}/publicdomain/zero/1.0/" if code == "cc0" else ""
