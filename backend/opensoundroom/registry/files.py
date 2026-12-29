"""The model store on disk: `<models>/<part path>/<revision>/` and `<revision>.sha256` beside it.

The `.sha256` file (the `sha256sum -c` format) is written only after every file was hashed, so it
is what makes a part usable. Looking is cheap: names and sizes are read, nothing is hashed again.
"""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

from .catalogue import Model, Part

# What huggingface_hub keeps beside a `local_dir` download while a file is not complete.
_UNFINISHED = ".cache/huggingface/download/**/*.incomplete"


def folder(root: Path, part: Part) -> Path:
    return root / part.path / part.revision


def marker(root: Path, part: Part) -> Path:
    return root / part.path / f"{part.revision}.sha256"


def _size(path: Path) -> int:
    try:
        return path.stat().st_size
    except FileNotFoundError:
        return 0


def _marked(root: Path, part: Part) -> dict[str, str]:
    try:
        lines = marker(root, part).read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return {}
    pairs = (line.split(maxsplit=1) for line in lines if line.strip())
    return {name.removeprefix("*"): digest for digest, name in pairs}


def part_installed(root: Path, part: Part) -> bool:
    """The marker names every file with the registry's hash, and each is there at its size."""
    marked = _marked(root, part)
    here = folder(root, part)
    return all(
        marked.get(f"{part.revision}/{file.path}") == file.sha256
        and (here / file.path).is_file()
        and (here / file.path).stat().st_size == file.bytes
        for file in part.files
    )


def installed(root: Path, model: Model) -> bool:
    return all(part_installed(root, part) for part in model.parts)


def bytes_present(root: Path, part: Part) -> int:
    """How much of a part is on disk, unfinished files included."""
    here = folder(root, part)
    whole = sum(min(_size(here / file.path), file.bytes) for file in part.files)
    return min(whole + sum(_size(path) for path in here.glob(_UNFINISHED)), part.bytes)


def bytes_missing(root: Path, model: Model) -> int:
    return sum(
        part.bytes - bytes_present(root, part)
        for part in model.parts
        if not part_installed(root, part)
    )


def free_bytes(root: Path) -> int:
    """Free space where the models are kept; 0 when the folder is not there."""
    try:
        return shutil.disk_usage(root).free
    except FileNotFoundError:
        return 0


def verify(root: Path, part: Part) -> list[str]:
    """Hash every file. A missing or wrong one is named, and a wrong one is deleted so that the
    next download fetches it again. With none, the marker is written."""
    here = folder(root, part)
    bad: list[str] = []
    for file in part.files:
        path = here / file.path
        if not path.is_file():
            bad.append(file.path)
            continue
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        if digest != file.sha256:
            path.unlink()
            bad.append(file.path)
    if not bad:
        lines = "".join(f"{file.sha256}  {part.revision}/{file.path}\n" for file in part.files)
        draft = marker(root, part).with_suffix(".sha256.tmp")
        draft.write_text(lines, encoding="utf-8")
        draft.replace(marker(root, part))
    return bad
