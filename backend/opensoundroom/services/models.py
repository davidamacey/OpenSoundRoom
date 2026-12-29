"""The model registry: licences, acceptance, downloads and the status feed."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence

from ..errors import SoundError, not_ready
from ..presence import read as read_workers
from ..queue import QueueName
from ..registry import files
from ..registry.catalogue import Catalogue, Model, load_catalogue
from ..registry.downloader import has_room
from ..registry.state import DownloadQueue, ModelRecords
from ..resources import Resources
from ..schemas.models import Download, LicenceText, ModelInfo, ModelLicence, Models
from ..schemas.status import StatusFeed
from .model_records import StoredRecords
from .model_state import status_feed

# The worker of each engine of the registry.
_QUEUES: dict[str, QueueName] = {"ace-step": "gpu.music", "moss-sfx": "gpu.effects"}


class ModelRegistry:
    """The registry of `configs/models.yaml` as this server has it."""

    def __init__(
        self,
        resources: Resources,
        *,
        catalogue: Catalogue | None = None,
        records: ModelRecords | None = None,
        queue: DownloadQueue | None = None,
    ) -> None:
        self.resources = resources
        self._catalogue = catalogue
        self.records: ModelRecords = records or StoredRecords(resources.sessions)
        self.queue: DownloadQueue = queue or resources.queue

    @property
    def catalogue(self) -> Catalogue:
        return self._catalogue or load_catalogue()

    def _named(self, model_id: str) -> Model:
        model = self.catalogue.get(model_id)
        if model is None:
            raise SoundError(404, "not_found", "There is no such model.")
        return model

    async def _installed(self, model: Model) -> bool:
        return await asyncio.to_thread(files.installed, self.resources.settings.models_dir, model)

    async def _card(self, model: Model) -> ModelInfo:
        """A model without its records: nothing here asks the database."""
        return ModelInfo(
            id=model.id,
            name=model.name,
            best_for=model.best_for,
            operations=model.operations,
            default_for=model.default_for,
            capabilities=model.capabilities,
            limits=model.limits,
            revision=model.revision,
            bytes=model.bytes,
            vram_mb=model.vram_mb,
            gated=model.gated,
            licence=ModelLicence(
                **model.public_licence.model_dump(),
                text_sha256=model.licence_sha256,
                accepted_at=None,
            ),
            installed=await self._installed(model),
            download=None,
        )

    async def _info(self, model: Model) -> ModelInfo:
        info = await self._card(model)
        info.licence.accepted_at = await self.records.accepted_at(model.id, model.licence_sha256)
        info.download = await self.records.latest_download(model.id)
        return info

    async def cards(self) -> Sequence[ModelInfo]:
        """Every model, without its acceptance and download: what running a job needs."""
        return [await self._card(model) for model in self.catalogue.models]

    async def feed(self) -> StatusFeed:
        """The state of every model, for a gateway."""
        workers = await read_workers(self.resources.redis)
        return status_feed(await self.cards(), workers, self.queue_of)

    def queue_of(self, model_id: str) -> QueueName:
        """The queue of the worker that runs a model."""
        return _QUEUES[self._named(model_id).engine]

    async def list(self) -> Models:
        """Every model with its licence and download."""
        infos = [await self._info(model) for model in self.catalogue.models]
        free = await asyncio.to_thread(files.free_bytes, self.resources.settings.models_dir)
        return Models(models=infos, free_bytes=free)

    async def licence(self, model_id: str) -> LicenceText:
        """The text to read before accepting."""
        model = self._named(model_id)
        return LicenceText(
            model=model.id,
            licence=model.public_licence,
            text=model.licence_text,
            text_sha256=model.licence_sha256,
        )

    async def accept(self, model_id: str, text_sha256: str) -> ModelInfo:
        """Record that this very text was accepted."""
        model = self._named(model_id)
        if text_sha256 != model.licence_sha256:
            raise SoundError(409, "licence_changed", "The licence text changed. Read it again.")
        await self.records.accept(model.id, model.revision, text_sha256)
        return await self._info(model)

    async def download(self, model_id: str) -> Download:
        """Queue the download; refused until the licence is accepted."""
        model = self._named(model_id)
        if await self.records.accepted_at(model.id, model.licence_sha256) is None:
            raise SoundError(409, "licence_not_accepted", "Accept the licence first.")
        models_dir = self.resources.settings.models_dir
        if not await asyncio.to_thread(models_dir.is_dir):
            raise not_ready()
        if not await asyncio.to_thread(has_room, models_dir, model):
            message = "There is not enough free space where the models are kept."
            raise SoundError(507, "no_space", message)
        opened = await self.records.open_download(model.id, model.bytes)
        if opened is None:
            raise SoundError(409, "download_running", "This model is already downloading.")
        sent = False
        try:
            await self.queue.send_download(model.id)
            sent = True
        finally:
            if not sent:
                await self.records.advance_download(
                    model.id, "failed", 0, "The download could not be queued."
                )
        return opened

    async def cancel_download(self, model_id: str) -> Download:
        """Stop the download; what is already there is kept for the next try."""
        model = self._named(model_id)
        download = await self.records.cancel_download(model.id)
        if download is None:
            raise SoundError(404, "not_found", "This model has no download.")
        return download
