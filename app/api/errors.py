"""Maps application errors to HTTP responses."""

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from app.application.errors import (
    AIServiceError,
    ApplicationError,
    BusinessRuleError,
    ConflictError,
    InvalidCredentialsError,
    InvalidTokenError,
    NotFoundError,
    PermissionDeniedError,
)

# Status codes match what the API returned before these errors existed, so
# the contract is unchanged (a ConflictError would be a 409 in a new API).
_RESPONSE_BY_ERROR: dict[type[ApplicationError], tuple[int, dict[str, str] | None]] = {
    NotFoundError: (status.HTTP_404_NOT_FOUND, None),
    PermissionDeniedError: (status.HTTP_403_FORBIDDEN, None),
    ConflictError: (status.HTTP_400_BAD_REQUEST, None),
    BusinessRuleError: (status.HTTP_400_BAD_REQUEST, None),
    InvalidCredentialsError: (
        status.HTTP_401_UNAUTHORIZED,
        {"WWW-Authenticate": "Bearer"},
    ),
    InvalidTokenError: (status.HTTP_401_UNAUTHORIZED, None),
    AIServiceError: (status.HTTP_502_BAD_GATEWAY, None),
}


async def _application_error_handler(
    request: Request, exc: ApplicationError
) -> JSONResponse:
    # Same body shape as FastAPI's HTTPException handler: {"detail": ...}.
    for error_type, (status_code, headers) in _RESPONSE_BY_ERROR.items():
        if isinstance(exc, error_type):
            return JSONResponse(
                status_code=status_code,
                content={"detail": exc.message},
                headers=headers,
            )
    # An error type without a mapping is a bug: don't leak its message.
    raise exc


def register_exception_handlers(app: FastAPI) -> None:
    app.add_exception_handler(ApplicationError, _application_error_handler)
