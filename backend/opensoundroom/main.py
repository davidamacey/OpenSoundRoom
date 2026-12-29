"""The FastAPI application.

Provenance: the shape of OpenPapers' backend/openpapers/main.py (commit 18bf766).
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, nullcontext
from typing import cast, get_args

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from fastapi.routing import APIRoute
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.exc import TimeoutError as PoolTimeout

from . import APP_NAME, __version__
from .api import health, page, session, v1
from .errors import SoundError, bad_params, busy
from .queue import QueueUnavailable
from .resources import Resources, build_resources
from .schemas.common import ErrorBody
from .schemas.operations import OperationId
from .settings import Settings

log = logging.getLogger(__name__)


def _answer(error: SoundError) -> JSONResponse:
    headers = {} if error.retry_after is None else {"Retry-After": str(error.retry_after)}
    body = ErrorBody(code=error.code, message=error.message, field=error.field)
    return JSONResponse(body.model_dump(), status_code=error.status, headers=headers)


async def _refused(_request: Request, raised: Exception) -> JSONResponse:
    # The handler is registered for this class alone.
    return _answer(cast("SoundError", raised))


async def _invalid(_request: Request, raised: Exception) -> JSONResponse:
    """The first problem, by the parameter's name; never the value, which may be a prompt."""
    first = cast("RequestValidationError", raised).errors()[0]
    # ("body", "music", "params", "bpm") is `params.bpm` to a caller.
    path = [str(part) for part in first["loc"][1:]]
    if first["loc"][0] == "body" and path and path[0] in get_args(OperationId):
        path = path[1:]
    if first["type"] in {"union_tag_invalid", "union_tag_not_found"}:
        # This message would quote the input.
        known = ", ".join(get_args(OperationId))
        return _answer(bad_params(f"operation must be one of: {known}", "operation"))
    return _answer(bad_params(first["msg"], ".".join(path) or None))


async def _no_connection(_request: Request, _raised: Exception) -> JSONResponse:
    return _answer(busy())


async def _database_failed(request: Request, raised: Exception) -> Response:
    """Only the kind is logged: the text of a database error may quote what was stored."""
    log.error("the database failed: %s", type(raised).__name__)
    if isinstance(raised, OperationalError):
        # It is away, starting, or took too long.
        return await _no_connection(request, raised)
    return PlainTextResponse("Internal Server Error", status_code=500)


def _operation_id(route: APIRoute) -> str:
    return route.name


def create_app(settings: Settings | None = None, resources: Resources | None = None) -> FastAPI:
    """Build the application. The settings are read at start and a bad one stops the start.

    ``resources`` replaces the real clients (the tests).
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        current = resources.settings if resources else settings or Settings()
        if current.api_token is None or not current.api_token.get_secret_value():
            raise RuntimeError("no access token: run setup-opensoundroom.sh")
        logging.basicConfig(
            level=current.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s"
        )
        # httpx logs every request at INFO, addresses and search words included.
        logging.getLogger("httpx").setLevel(logging.WARNING)
        # Query strings hold search words; this holds however the server was started.
        logging.getLogger("uvicorn.access").disabled = True
        async with nullcontext(resources) if resources else build_resources(current) as built:
            app.state.resources = built
            yield

    app = FastAPI(
        title=APP_NAME,
        version=__version__,
        lifespan=lifespan,
        generate_unique_id_function=_operation_id,
    )
    app.add_exception_handler(SoundError, _refused)
    app.add_exception_handler(RequestValidationError, _invalid)
    app.add_exception_handler(PoolTimeout, _no_connection)
    app.add_exception_handler(SQLAlchemyError, _database_failed)
    app.add_exception_handler(QueueUnavailable, _no_connection)
    for router in (health.router, v1.router, page.router, session.router):
        app.include_router(router)
    return app
