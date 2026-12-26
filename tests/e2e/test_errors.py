"""Error responses of the real app: an unhandled exception is a JSON 500
that still carries CORS headers, so a browser client can read it."""

from collections.abc import Iterator

import httpx
import pytest

from app.api.deps import get_form_queries
from app.application.errors import ApplicationError
from app.core.error_middleware import INTERNAL_ERROR_DETAIL
from app.main import app

ORIGIN = {"Origin": "http://localhost:4200"}


class UnmappedError(ApplicationError):
    """An application error with no entry in app/api/errors.py (a bug)."""


@pytest.fixture
def failing_form_queries() -> Iterator[list[Exception]]:
    """Make GET /api/forms/{id} raise the exception put in the list."""
    errors: list[Exception] = []

    def broken():
        raise errors[0]

    app.dependency_overrides[get_form_queries] = broken
    yield errors
    app.dependency_overrides.pop(get_form_queries, None)


@pytest.mark.parametrize(
    "error",
    [RuntimeError("database password=hunter2"), UnmappedError("internal detail")],
    ids=["unhandled-exception", "unmapped-application-error"],
)
async def test_unexpected_error_is_a_json_500_with_cors(
    client: httpx.AsyncClient, failing_form_queries: list[Exception], error
):
    failing_form_queries.append(error)
    r = await client.get("/api/forms/1", headers=ORIGIN)

    assert r.status_code == 500
    assert r.json() == {"detail": INTERNAL_ERROR_DETAIL}
    assert str(error) not in r.text
    assert r.headers["access-control-allow-origin"] == ORIGIN["Origin"]


async def test_known_errors_keep_their_status_and_cors(client: httpx.AsyncClient):
    r = await client.get("/api/forms/999999999", headers=ORIGIN)
    assert r.status_code == 404
    assert r.json() == {"detail": "Form not found"}
    assert r.headers["access-control-allow-origin"] == ORIGIN["Origin"]
