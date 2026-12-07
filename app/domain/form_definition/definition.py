"""The whole form: name, texts, fields, rules and theme."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict

from .fields import FormField
from .rules import FormRule
from .theme import ThemeSettings


# No docstring on purpose: Pydantic would put it into the JSON schema, and
# subclasses (FormSchemaCreate) must keep their OpenAPI schema unchanged.
class FormDefinition(BaseModel):
    # The content of a form, independent of who owns it or where it is stored.

    name: str
    description: str | None = None
    submitMessage: str | None = None
    fields: list[FormField]
    rules: list[FormRule] | None = None
    theme: ThemeSettings | None = None

    model_config = ConfigDict(from_attributes=True)
