"""AIService: what it sends to the OpenAI-compatible client and what it returns."""

from types import SimpleNamespace
from typing import Any

from app.application.services.ai_service import AIService


class FakeCompletions:
    def __init__(self, content: str) -> None:
        self.content = content
        self.calls: list[dict[str, Any]] = []

    async def create(self, **kwargs: Any) -> SimpleNamespace:
        self.calls.append(kwargs)
        message = SimpleNamespace(content=self.content)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def _service(content: str) -> tuple[AIService, FakeCompletions]:
    service = AIService()
    completions = FakeCompletions(content)
    service.client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    return service, completions


async def test_generate_response_sends_the_prompt():
    service, completions = _service("Hello!")

    assert await service.generate_response("Hi") == "Hello!"
    assert completions.calls == [
        {"model": service.model, "messages": [{"role": "user", "content": "Hi"}]}
    ]


async def test_generate_json_asks_for_a_json_object():
    service, completions = _service('{"name": "x"}')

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
