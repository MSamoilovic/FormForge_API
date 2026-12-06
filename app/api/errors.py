"""Maps application errors to HTTP responses."""

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.application.errors import (
    ApplicationError,
    NotFoundError,
    PermissionDeniedError,
)

_STATUS_BY_ERROR: dict[type[ApplicationError], int] = {
    NotFoundError: status.HTTP_404_NOT_FOUND,
    PermissionDeniedError: status.HTTP_403_FORBIDDEN,
}


async def _application_error_handler(
    request: Request, exc: ApplicationError
) -> JSONResponse:
    # Same body shape as FastAPI's HTTPException handler: {"detail": ...}.
    for error_type, status_code in _STATUS_BY_ERROR.items():
        if isinstance(exc, error_type):
            return JSONResponse(
                status_code=status_code, content={"detail": exc.message}
            )
    # An error type without a mapping is a bug: don't leak its message.
    raise exc


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApplicationError, _application_error_handler)
