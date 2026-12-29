"""The web page's sign-in."""

from __future__ import annotations

from pydantic import BaseModel, Field, SecretStr

from .common import Given

MAX_PASSPHRASE_CHARS = 200


class SignInRequest(Given):
    """The household passphrase."""

    passphrase: SecretStr = Field(min_length=1, max_length=MAX_PASSPHRASE_CHARS)


class SessionState(BaseModel):
    """What the page's server asks about a visitor."""

    required: bool = Field(description="A passphrase is set")
    signed_in: bool = Field(description="True also when none is required")


class SessionStarted(BaseModel):
    """A new session: the page's server keeps the token in a cookie."""

    token: str
    max_age_s: int
