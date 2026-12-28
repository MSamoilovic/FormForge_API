"""JSONB refuses some input that JSON parsers accept: a 400, not a 500."""

import httpx
import pytest

from tests.e2e.conftest import RegisteredUser

JSON = {"Content-Type": "application/json"}
# Raw JSON values: httpx's own encoder won't produce NaN.
UNSTORABLE = [r'"a\u0000b"', r'"\ud800"', "NaN"]


@pytest.mark.parametrize("value", UNSTORABLE)
async def test_unstorable_submission(client: httpx.AsyncClient, form: dict, value: str):
    r = await client.post(
        f"/api/submissions/{form['id']}/submissions",
        content=f'{{"data": {{"q": {value}}}}}',
        headers=JSON,
    )
    assert r.status_code == 400, r.text


@pytest.mark.parametrize("value", UNSTORABLE)
async def test_unstorable_form(
    client: httpx.AsyncClient, owner: RegisteredUser, form: dict, value: str
):
    fields = (
        '[{"id": "q", "type": "select", "label": "Q", '
        f'"options": [{{"label": "A", "value": {value}}}]}}]'
    )
    body = f'{{"name": "F", "fields": {fields}}}'
    headers = owner.headers | JSON

    r = await client.post("/api/forms", content=body, headers=headers)
    assert r.status_code == 400, r.text
    r = await client.put(f"/api/forms/{form['id']}", content=body, headers=headers)
    assert r.status_code == 400, r.text
