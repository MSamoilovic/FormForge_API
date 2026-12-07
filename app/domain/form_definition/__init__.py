"""
Form definition: what a form looks like (fields, rules, theme).

These are value objects of the domain. They are stored in `Form.fields`,
`Form.rules` and `Form.theme`, and are the contract shared with the frontend
(libs/models). The Excel import and the rule engine work with them directly,
so they live in the domain rather than in the API layer.

Modules, with dependencies pointing one way only:
    definition.py  FormDefinition            -> fields, rules, theme
    fields.py      FieldType, FormField, ... -> rules, theme
    rules.py       FormRule, RuleCondition, ...
    theme.py       ThemeSettings

Import from the package (`from app.domain.form_definition import FormField`),
not from the submodules, so the internal layout can change freely.

This package must not import anything from `app.domain.entities` or from any
outer layer.
"""

from .definition import FormDefinition
from .fields import (
    ColorFormat,
    FieldOption,
    FieldType,
    FormField,
    normalize_field_type,
)
from .rules import (
    FormRule,
    RuleAction,
    RuleActionType,
    RuleCondition,
    RuleConditionGroup,
    RuleConditionOperator,
)
from .theme import ThemeSettings

__all__ = [
    "ColorFormat",
    "FieldOption",
    "FieldType",
    "FormDefinition",
    "FormField",
    "FormRule",
    "RuleAction",
    "RuleActionType",
    "RuleCondition",
    "RuleConditionGroup",
    "RuleConditionOperator",
    "ThemeSettings",
    "normalize_field_type",
]
