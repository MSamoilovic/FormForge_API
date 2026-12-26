"""
ASGI middleware that turns an unhandled exception into a JSON 500.

Known errors never get here: `HTTPException` and the mapped application
errors are answered by FastAPI's exception handlers further in. What's left
(a bug, a database outage, an `ApplicationError` without a mapping in
`app/api/errors.py`) would otherwise reach Starlette's `ServerErrorMiddleware`,
which sits outside every user middleware: its plain-text 500 carries no CORS
headers, so a browser client sees a CORS failure instead of the error.

Add this middleware *before* `CORSMiddleware` (the last one added is the
outermost), so the 500 it sends passes through CORS on the way out.
"""

import logging

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

logger = logging.getLogger(__name__)

# The exception's own message may hold internal details: never send it.
INTERNAL_ERROR_DETAIL = "Internal server error"


class UnhandledErrorMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        response_started = False

        async def tracking_send(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, receive, tracking_send)
        except Exception:
            logger.exception("Unhandled error in %s %s", scope["method"], scope["path"])
            if response_started:
                # Too late for a new response: let the server abort it.
                raise
            response = JSONResponse({"detail": INTERNAL_ERROR_DETAIL}, status_code=500)
            await response(scope, receive, send)
