"""The database address, the bounded pool and its sessions.

The pool never overflows: a request that waits longer than ``db_pool_timeout_s`` gets
``sqlalchemy.exc.TimeoutError``, which the API answers as 503. An engine belongs to one event
loop, so a task that runs its own loop builds one and disposes of it.

Provenance: copied from OpenPapers' backend/openpapers/db/session.py (commit 18bf766).
"""

from __future__ import annotations

from sqlalchemy import URL, Engine, event
from sqlalchemy.engine import ExceptionContext
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from ..settings import Settings

CONNECT_TIMEOUT_S = 3


def database_url(settings: Settings) -> URL:
    """The psycopg 3 URL of the database; printing it hides the password."""
    password = settings.db_password
    return URL.create(
        "postgresql+psycopg",
        username=settings.db_user,
        password=password.get_secret_value() if password else None,
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
    )


def _name_only(context: ExceptionContext) -> None:
    code = getattr(context.original_exception, "sqlstate", None)
    if code is None:
        # Not the server's answer to a statement: for example, there is no connection.
        return
    said = f"{type(context.original_exception).__name__} (SQLSTATE {code})"
    context.original_exception.args = (said,)
    if context.sqlalchemy_exception is not None:
        context.sqlalchemy_exception.args = (said,)


def keep_values_out(engine: Engine) -> None:
    """An error the server answered says which one it is and no more: PostgreSQL's DETAIL and
    CONTEXT lines quote the row or the value, and so a prompt, and ``hide_parameters`` does not
    cover them."""
    event.listen(engine, "handle_error", _name_only)


def create_engine(settings: Settings, *, statement_timeout_ms: int | None = None) -> AsyncEngine:
    """A pooled engine; it connects on first use.

    ``statement_timeout_ms`` replaces the request path's limit, for work that may run longer.
    """
    timeout_ms = statement_timeout_ms or settings.db_statement_timeout_ms
    engine = create_async_engine(
        database_url(settings),
        pool_size=settings.db_pool_size,
        max_overflow=0,
        pool_timeout=settings.db_pool_timeout_s,
        pool_pre_ping=True,
        hide_parameters=True,
        connect_args={
            "connect_timeout": CONNECT_TIMEOUT_S,
            "options": f"-c statement_timeout={timeout_ms}",
        },
    )
    keep_values_out(engine.sync_engine)
    return engine


def session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    """Sessions whose objects stay readable after a commit."""
    return async_sessionmaker(engine, expire_on_commit=False)
