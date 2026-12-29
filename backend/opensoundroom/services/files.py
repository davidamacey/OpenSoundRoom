"""Where a finished file is: ``<output folder>/<its public id>.<ending>``."""

from __future__ import annotations

import uuid
from pathlib import Path

ENDINGS = {
    "audio/flac": "flac",
    "audio/wav": "wav",
    "audio/mpeg": "mp3",
    "audio/ogg": "ogg",
}


def output_path(folder: Path, public_id: uuid.UUID, media_type: str) -> Path:
    """The file of an output."""
    return folder / f"{public_id}.{ENDINGS[media_type]}"
