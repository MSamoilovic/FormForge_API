"""
HTTP schemas for forms.

The form content types (fields, rules, theme) live in
`app.domain.form_definition`. They are re-exported here so routes keep a
single import point for form schemas.
"""

from pydantic import BaseModel, ConfigDict

from app.domain.form_definition import (
    ColorFormat,
    FieldOption,
    FieldType,
    FormDefinition,
    FormField,
    FormRule,
    RuleAction,
    RuleActionType,
    RuleCondition,
    RuleConditionGroup,
    RuleConditionOperator,
    ThemeSettings,
    normalize_field_type,
)

__all__ = [
    "ColorFormat",
    "FieldOption",
    "FieldType",
    "FormDefinition",
    "FormField",
    "FormRule",
    "FormSchema",
    "FormSchemaCreate",
    "FormSchemaResponse",
    "RuleAction",
    "RuleActionType",
    "RuleCondition",
    "RuleConditionGroup",
    "RuleConditionOperator",
    "ThemeSettings",
    "normalize_field_type",
]


# Kept as its own model (not a FormDefinition subclass) so the field order in
# the OpenAPI schema stays id-first, as before.
class FormSchema(BaseModel):
    id: int
    name: str
    description: str | None = None
    submitMessage: str | None = None
    fields: list[FormField]
    rules: list[FormRule] | None = []
    theme: ThemeSettings | None = None

    model_config = ConfigDict(from_attributes=True)


# Request body for creating or updating a form. Adds nothing to FormDefinition:
# it exists so the HTTP contract and its OpenAPI name belong to the API layer.
# No docstring on purpose: Pydantic would add it to the OpenAPI schema and to
# the JSON schema the AI prompt is built from.
class FormSchemaCreate(FormDefinition):
    pass


class FormSchemaResponse(FormSchema):
    id: int

    model_config = ConfigDict(from_attributes=True)
