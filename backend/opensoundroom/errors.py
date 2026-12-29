"""Errors a service raises and the API answers, without any web framework import.

Provenance: the shape of OpenPapers' backend/openpapers/errors.py (commit 18bf766).
"""

from __future__ import annotations

from typing import Literal

ErrorCode = Literal[
    "not_ready",
    "busy",
    "queue_full",
    "token_required",
    "bad_params",
    "not_found",
    "idempotency_conflict",
    "job_not_finished",
    "licence_not_accepted",
    "licence_changed",
    "download_running",
    "no_space",
    "source_not_set_up",
    "source_rate_limited",
    "source_unavailable",
    "page_only",
    "draft_changed",
    "draft_closed",
    "too_many_drafts",
    "wrong_passphrase",
    "too_many_attempts",
    "sign_in_off",
]


class SoundError(Exception):
    """A refused request: an HTTP status, a stable code and a sentence for a person.

    ``field`` names the parameter that was refused. The message never quotes the input: a prompt or
    a search is nobody else's business.
    """

    def __init__(
        self,
        status: int,
        code: ErrorCode,
        message: str,
        *,
        field: str | None = None,
        retry_after: int | None = None,
    ) -> None:
        super().__init__(status, code, message)
        self.status = status
        self.code = code
        self.message = message
        self.field = field
        self.retry_after = retry_after


def not_ready() -> SoundError:
    """The part behind this route is not built or not set up yet."""
    return SoundError(503, "not_ready", "This part of the app is not ready.", retry_after=60)


def busy() -> SoundError:
    """A bounded resource is full."""
    return SoundError(503, "busy", "The app is busy. Try again shortly.", retry_after=5)


def not_found() -> SoundError:
    """No such thing, or not any more."""
    return SoundError(404, "not_found", "That is not here.")


def token_required() -> SoundError:
    """No token or a wrong one: the two answer the same."""
    return SoundError(401, "token_required", "A valid access token is needed.")


def bad_params(message: str, field: str | None = None) -> SoundError:
    """A value that cannot be used, or that the chosen model does not take."""
    return SoundError(422, "bad_params", message, field=field)
