from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse


class InvalidRequestError(ValueError):
    """Request-level validation failure that should become an HTTP 400."""


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(InvalidRequestError)
    async def _handle_invalid_request(request: Request, exc: InvalidRequestError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})
