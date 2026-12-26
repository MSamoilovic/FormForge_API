"""AIService: what it sends to the OpenAI-compatible client and what it returns."""

import json
from types import SimpleNamespace

import pytest

from app.application.errors import AIServiceError
from app.application.services.ai_service import (
    DUPLICATE_FIELD_IDS,
    FORM_GENERATION_EXAMPLE,
    FORM_GENERATION_PROMPT,
    INVALID_JSON,
    NO_API_KEY,
    NO_RESPONSE,
    SCHEMA_MISMATCH,
    AIService,
)
from app.core.config import settings
from app.domain.form_definition import FormDefinition
from tests.support import ai_service_with_fake_model

GENERATED_FORM = {
    "name": "Contact",
    "fields": [
        {"id": "full_name", "type": "text", "label": "Name"},
        {"id": "email", "type": "email", "label": "Email"},
    ],
}


async def test_generate_response_sends_the_prompt():
    service, completions = ai_service_with_fake_model("Hello!")

    assert await service.generate_response("Hi") == "Hello!"
    assert completions.calls == [
        {"model": service.model, "messages": [{"role": "user", "content": "Hi"}]}
    ]


async def test_generate_json_asks_for_a_json_object():
    service, completions = ai_service_with_fake_model('{"name": "x"}')

    result = await service.generate_json_from_prompt(
        system_prompt="Be a form builder", user_prompt="A contact form"
    )

    assert result == '{"name": "x"}'
    (call,) = completions.calls
    assert call["model"] == service.model
    assert call["messages"] == [
        {"role": "system", "content": "Be a form builder"},
        {"role": "user", "content": "A contact form"},
    ]
    assert call["response_format"] == {"type": "json_object"}


async def test_generate_form_returns_a_form_definition():
    service, completions = ai_service_with_fake_model(json.dumps(GENERATED_FORM))

    form = await service.generate_form("A contact form with name and email")

    assert isinstance(form, FormDefinition)
    assert form.name == "Contact"
    assert [f.id for f in form.fields] == ["full_name", "email"]
    (call,) = completions.calls
    assert call["messages"] == [
        {"role": "system", "content": FORM_GENERATION_PROMPT},
        {"role": "user", "content": "A contact form with name and email"},
    ]
    assert call["response_format"] == {"type": "json_object"}


def test_form_generation_prompt_contains_the_schema_and_the_example():
    schema = json.dumps(FormDefinition.model_json_schema(), separators=(",", ":"))
    example = json.dumps(FORM_GENERATION_EXAMPLE, separators=(",", ":"))
    assert schema in FORM_GENERATION_PROMPT
    assert example in FORM_GENERATION_PROMPT


def test_form_generation_example_is_a_valid_form():
    """The example teaches the model the expected shape, so it must follow
    the same rules its answers are held to."""
    form = FormDefinition.model_validate(FORM_GENERATION_EXAMPLE)

    ids = [f.id for f in form.fields]
    assert len(ids) == len(set(ids))
    for rule in form.rules or []:
        assert {c.fieldId for c in rule.conditions} <= set(ids)
        assert {a.targetFieldId for a in rule.actions} <= set(ids)
    for field in form.fields:
        for validation in field.validations or []:
            assert set(validation) == {"type", "value", "message"}


async def test_generate_form_rejects_duplicate_field_ids():
    form = {
        "name": "Twice",
        "fields": [
            {"id": "email", "type": "email", "label": "Email"},
            {"id": "email", "type": "email", "label": "Email again"},
        ],
    }
    service, _ = ai_service_with_fake_model(json.dumps(form))

    with pytest.raises(AIServiceError, match=DUPLICATE_FIELD_IDS):
        await service.generate_form("A form")


@pytest.mark.parametrize(
    ("reply", "message"),
    [
        (RuntimeError("provider down"), NO_RESPONSE),
        ("this is not json", INVALID_JSON),
        (json.dumps({"name": "No fields"}), SCHEMA_MISMATCH),
    ],
    ids=["provider-error", "invalid-json", "schema-mismatch"],
)
async def test_generate_form_failures_are_ai_service_errors(
    reply: str | Exception, message: str
):
    service, _ = ai_service_with_fake_model(reply)

    with pytest.raises(AIServiceError) as exc_info:
        await service.generate_form("A contact form")

    assert exc_info.value.message == message


async def test_generate_response_provider_error_is_an_ai_service_error():
    service, _ = ai_service_with_fake_model(RuntimeError("provider down"))

    with pytest.raises(AIServiceError, match=NO_RESPONSE):
        await service.generate_response("Hi")


def test_without_an_api_key_the_client_gets_a_placeholder(
    monkeypatch: pytest.MonkeyPatch,
):
    """Local providers (Ollama) need no key, and the OpenAI client refuses
    to start without one."""
    monkeypatch.setattr(settings, "AI_API_KEY", None)
    assert AIService().client.api_key == NO_API_KEY

    monkeypatch.setattr(settings, "AI_API_KEY", "real-key")
    assert AIService().client.api_key == "real-key"


async def test_reasoning_effort_is_sent_only_when_set(
    monkeypatch: pytest.MonkeyPatch,
):
    service, completions = ai_service_with_fake_model("Hello!")
    await service.generate_response("Hi")
    assert "reasoning_effort" not in completions.calls[0]

    monkeypatch.setattr(settings, "AI_REASONING_EFFORT", "none")
    service, completions = ai_service_with_fake_model(json.dumps(GENERATED_FORM))
    await service.generate_form("A contact form")
    assert completions.calls[0]["reasoning_effort"] == "none"


@pytest.mark.parametrize(
    "answer",
    [
        SimpleNamespace(choices=[]),
        SimpleNamespace(choices=None),
        SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=None))]
        ),
    ],
    ids=["no-choices", "choices-none", "content-none"],
)
async def test_an_answer_without_content_is_an_ai_service_error(answer):
    # Before: json.loads(None) or choices[0] raised outside the error
    # handling, so the route answered 500 instead of 502.
    service, completions = ai_service_with_fake_model("unused")

    async def create(**kwargs):
        completions.calls.append(kwargs)
        return answer

    completions.create = create
    with pytest.raises(AIServiceError, match=NO_RESPONSE):
        await service.generate_form("A contact form")
    with pytest.raises(AIServiceError, match=NO_RESPONSE):
        await service.generate_response("Hi")


def test_client_timeout_and_retries():
    client = AIService().client
    assert client.timeout == settings.AI_TIMEOUT_SECONDS
    assert client.max_retries == 1
