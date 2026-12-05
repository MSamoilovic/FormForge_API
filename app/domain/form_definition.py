"""
Form definition: what a form looks like (fields, rules, theme).

These are value objects of the domain. They are stored in `Form.fields`,
`Form.rules` and `Form.theme`, and are the contract shared with the frontend
(libs/models). The Excel import and the rule engine work with them directly,
so they live here rather than in the API layer.

This module must not import anything from `app.domain.models` or from any
outer layer.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, field_validator

# The enums below stay `(str, Enum)` rather than `StrEnum` (ruff UP042):
# StrEnum changes `str(member)` from "FieldType.TEXT" to "text", which is a
# behavior change this move must not introduce. Switch in a separate change.


class FieldType(str, Enum):  # noqa: UP042
    """Canonical field types — kept in sync with the frontend `FieldType` enum
    (libs/models/src/field.model.ts). Naming is camelCase, matching the frontend."""

    TEXT = "text"
    NUMBER = "number"
    SELECT = "select"
    MULTI_SELECT = "multiSelect"
    RADIO = "radio"
    CHECKBOX = "checkbox"
    TOGGLE_SWITCH = "toggleSwitch"
    DATE = "date"
    EMAIL = "email"
    PHONE = "phone"
    TEXT_AREA = "textArea"
    FILE_UPLOAD = "fileUpload"
    RICH_TEXT = "richText"
    COLOR_PICKER = "colorPicker"
    LIKERT_SCALE = "likertScale"
    URL = "url"
    PASSWORD = "password"


# Legacy field-type spellings persisted by earlier versions of the API.
# Keys are lowercased with separators stripped, so both "textarea" and
# "TEXT_AREA" normalize to the canonical "textArea".
_LEGACY_FIELD_TYPES = {
    "tel": FieldType.PHONE.value,
    "textarea": FieldType.TEXT_AREA.value,
    "multiselect": FieldType.MULTI_SELECT.value,
    "toggleswitch": FieldType.TOGGLE_SWITCH.value,
    "fileupload": FieldType.FILE_UPLOAD.value,
    "richtext": FieldType.RICH_TEXT.value,
    "colorpicker": FieldType.COLOR_PICKER.value,
    "likertscale": FieldType.LIKERT_SCALE.value,
}


def normalize_field_type(value: Any) -> Any:
    """Map legacy/loosely-cased field types onto canonical ones.

    Unknown values pass through untouched so enum validation still reports them.
    """
    if not isinstance(value, str):
        return value
    key = value.lower().replace("_", "").replace("-", "")
    return _LEGACY_FIELD_TYPES.get(key, value)


class ColorFormat(str, Enum):  # noqa: UP042
    HEX = "hex"
    RGB = "rgb"
    RGBA = "rgba"
    HSL = "hsl"
    HSLA = "hsla"


class RuleConditionOperator(str, Enum):  # noqa: UP042
    EQUALS = "equals"
    NOT_EQUALS = "notEquals"
    GREATER_THAN = "greaterThan"
    GREATER_THAN_OR_EQUAL = "greaterThanOrEqual"
    LESS_THAN = "lessThan"
    LESS_THAN_OR_EQUAL = "lessThanOrEqual"
    BETWEEN = "between"
    CONTAINS = "contains"
    NOT_CONTAINS = "notContains"
    STARTS_WITH = "startsWith"
    ENDS_WITH = "endsWith"
    REGEX = "regex"
    IS_EMPTY = "isEmpty"
    IS_NOT_EMPTY = "isNotEmpty"
    IN = "in"
    NOT_IN = "notIn"


class RuleActionType(str, Enum):  # noqa: UP042
    SHOW = "show"
    HIDE = "hide"
    ENABLE = "enable"
    DISABLE = "disable"
    SET_REQUIRED = "setRequired"
    SET_VALUE = "setValue"
    CLEAR_VALUE = "clearValue"


class FieldOption(BaseModel):
    label: str
    value: Any


class RuleCondition(BaseModel):
    fieldId: str
    operator: RuleConditionOperator
    value: Any


class RuleConditionGroup(BaseModel):
    operator: Literal["and", "or"]
    conditions: list[RuleCondition | RuleConditionGroup]


class RuleAction(BaseModel):
    targetFieldId: str
    type: RuleActionType
    value: Any | None = None


class FormRule(BaseModel):
    id: str
    description: str | None = None
    conditionLogic: Literal["and", "or"] | None = "and"
    conditions: list[RuleCondition | RuleConditionGroup]
    actions: list[RuleAction]


class ThemeSettings(BaseModel):
    primaryColor: str | None = None
    backgroundColor: str | None = None
    textColor: str | None = None
    fontFamily: str | None = None
    borderRadius: int | None = None

    model_config = ConfigDict(from_attributes=True)


class FormField(BaseModel):
    id: str
    type: FieldType
    label: str
    placeholder: str | None = None
    required: bool | None = False
    options: list[FieldOption] | None = []
    validations: list[Any] | None = []
    rules: list[FormRule] | None = []
    theme: ThemeSettings | None = None

    # Number field
    min: float | None = None
    max: float | None = None
    step: float | None = None

    # Color picker field
    colorFormat: ColorFormat | None = None

    # Phone field
    defaultCountry: str | None = None
    showCountrySelector: bool | None = None

    @field_validator("type", mode="before")
    @classmethod
    def _normalize_type(cls, value: Any) -> Any:
        return normalize_field_type(value)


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
