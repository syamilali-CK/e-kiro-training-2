"""Exception handlers: uniform validation errors and a generic 500 that leaks nothing."""

import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

logger = logging.getLogger(__name__)


def _field(loc: tuple) -> str:
    parts = [str(p) for p in loc]
    if parts and parts[0] in ("body", "query", "path", "header", "cookie"):
        parts = parts[1:]
    return ".".join(parts)


def _message(msg: str) -> str:
    return msg.removeprefix("Value error, ")


async def validation_error_handler(request: Request, exc: RequestValidationError):
    # Only field path and message are returned; submitted values are never echoed.
    errors = [
        {"field": _field(tuple(e["loc"])), "message": _message(str(e["msg"]))}
        for e in exc.errors()
    ]
    return JSONResponse(
        status_code=422, content={"detail": "Validation failed", "errors": errors}
    )


async def unhandled_error_handler(request: Request, exc: Exception):
    request_id = uuid.uuid4().hex
    # Exception type and request id only: no message, traceback or request data.
    logger.error(
        "event=unhandled_error exception=%s request_id=%s", type(exc).__name__, request_id
    )
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
        headers={"X-Request-ID": request_id},
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(RequestValidationError, validation_error_handler)
    app.add_exception_handler(Exception, unhandled_error_handler)
