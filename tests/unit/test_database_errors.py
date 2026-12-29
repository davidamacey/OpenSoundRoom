"""What an error of PostgreSQL may say in a log: which one it is, never the values."""

from __future__ import annotations

import traceback
from typing import Any

from psycopg import OperationalError, errors
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.pool import NullPool

from opensoundroom.db.session import keep_values_out

PROMPT = "a door that nobody should read about"


class Connection:
    """A psycopg connection whose every statement fails."""

    autocommit = False
    closed = False
    broken = False

    def __init__(self, error: Exception) -> None:
        self.error = error

    def cursor(self, *_: Any, **__: Any) -> Connection:
        return self

    def execute(self, *_: Any) -> None:
        raise self.error

    def rollback(self) -> None:
        return

    def close(self) -> None:
        return


def logged(error: Exception) -> str:
    """The traceback of a statement that fails with this error, as a log has it."""
    engine = create_engine(
        "postgresql+psycopg://",
        creator=lambda: Connection(error),
        poolclass=NullPool,
        use_native_hstore=False,
        _initialize=False,
    )
    keep_values_out(engine)
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except DBAPIError:
        return traceback.format_exc()
    raise AssertionError("the statement did not fail")


def test_the_excerpt_of_a_value_is_not_logged() -> None:
    message = f'unsupported Unicode escape\nCONTEXT:  JSON data, line 1: {{"prompt": "{PROMPT}'
    said = logged(errors.UntranslatableCharacter(message))

    assert PROMPT not in said
    assert "UntranslatableCharacter" in said
    assert "SQLSTATE 22P05" in said


def test_the_row_a_constraint_refused_is_not_logged() -> None:
    message = f'violates "ck_jobs_queue"\nDETAIL:  Failing row contains (1, {PROMPT}).'
    said = logged(errors.CheckViolation(message))

    assert PROMPT not in said
    assert "SQLSTATE 23514" in said


def test_why_there_is_no_connection_is_still_said() -> None:
    assert "connection refused" in logged(OperationalError("connection refused"))
