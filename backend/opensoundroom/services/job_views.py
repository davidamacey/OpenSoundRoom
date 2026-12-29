"""Stored jobs as the wire shows them."""

from __future__ import annotations

import uuid
from typing import Any, cast

from ..db.models import JobRow, LibraryItemRow, OutputRow
from ..schemas.common import Licence
from ..schemas.jobs import (
    GeneratedOrigin,
    HistoryJob,
    Job,
    LibraryImportParams,
    LibraryOrigin,
    Links,
    Measured,
    Output,
)
from ..schemas.library import LibraryKind
from ..schemas.operations import OperationId
from .operations import PARAMS


def _origin(row: OutputRow) -> GeneratedOrigin | LibraryOrigin:
    item: LibraryItemRow | None = row.library_item
    if item is None:
        return GeneratedOrigin.model_validate(row.origin)
    return LibraryOrigin(
        source=cast("Any", item.source),
        item_id=item.item_id,
        title=item.title,
        creator=item.creator,
        page_url=item.page_url,
        licence=Licence.model_validate(item.licence),
        attribution=item.attribution,
        preview=item.preview,
        bpm=item.bpm,
    )


def _kind(row: JobRow) -> LibraryKind:
    """Music or an effect: the operation's own name, or what an import was searched as."""
    if row.operation == "library_import":
        return LibraryImportParams.model_validate(row.params).kind
    return cast("LibraryKind", row.operation)


def links(job_id: uuid.UUID, url: str) -> Links:
    """Where a file of a job is shown and read."""
    return Links(ui=f"/history?job={job_id}", content=url)


def _output(row: OutputRow, job: JobRow) -> Output:
    url = f"/v1/outputs/{row.public_id}"
    return Output(
        kind=_kind(job),
        links=links(job.public_id, url),
        id=row.public_id,
        asset=row.sha256.hex(),
        url=url,
        media_type=cast("Any", row.media_type),
        bytes=row.bytes,
        origin=_origin(row),
        measured=Measured.model_validate(row.measured),
    )


def _common(row: JobRow) -> dict[str, Any]:
    return {
        "job_id": row.public_id,
        "operation": row.operation,
        "status": row.status,
        "progress": row.progress,
        "summary": row.summary,
        "outputs": [_output(output, row) for output in row.outputs],
        "error": row.error,
    }


def job(row: JobRow) -> Job:
    """A job with its outputs loaded."""
    return Job(**_common(row))


def history_job(row: JobRow) -> HistoryJob:
    """A job of the history, with what was asked."""
    return HistoryJob(
        **_common(row),
        created_at=row.created_at,
        finished_at=row.finished_at,
        params=PARAMS[cast("OperationId", row.operation)].model_validate(row.params),
    )
