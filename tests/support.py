"""
Helpers shared by unit and e2e tests.

`ai_service_with_fake_model` gives a real `AIService` whose model client is
replaced, so tests never call the AI provider.

Passwords are generated at runtime instead of written as literals: they are
throwaway test values, and literals in the code are reported by secret
scanners (GitGuardian) as leaked credentials.
"""

import secrets
from types import SimpleNamespace
from typing import Any

from app.application.services.ai_service import AIService


def make_password() -> str:
    """A random password that passes the API's strength rules
    (an uppercase letter, a lowercase letter and a digit, 8+ characters)."""
    return f"{secrets.token_urlsafe(12)}Aa1"


def make_weak_password() -> str:
    """A random password the API rejects: lowercase hex, no uppercase."""
    return secrets.token_hex(8)


def unique_name(prefix: str = "user") -> str:
    """A unique, valid username (lowercase letters, digits, underscores)."""
    return f"{prefix}_{secrets.token_hex(5)}"


class FakeCompletions:
    """Stands in for `client.chat.completions`: records each call and answers
    with `reply`, or raises it when it is an exception."""

    def __init__(self, reply: str | Exception) -> None:
        self.reply = reply
        self.calls: list[dict[str, Any]] = []

    async def create(self, **kwargs: Any) -> SimpleNamespace:
        self.calls.append(kwargs)
        if isinstance(self.reply, Exception):
            raise self.reply
        message = SimpleNamespace(content=self.reply)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])


def ai_service_with_fake_model(
    reply: str | Exception,
) -> tuple[AIService, FakeCompletions]:
    service = AIService()
    completions = FakeCompletions(reply)
    service.client = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    return service, completions
