"""`/api`: what only the app's own page needs."""

from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends

from ..schemas.drafts import DraftPage
from ..schemas.jobs import HistoryJob, JobPage, JobStatus
from ..schemas.models import Download, LicenceAcceptance, LicenceText, ModelInfo, Models
from ..schemas.operations import OperationId
from ..schemas.preferences import Preferences, PreferencesChange, Storage
from .deps import (
    DraftService,
    JobService,
    ModelService,
    PageCursor,
    PageLimit,
    PreferenceService,
    refusals,
    require_token,
)

router = APIRouter(prefix="/api", tags=["page"], dependencies=[Depends(require_token)])


@router.get("/jobs", responses=refusals())
async def list_jobs(
    jobs: JobService,
    cursor: PageCursor = None,
    limit: PageLimit = 30,
    operation: OperationId | None = None,
    status: JobStatus | None = None,
) -> JobPage:
    """The history, newest first, with what was asked."""
    return await jobs.history(cursor, limit, operation, status)


@router.get("/drafts", responses=refusals())
async def list_drafts(
    drafts: DraftService, cursor: PageCursor = None, limit: PageLimit = 30
) -> DraftPage:
    """The drafts that wait for a yes, newest first."""
    return await drafts.list(cursor, limit)


@router.get("/jobs/{job_id}", responses=refusals(404))
async def read_history_job(jobs: JobService, job_id: UUID) -> HistoryJob:
    """One job of the history, for a link to it."""
    return await jobs.read(job_id)


@router.delete("/jobs/{job_id}", status_code=204, responses=refusals(404, 409))
async def delete_job(jobs: JobService, job_id: UUID) -> None:
    """Remove an ended job, its prompt and its files."""
    await jobs.delete(job_id)


@router.get("/models", responses=refusals())
async def list_models(models: ModelService) -> Models:
    """Every model with its licence, limits and download."""
    return await models.list()


@router.get("/models/{model_id}/licence", responses=refusals(404))
async def read_licence(models: ModelService, model_id: str) -> LicenceText:
    """The licence text to read before accepting it."""
    return await models.licence(model_id)


@router.post("/models/{model_id}/licence", responses=refusals(404, 409))
async def accept_licence(
    models: ModelService, model_id: str, acceptance: LicenceAcceptance
) -> ModelInfo:
    """Accept the text with this hash; 409 `licence_changed` when it is no longer the text."""
    return await models.accept(model_id, acceptance.text_sha256)


@router.post("/models/{model_id}/download", status_code=202, responses=refusals(404, 409, 507))
async def start_download(models: ModelService, model_id: str) -> Download:
    """Download a model; 409 `licence_not_accepted` until its licence is accepted."""
    return await models.download(model_id)


@router.post("/models/{model_id}/download/cancel", responses=refusals(404))
async def cancel_download(models: ModelService, model_id: str) -> Download:
    """Stop a download. The next one goes on from there."""
    return await models.cancel_download(model_id)


@router.get("/settings", responses=refusals())
async def read_settings(preferences: PreferenceService) -> Preferences:
    """The settings. A library key is only ever said to be set or not."""
    return await preferences.read()


@router.patch("/settings", responses=refusals())
async def change_settings(preferences: PreferenceService, change: PreferencesChange) -> Preferences:
    """Change the fields that are sent."""
    return await preferences.change(change)


@router.get("/storage", responses=refusals())
async def read_storage(preferences: PreferenceService) -> Storage:
    """The space the files use."""
    return await preferences.storage()
