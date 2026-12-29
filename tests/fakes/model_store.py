"""A made-up registry of one tiny model in a temporary folder, with records kept in memory."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

import yaml
from offline import FakeQueue, FakeRedis

from opensoundroom.presence import PREFIX, WorkerState
from opensoundroom.registry import files
from opensoundroom.registry.catalogue import Model, Part, read_catalogue
from opensoundroom.resources import Resources
from opensoundroom.schemas.models import Download, DownloadState
from opensoundroom.services.models import ModelRegistry
from opensoundroom.settings import Settings

TEXT = "The made-up licence of the tiny model.\n"
CONTENT = {"weights.bin": b"w" * 64, "sub/config.json": b"{}"}
OPEN = ("queued", "running")


class Store:
    """The registry under `root` and the model store under `root/store`."""

    def __init__(self, root: Path, *, path: str = "tiny/base") -> None:
        self.root = root
        self.models = root / "store"
        self.models.mkdir()
        listed = [
            {"path": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
            for name, data in CONTENT.items()
        ]
        entry = {
            "id": "tiny",
            "name": "Tiny",
            "best_for": "Tests",
            "engine": "moss-sfx",
            "operations": ["sound_effect"],
            "default_for": ["sound_effect"],
            "capabilities": ["sound-effects"],
            "limits": {"min_seconds": 1, "max_seconds": 5, "max_count": 1, "accepts": []},
            "vram_mb": 1,
            "gated": False,
            "licence": {
                "id": "MIT",
                "url": "https://example.test/mit",
                "home_use_only": False,
                "text": "tiny.txt",
            },
            "parts": [{"repo": "owner/tiny", "path": path, "revision": "a" * 40, "files": listed}],
        }
        (root / "configs").mkdir()
        (root / "configs/models.yaml").write_text(yaml.safe_dump({"models": [entry]}))
        (root / "models/licences").mkdir(parents=True)
        self.write_licence(TEXT)

    def write_licence(self, text: str) -> None:
        (self.root / "models/licences/tiny.txt").write_text(text)

    @property
    def model(self) -> Model:
        return read_catalogue(self.root).models[0]

    @property
    def part(self) -> Part:
        return self.model.parts[0]

    def put_files(self, *, corrupt: bool = False) -> None:
        here = files.folder(self.models, self.part)
        for name, data in CONTENT.items():
            (here / name).parent.mkdir(parents=True, exist_ok=True)
            (here / name).write_bytes(data[::-1] + b"?" if corrupt else data)

    def service(self, records: Records | None) -> ModelRegistry:
        settings = Settings(models_dir=self.models, output_dir=self.root)
        # The worker of the model runs; there is no database.
        redis = FakeRedis()
        redis.values[PREFIX + "gpu.effects"] = WorkerState().model_dump_json()
        resources = Resources(settings, cast("Any", None), cast("Any", redis), FakeQueue())
        return ModelRegistry(
            resources, catalogue=read_catalogue(self.root), records=records, queue=records
        )


class Records:
    """`ModelRecords` and `DownloadQueue` in memory."""

    def __init__(self, *, queue_down: bool = False) -> None:
        self.accepted: dict[tuple[str, str], datetime] = {}
        self.latest: Download | None = None
        self.sent: list[str] = []
        self.queue_down = queue_down

    async def accepted_at(self, model_id: str, text_sha256: str) -> datetime | None:
        return self.accepted.get((model_id, text_sha256))

    async def accept(self, model_id: str, revision: str, text_sha256: str) -> None:
        self.accepted.setdefault((model_id, text_sha256), datetime.now(UTC))

    async def latest_download(self, model_id: str) -> Download | None:
        return self.latest

    async def open_download(self, model_id: str, bytes_total: int) -> Download | None:
        if self.latest and self.latest.state in OPEN:
            return None
        self.latest = Download(state="queued", bytes_done=0, bytes_total=bytes_total)
        return self.latest

    async def advance_download(
        self, model_id: str, state: DownloadState, bytes_done: int, error: str | None = None
    ) -> bool:
        if self.latest is None or self.latest.state not in OPEN:
            return False
        self.latest = self.latest.model_copy(
            update={"state": state, "bytes_done": bytes_done, "error": error}
        )
        return True

    async def cancel_download(self, model_id: str) -> Download | None:
        await self.advance_download(model_id, "cancelled", 0)
        return self.latest

    async def send_download(self, model_id: str) -> None:
        if self.queue_down:
            raise ConnectionError
        self.sent.append(model_id)
