"""
ASGI middleware that caps the request body size for selected routes.

FastAPI reads the body before it resolves dependencies, so the cap has to be
enforced at the ASGI level. A declared `Content-Length` above the limit is
rejected right away; otherwise the incoming stream is counted and reading stops
as soon as it crosses the limit (this also covers chunked uploads).
"""

import re

from fastapi import HTTPException, status
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

_LIMITED_METHODS = {"POST", "PUT", "PATCH"}


def _too_large(max_bytes: int) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
        detail=f"Request body exceeds the {max_bytes} byte limit.",
    )


class BodySizeLimitMiddleware:
    def __init__(self, app: ASGIApp, *, max_bytes: int, path_pattern: str):
        self.app = app
        self.max_bytes = max_bytes
        self.path_re = re.compile(path_pattern)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if (
            scope["type"] != "http"
            or scope["method"] not in _LIMITED_METHODS
            or not self.path_re.fullmatch(scope["path"])
        ):
            await self.app(scope, receive, send)
            return

        content_length = dict(scope["headers"]).get(b"content-length")
        if content_length is not None:
            try:
                declared = int(content_length)
            except ValueError:
                declared = None
            if declared is None or declared > self.max_bytes:
                exc = (
                    _too_large(self.max_bytes)
                    if declared is not None
                    else HTTPException(400, "Invalid Content-Length header.")
                )
                response = JSONResponse(
                    {"detail": exc.detail}, status_code=exc.status_code
                )
                await response(scope, receive, send)
                return

        received = 0

        async def limited_receive() -> Message:
            nonlocal received
            message = await receive()
            if message["type"] == "http.request":
                received += len(message.get("body", b""))
                if received > self.max_bytes:
                    # FastAPI re-raises HTTPException from body parsing, so this
                    # surfaces as a regular 413 response.
                    raise _too_large(self.max_bytes)
            return message

        await self.app(scope, limited_receive, send)
