"""Page cursors of the history: the time and public id of the last job shown.

They hold nothing secret and are only ever compared, so they are not signed.
"""

from __future__ import annotations

import base64
import binascii
import json
import uuid
from datetime import datetime

from .errors import bad_params
from .repositories.jobs import After


def encode(after: After) -> str:
    """The cursor after a job."""
    body = json.dumps([after.created_at.isoformat(), str(after.public_id)])
    return base64.urlsafe_b64encode(body.encode()).decode().rstrip("=")


def decode(cursor: str) -> After:
    """The job a cursor names; 422 for text that is no cursor."""
    try:
        raw = base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4))
        created_at, public_id = json.loads(raw)
        return After(datetime.fromisoformat(created_at), uuid.UUID(public_id))
    except (AttributeError, TypeError, ValueError, binascii.Error):
        raise bad_params("That page cursor is not valid.", "cursor") from None
