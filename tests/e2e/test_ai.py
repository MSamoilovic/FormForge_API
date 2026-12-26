"""AI routes: JWT required, per-user rate limit, and handling of the model's
output. The AI provider is replaced by a fake: tests never call it."""

import json
from collections.abc import Iterator

import httpx
import pytest

from app.api.ai_schema import MAX_PROMPT_LENGTH
from app.api.deps import get_ai_service
from app.api.v1.ai import ai_limiter
from app.main import app
from tests.e2e.conftest import MakeAPIKey, RegisteredUser, SetRole
from tests.support import FakeCompletions, ai_service_with_fake_model

URL = "/api/ai/generate-form-from-text"
PROMPT = {"prompt": "A contact form with name and email"}

GENERATED_FORM = {
    "name": "Contact",
    "fields": [
        {"id": "full_name", "type": "text", "label": "Name"},
        {"id": "email", "type": "email", "label": "Email"},
    ],
}


@pytest.fixture
def ai() -> Iterator[FakeCompletions]:
    """A real AIService (prompt, parsing, errors) with a fake model client.
    Set `ai.reply` to what the model should answer (or raise)."""
    service, completions = ai_service_with_fake_model(json.dumps(GENERATED_FORM))
    app.dependency_overrides[get_ai_service] = lambda: service
    ai_limiter.reset()
    yield completions
    app.dependency_overrides.pop(get_ai_service, None)
    ai_limiter.reset()


async def test_generates_a_form(
    client: httpx.AsyncClient, owner: RegisteredUser, ai: FakeCompletions
):
    r = await client.post(URL, json=PROMPT, headers=owner.headers)

    assert r.status_code == 200, r.text
    body = r.json()
    assert body["name"] == "Contact"
    assert [f["id"] for f in body["fields"]] == ["full_name", "email"]
    system, user = ai.calls[0]["messages"]
    assert user == {"role": "user", "content": PROMPT["prompt"]}
    assert '"fields"' in system["content"]  # the form JSON schema is in the prompt


async def test_requires_a_jwt(
    client: httpx.AsyncClient,
    owner: RegisteredUser,
    make_api_key: MakeAPIKey,
    ai: FakeCompletions,
):
    r = await client.post(URL, json=PROMPT)
    assert r.status_code == 401

    key = await make_api_key(owner, "read", "write")
    r = await client.post(URL, json=PROMPT, headers={"X-API-Key": key["key"]})
    assert r.status_code == 401
    assert ai.calls == []


async def test_viewer_cannot_generate_forms(
    client: httpx.AsyncClient,
    owner: RegisteredUser,
    ai: FakeCompletions,
    set_role: SetRole,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(ai_limiter, "limit", 1)
    await set_role(owner, "viewer")
    r = await client.post(URL, json=PROMPT, headers=owner.headers)
    assert r.status_code == 403
    assert "role" in r.json()["detail"]
    assert ai.calls == []

    # The refused request didn't use up the user's budget.
    await set_role(owner, "form_creator")
    r = await client.post(URL, json=PROMPT, headers=owner.headers)
    assert r.status_code == 200


async def test_rate_limit_is_per_user(
    client: httpx.AsyncClient,
    owner: RegisteredUser,
    other: RegisteredUser,
    ai: FakeCompletions,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(ai_limiter, "limit", 2)

    for _ in range(2):
        r = await client.post(URL, json=PROMPT, headers=owner.headers)
        assert r.status_code == 200

    r = await client.post(URL, json=PROMPT, headers=owner.headers)
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) >= 1
    assert len(ai.calls) == 2  # the limited request never reached the model

    r = await client.post(URL, json=PROMPT, headers=other.headers)
    assert r.status_code == 200


@pytest.mark.parametrize(
    ("reply", "detail"),
    [
        (RuntimeError("provider down"), "Could not get a response from the AI model."),
        ("this is not json", "AI failed to generate valid JSON."),
        (
            json.dumps({"name": "No fields"}),
            "AI response did not match the required form schema.",
        ),
    ],
    ids=["provider-error", "invalid-json", "schema-mismatch"],
)
async def test_bad_ai_output_is_a_502(
    client: httpx.AsyncClient,
    owner: RegisteredUser,
    ai: FakeCompletions,
    reply: str | Exception,
    detail: str,
):
    ai.reply = reply
    r = await client.post(URL, json=PROMPT, headers=owner.headers)
    assert r.status_code == 502
    assert r.json() == {"detail": detail}


@pytest.mark.parametrize(
    "prompt", ["", "x" * (MAX_PROMPT_LENGTH + 1)], ids=["empty", "too-long"]
)
async def test_prompt_length_is_limited(
    client: httpx.AsyncClient, owner: RegisteredUser, ai: FakeCompletions, prompt: str
):
    r = await client.post(URL, json={"prompt": prompt}, headers=owner.headers)
    assert r.status_code == 422
    assert ai.calls == []
