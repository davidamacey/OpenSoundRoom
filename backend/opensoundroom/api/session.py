"""`/api/session`: the web page's optional sign-in. Only the page's server calls it.

The handlers are not ``async``: checking a passphrase takes time and runs on a thread.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Header, Response

from ..errors import SoundError
from ..schemas.session import SessionStarted, SessionState, SignInRequest
from ..services.signin import MAX_AGE_S
from .deps import SignIn, refusals, require_token

router = APIRouter(prefix="/api/session", tags=["page"], dependencies=[Depends(require_token)])

Token = Annotated[str | None, Header(alias="X-OpenSoundRoom-Session")]
Client = Annotated[str, Header(alias="X-OpenSoundRoom-Client")]


@router.get("", responses=refusals())
def read_session(household: SignIn, response: Response, token: Token = None) -> SessionState:
    """Whether a passphrase is set, and whether this session is one of it."""
    response.headers["Cache-Control"] = "no-store"
    if household is None:
        return SessionState(required=False, signed_in=True)
    return SessionState(required=True, signed_in=household.signed_in(token or ""))


@router.post("", responses=refusals(401, 409, 429))
def start_session(
    household: SignIn, response: Response, request: SignInRequest, client: Client = ""
) -> SessionStarted:
    """A session for the right passphrase. `client` is the visitor's address, for the limits."""
    if household is None:
        raise SoundError(409, "sign_in_off", "Sign-in is not turned on.")
    token = household.sign_in(request.passphrase.get_secret_value(), client)
    response.headers["Cache-Control"] = "no-store"
    return SessionStarted(token=token, max_age_s=MAX_AGE_S)


@router.delete("", status_code=204, responses=refusals())
def end_session(household: SignIn, token: Token = None) -> None:
    """Sign out."""
    if household is not None and token:
        household.sign_out(token)
