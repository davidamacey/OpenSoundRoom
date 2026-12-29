"""What the workers say about the models, for the status feed and for `ready`."""

from __future__ import annotations

import time
from collections.abc import Callable, Mapping, Sequence

from ..presence import WorkerState
from ..queue import QueueName
from ..schemas.common import Licence
from ..schemas.models import ModelInfo
from ..schemas.status import FeedModel, FeedPool, StatusFeed

NO_WORKER = "its worker is not running"


def why_not(model: ModelInfo, worker: WorkerState | None) -> str | None:
    """Why a model cannot run now. That no card is free is not a reason: the job waits."""
    if not model.installed:
        return "not downloaded"
    if worker is None:
        return NO_WORKER
    return None


def _feed_model(model: ModelInfo, worker: WorkerState | None) -> FeedModel:
    reason = why_not(model, worker)
    worker = worker or WorkerState()
    present = worker if worker.model == model.id else WorkerState()
    return FeedModel(
        id=model.id,
        name=model.name,
        state=present.state,
        gpu=present.gpu,
        vram_mb=model.vram_mb,
        expected_load_s=worker.load_s.get(model.id),
        since=present.since,
        busy=present.busy,
        available=reason is None,
        reason=reason,
        licence=Licence.model_validate(model.licence.model_dump(include=set(Licence.model_fields))),
        home_use_only=model.licence.home_use_only,
        capabilities=model.capabilities,
        limits=model.limits,
        best_for=model.best_for,
    )


def status_feed(
    models: Sequence[ModelInfo],
    workers: Mapping[QueueName, WorkerState],
    queue_of: Callable[[str], QueueName],
) -> StatusFeed:
    """Every model with its state, and each card once however many workers see it."""
    cards: dict[int, FeedPool] = {
        card.gpu: card for worker in workers.values() for card in worker.cards
    }
    return StatusFeed(
        updated_at=int(time.time()),
        pools=[cards[gpu] for gpu in sorted(cards)],
        models=[_feed_model(model, workers.get(queue_of(model.id))) for model in models],
    )
