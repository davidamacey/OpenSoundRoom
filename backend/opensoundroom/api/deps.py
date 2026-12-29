"""What routes take from the request: the services and the access token.

Every route goes through a service from here, so a test or the fake API replaces a service with
``app.dependency_overrides`` and keeps the contract as it is.
"""

from __future__ import annotations

import hmac
from typing import Annotated, Any

from fastapi import Depends, Query, Request
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer

from ..errors import SoundError, token_required
from ..resources import Resources
from ..schemas.common import ErrorBody
from ..services.drafts import Drafts
from ..services.jobs import Jobs
from ..services.library import Library
from ..services.models import ModelRegistry
from ..services.preferences import PreferenceStore
from ..services.signin import Household, household

MAX_CURSOR = 512

_bearer = HTTPBearer(auto_error=False, description="The token in secrets/api_token")


def refusals(*statuses: int) -> dict[int | str, dict[str, Any]]:
    """The error answers of a route, beside the ones every route has."""
    return {status: {"model": ErrorBody} for status in sorted({401, 422, 503, *statuses})}


def get_resources(request: Request) -> Resources:
    """The process's clients."""
    resources: Resources = request.app.state.resources
    return resources


Shared = Annotated[Resources, Depends(get_resources)]


def require_token(
    resources: Shared,
    given: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> None:
    """Refuse a request without the token."""
    expected = resources.settings.api_token
    if expected is None or given is None:
        raise token_required()
    if not hmac.compare_digest(given.credentials.encode(), expected.get_secret_value().encode()):
        raise token_required()


_page = APIKeyHeader(
    name="X-OpenSoundRoom-Page",
    scheme_name="PageKey",
    auto_error=False,
    description="The key in secrets/page_token, which only the web page's server has",
)


def require_page(resources: Shared, given: Annotated[str | None, Depends(_page)]) -> None:
    """Refuse what only a person on the app's own page may do."""
    expected = resources.settings.page_token
    if (
        expected is None
        or not expected.get_secret_value()
        or given is None
        or not hmac.compare_digest(given.encode(), expected.get_secret_value().encode())
    ):
        raise SoundError(403, "page_only", "Only a person on the app's own page can approve.")


def get_jobs(resources: Shared) -> Jobs:
    """The job service."""
    return Jobs(resources, ModelRegistry(resources))


def get_household(resources: Shared) -> Household | None:
    """The page's sign-in, or nothing while no passphrase is set."""
    secret = resources.settings.page_passphrase_argon2
    hashed = secret.get_secret_value().strip() if secret else ""
    return household(hashed, resources.settings.redis_url) if hashed else None


def get_drafts(resources: Shared) -> Drafts:
    """The draft service."""
    return Drafts(resources, Jobs(resources, ModelRegistry(resources)))


def get_models(resources: Shared) -> ModelRegistry:
    """The model service."""
    return ModelRegistry(resources)


def get_library(resources: Shared) -> Library:
    """The library service."""
    return Library(resources)


def get_preferences(resources: Shared) -> PreferenceStore:
    """The settings service."""
    return PreferenceStore(resources, ModelRegistry(resources))


JobService = Annotated[Jobs, Depends(get_jobs)]
DraftService = Annotated[Drafts, Depends(get_drafts)]
SignIn = Annotated[Household | None, Depends(get_household)]
ModelService = Annotated[ModelRegistry, Depends(get_models)]
LibraryService = Annotated[Library, Depends(get_library)]
PreferenceService = Annotated[PreferenceStore, Depends(get_preferences)]

PageCursor = Annotated[
    str | None, Query(max_length=MAX_CURSOR, description="`next_cursor` of the page before")
]
PageLimit = Annotated[int, Query(ge=1, le=100)]
