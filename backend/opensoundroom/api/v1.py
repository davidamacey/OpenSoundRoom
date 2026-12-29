"""`/v1`: the suite's job contract, for programs and for the page."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Body, Depends, Header, Query, Response
from fastapi.responses import FileResponse

from ..schemas.drafts import Draft, DraftApproval, DraftChange, DraftRequest
from ..schemas.jobs import Job, JobAccepted, JobRequest
from ..schemas.library import LibraryPage, LibrarySearch
from ..schemas.operations import Operations
from ..schemas.status import StatusFeed
from .deps import (
    DraftService,
    JobService,
    LibraryService,
    ModelService,
    refusals,
    require_page,
    require_token,
)

router = APIRouter(prefix="/v1", tags=["v1"], dependencies=[Depends(require_token)])


@router.get("/operations", responses=refusals())
async def list_operations(jobs: JobService) -> Operations:
    """What a job can do: the parameters, the models with their limits, and why one is off."""
    return await jobs.operations()


@router.post(
    "/jobs",
    status_code=202,
    responses={
        200: {"model": Job, "description": "The job ended within `wait_s`"},
        202: {"model": JobAccepted, "description": "The job is queued"},
        **refusals(409, 429),
    },
)
async def submit_job(
    jobs: JobService,
    request: Annotated[JobRequest, Body(discriminator="operation")],
    response: Response,
    idempotency_key: Annotated[str | None, Header(min_length=1, max_length=200)] = None,
) -> JobAccepted | Job:
    """Queue a job. The same `Idempotency-Key` with the same body answers the same job, with
    another body 409. A full queue is 429 with `Retry-After`."""
    accepted = await jobs.submit(request, idempotency_key)
    if request.wait_s > 0:
        finished = await jobs.finished(accepted.job_id, request.wait_s)
        if finished is not None:
            response.status_code = 200
            return finished
    return accepted


@router.get("/jobs/{job_id}", responses=refusals(404))
async def read_job(jobs: JobService, job_id: UUID) -> Job:
    """A job as it is now."""
    return await jobs.get(job_id)


@router.post("/jobs/{job_id}/cancel", responses=refusals(404))
async def cancel_job(jobs: JobService, job_id: UUID) -> Job:
    """End a job. A queued one ends at once, a running one is `cancelling` until its process has
    ended; an ended job stays as it is."""
    return await jobs.cancel(job_id)


@router.get(
    "/outputs/{output_id}",
    response_class=FileResponse,
    responses={
        200: {"content": {"audio/*": {"schema": {"type": "string", "format": "binary"}}}},
        206: {"description": "The part a `Range` header asked for"},
        416: {"description": "The `Range` header is outside the file"},
        **refusals(404),
    },
)
async def read_output(jobs: JobService, output_id: UUID) -> FileResponse:
    """A finished file, whole or in part."""
    file = await jobs.output(output_id)
    return FileResponse(file.path, media_type=file.media_type, filename=file.filename)


@router.post("/drafts", status_code=201, responses=refusals(429))
async def create_draft(
    drafts: DraftService, request: Annotated[DraftRequest, Body(discriminator="operation")]
) -> Draft:
    """Prepare a job for a person to approve. Nothing is queued."""
    return await drafts.create(request)


@router.get("/drafts/{draft_id}", responses=refusals(404))
async def read_draft(drafts: DraftService, draft_id: UUID) -> Draft:
    """A draft as it is now, with its job once it is approved."""
    return await drafts.get(draft_id)


@router.patch("/drafts/{draft_id}", responses=refusals(404, 409))
async def change_draft(
    drafts: DraftService,
    draft_id: UUID,
    change: Annotated[DraftChange, Body(discriminator="operation")],
) -> Draft:
    """Replace the options; 409 `draft_changed` when `version` is no longer the draft's."""
    return await drafts.change(draft_id, change)


@router.post(
    "/drafts/{draft_id}/approve",
    dependencies=[Depends(require_page)],
    responses=refusals(403, 404, 409, 429),
)
async def approve_draft(drafts: DraftService, draft_id: UUID, approval: DraftApproval) -> Draft:
    """Queue the job, once. Only the app's own page can: the access token alone is 403
    `page_only`."""
    return await drafts.approve(draft_id, approval.version)


@router.delete("/drafts/{draft_id}", status_code=204, responses=refusals(404, 409))
async def discard_draft(drafts: DraftService, draft_id: UUID) -> None:
    """Discard an unapproved draft."""
    await drafts.discard(draft_id)


@router.get("/status", responses=refusals())
async def read_status(models: ModelService) -> StatusFeed:
    """The state, licence and limits of every model, for a gateway."""
    return await models.feed()


@router.get("/library/search", responses=refusals(409, 429))
async def search_library(
    library: LibraryService, search: Annotated[LibrarySearch, Query()]
) -> LibraryPage:
    """Search one library. The words are sent to that service."""
    return await library.search(search)
