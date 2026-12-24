"""
Errors raised by application handlers.

Handlers don't know about HTTP: they raise these, and the API layer maps
them to status codes (`app/api/errors.py`). The message becomes the
response's `detail`, so keep it safe to show to the client.
"""


class ApplicationError(Exception):
    """Base class for errors a handler reports to its caller."""

    def __init__(self, message: str):
        super().__init__(message)
        self.message = message


class NotFoundError(ApplicationError):
    """The requested resource does not exist."""


class PermissionDeniedError(ApplicationError):
    """The actor is not allowed to perform the operation."""


class ConflictError(ApplicationError):
    """The operation would duplicate something that must be unique."""


class BusinessRuleError(ApplicationError):
    """The request is well-formed but a business rule forbids it."""


class InvalidCredentialsError(ApplicationError):
    """Login with a wrong identifier or password."""


class InvalidTokenError(ApplicationError):
    """A token is malformed, expired, of the wrong type or for an unusable user."""


class AIServiceError(ApplicationError):
    """The AI model could not be reached or gave an unusable answer."""
