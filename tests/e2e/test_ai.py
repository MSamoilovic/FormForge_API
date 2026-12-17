"""AI routes: JWT required, per-user rate limit, and handling of the model's
output. The AI provider is replaced by a fake: tests never call it."""

import json
from collections.abc import Iterator

import httpx
import pytest

from app.api.deps import get_ai_service
from app.api.v1.ai import ai_limiter
from app.main import app
from tests.e2e.conftest import MakeAPIKey, RegisteredUser, SetRole

URL = "/api/ai/generate-form-from-text"
PROMPT = {"prompt": "A contact form with name and email"}

GENERATED_FORM = {
    "name": "Contact",
    "fields": [
        {"id": "full_name", "type": "text", "label": "Name"},
        {"id": "email", "type": "email", "label": "Email"},
    ],
}


class FakeAIService:
    def __init__(self) -> None:
        self.reply: str | Exception = json.dumps(GENERATED_FORM)
        self.prompts: list[tuple[str, str]] = []

    async def generate_json_from_prompt(
        self, system_prompt: str, user_prompt: str
    ) -> str:
        self.prompts.append((system_prompt, user_prompt))
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


@pytest.fixture
def ai() -> Iterator[FakeAIService]:
    fake = FakeAIService()
    app.dependency_overrides[get_ai_service] = lambda: fake
    ai_limiter.reset()
    yield fake
    app.dependency_overrides.pop(get_ai_service, None)
    ai_limiter.reset()


async def test_generates_a_form(
    client: httpx.AsyncClient, owner: RegisteredUser, ai: FakeAIService
):
    r = await client.post(URL, json=PROMPT, headers=owner.headers)

    assert r.status_code == 200, r.text
    body = r.json()
    assert body["name"] == "Contact"
    assert [f["id"] for f in body["fields"]] == ["full_name", "email"]
    (system_prompt, user_prompt) = ai.prompts[0]
    assert user_prompt == PROMPT["prompt"]
    assert '"fields"' in system_prompt  # the form JSON schema is in the prompt


async def test_requires_a_jwt(
    client: httpx.AsyncClient,
    owner: RegisteredUser,
    make_api_key: MakeAPIKey,
    ai: FakeAIService,
):
    r = await client.post(URL, json=PROMPT)
    assert r.status_code == 401

    key = await make_api_key(owner, "read", "write")
    r = await client.post(URL, json=PROMPT, headers={"X-API-Key": key["key"]})
    assert r.status_code == 401
    assert ai.prompts == []


async def test_viewer_cannot_generate_forms(
    client: httpx.AsyncClient,
    owner: RegisteredUser,
    ai: FakeAIService,
    set_role: SetRole,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(ai_limiter, "limit", 1)
    await set_role(owner, "viewer")
    r = await client.post(URL, json=PROMPT, headers=owner.headers)
    assert r.status_code == 403
    assert "role" in r.json()["detail"]
    assert ai.prompts == []

    # The refused request didn't use up the user's budget.
    await set_role(owner, "form_creator")
    r = await client.post(URL, json=PROMPT, headers=owner.headers)
    assert r.status_code == 200


async def test_rate_limit_is_per_user(
    client: httpx.AsyncClient,
    owner: RegisteredUser,
    other: RegisteredUser,
    ai: FakeAIService,
    monkeypatch: pytest.MonkeyPatch,
):
    monkeypatch.setattr(ai_limiter, "limit", 2)

    for _ in range(2):
        r = await client.post(URL, json=PROMPT, headers=owner.headers)
        assert r.status_code == 200

    r = await client.post(URL, json=PROMPT, headers=owner.headers)
    assert r.status_code == 429
    assert int(r.headers["Retry-After"]) >= 1
    assert len(ai.prompts) == 2  # the limited request never reached the model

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
    ai: FakeAIService,
    reply: str | Exception,
    detail: str,
):
    ai.reply = reply
    r = await client.post(URL, json=PROMPT, headers=owner.headers)
    assert r.status_code == 502
    assert r.json() == {"detail": detail}
