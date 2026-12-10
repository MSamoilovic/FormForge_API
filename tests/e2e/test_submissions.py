"""Submissions: public submitting, reading, CSV export and its filters."""

import csv
import io

import httpx
import pytest

from app.core.config import settings
from tests.e2e.conftest import MakeAPIKey, RegisteredUser

SUBMISSIONS = [
    {"q": '=HYPERLINK("http://x","c")', "n": -5},
    {"q": "  +1+2", "n": 1},
    {"q": "@SUM(A1)", "n": 2},
    {"q": "50% off", "n": 3},
    {"q": "a_b", "n": 4},
    {"q": "axb", "n": 5},
    {"q": "plain", "n": 6, "=evil()": "y"},
]


@pytest.fixture
async def submitted(client: httpx.AsyncClient, form: dict) -> dict:
    """`form` with every entry of SUBMISSIONS submitted to it."""
    for data in SUBMISSIONS:
        r = await client.post(
            f"/api/submissions/{form['id']}/submissions", json={"data": data}
        )
        assert r.status_code == 201, r.text
    return form


def _rows(response: httpx.Response) -> list[list[str]]:
    return list(csv.reader(io.StringIO(response.text)))


async def test_submit_is_public(client: httpx.AsyncClient, form: dict):
    r = await client.post(
        f"/api/submissions/{form['id']}/submissions", json={"data": {"q": "hi"}}
    )
    assert r.status_code == 201
    body = r.json()
    assert body["form_id"] == form["id"]
    assert body["data"] == {"q": "hi"}


async def test_submit_to_missing_form(client: httpx.AsyncClient):
    r = await client.post("/api/submissions/999999/submissions", json={"data": {}})
    assert r.status_code == 404
    assert r.json()["detail"] == "Form not found"


async def test_oversized_submission(client: httpx.AsyncClient, form: dict):
    r = await client.post(
        f"/api/submissions/{form['id']}/submissions",
        json={"data": {"q": "x" * (settings.SUBMISSION_MAX_BYTES + 1)}},
    )
    assert r.status_code == 413


async def test_owner_lists_submissions(
    client: httpx.AsyncClient, owner: RegisteredUser, submitted: dict
):
    r = await client.get(f"/api/submissions/{submitted['id']}", headers=owner.headers)
    assert r.status_code == 200
    assert len(r.json()) == len(SUBMISSIONS)


async def test_list_with_a_read_key(
    client: httpx.AsyncClient,
    owner: RegisteredUser,
    make_api_key: MakeAPIKey,
    submitted: dict,
):
    key = await make_api_key(owner, "read")
    r = await client.get(
        f"/api/submissions/{submitted['id']}", headers={"X-API-Key": key["key"]}
    )
    assert r.status_code == 200


async def test_list_requires_auth(client: httpx.AsyncClient, submitted: dict):
    r = await client.get(f"/api/submissions/{submitted['id']}")
    assert r.status_code in (401, 403)


async def test_another_user_cannot_read_submissions(
    client: httpx.AsyncClient, other: RegisteredUser, submitted: dict
):
    for path in ("", "/export"):
        r = await client.get(
            f"/api/submissions/{submitted['id']}{path}", headers=other.headers
        )
        assert r.status_code == 403, path
        assert r.json()["detail"] == "Not authorized to access this form's submissions"


async def test_csv_export_neutralizes_formulas(
    client: httpx.AsyncClient, owner: RegisteredUser, submitted: dict
):
    r = await client.get(
        f"/api/submissions/{submitted['id']}/export", headers=owner.headers
    )
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    rows = _rows(r)
    header, questions = rows[0], [row[2] for row in rows[1:]]

    assert "'=evil()" in header
    assert {'\'=HYPERLINK("http://x","c")', "'  +1+2", "'@SUM(A1)"} <= set(questions)
    assert "-5" in [row[3] for row in rows[1:]]  # numbers are left alone


@pytest.mark.parametrize(
    ("value", "expected"),
    [("%", ["50% off"]), ("_", ["a_b"])],
    ids=["percent", "underscore"],
)
async def test_export_filter_wildcards_are_literal(
    client: httpx.AsyncClient,
    owner: RegisteredUser,
    submitted: dict,
    value: str,
    expected: list[str],
):
    r = await client.get(
        f"/api/submissions/{submitted['id']}/export",
        params={"q": value},
        headers=owner.headers,
    )
    assert [row[2] for row in _rows(r)[1:]] == expected


async def test_export_ignores_params_that_are_not_fields(
    client: httpx.AsyncClient, owner: RegisteredUser, submitted: dict
):
    r = await client.get(
        f"/api/submissions/{submitted['id']}/export",
        params={"not_a_field": "zzz"},
        headers=owner.headers,
    )
    assert r.status_code == 200
    assert len(_rows(r)) == len(SUBMISSIONS) + 1


async def test_export_with_no_matches(
    client: httpx.AsyncClient, owner: RegisteredUser, submitted: dict
):
    r = await client.get(
        f"/api/submissions/{submitted['id']}/export",
        params={"q": "no-such-value"},
        headers=owner.headers,
    )
    assert r.status_code == 404
    assert r.json()["detail"] == "No submissions found for the given criteria."
