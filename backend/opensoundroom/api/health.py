"""Whether the process is up and whether it can work. No token is needed."""

from __future__ import annotations

from fastapi import APIRouter

from ..schemas.common import ErrorBody, Health
from .deps import Shared

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> Health:
    """The process is up."""
    return Health()


@router.get("/ready", responses={503: {"model": ErrorBody}})
async def ready(resources: Shared) -> Health:
    """503 until the database, Redis and the folder of the outputs answer."""
    await resources.check_ready()
    return Health()
