"""UnhandledErrorMiddleware on a minimal Starlette app."""

import logging

import httpx
import pytest
from starlette.applications import Starlette
from starlette.responses import PlainTextResponse, StreamingResponse
from starlette.routing import Route

from app.core.error_middleware import INTERNAL_ERROR_DETAIL, UnhandledErrorMiddleware

SECRET = "password=hunter2 in an internal message"


async def boom(request):
    raise RuntimeError(SECRET)


async def ok(request):
    return PlainTextResponse("fine", status_code=201)


async def boom_mid_stream(request):
    async def body():
        yield b"partial"
        raise RuntimeError(SECRET)

    return StreamingResponse(body())


def _client(raise_app_exceptions: bool = True) -> httpx.AsyncClient:
    app = Starlette(
        routes=[
            Route("/boom", boom, methods=["POST"]),
            Route("/ok", ok),
            Route("/stream", boom_mid_stream),
        ]
    )
    app.add_middleware(UnhandledErrorMiddleware)
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=raise_app_exceptions)
    return httpx.AsyncClient(transport=transport, base_url="http://test")


async def test_unhandled_error_becomes_a_json_500(caplog: pytest.LogCaptureFixture):
    with caplog.at_level(logging.ERROR, logger="app.core.error_middleware"):
        async with _client() as client:
            r = await client.post("/boom")

    assert r.status_code == 500
    assert r.headers["content-type"] == "application/json"
    assert r.json() == {"detail": INTERNAL_ERROR_DETAIL}
    assert SECRET not in r.text

    (record,) = caplog.records
    assert record.getMessage() == "Unhandled error in POST /boom"
    assert record.exc_info is not None  # the traceback is logged
    assert isinstance(record.exc_info[1], RuntimeError)


async def test_normal_responses_pass_through(caplog: pytest.LogCaptureFixture):
    async with _client() as client:
        r = await client.get("/ok")
    assert (r.status_code, r.text) == (201, "fine")
    assert caplog.records == []


async def test_error_after_the_response_started_is_reraised():
    # Headers are already sent: a second response would be invalid, so the
    # error goes on to the server, which aborts the response.
    async with _client() as client:
        with pytest.raises(RuntimeError, match="hunter2"):
            await client.get("/stream")
