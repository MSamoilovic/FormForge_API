"""
Form fields: field types (with normalization of legacy spellings), options
and the field itself.
"""

from __future__ import annotations

from enum import Enum
from typing import Any

from pydantic import BaseModel, field_validator

from .rules import FormRule
from .theme import ThemeSettings

# The enums stay `(str, Enum)` rather than `StrEnum` (ruff UP042): StrEnum
# changes `str(member)` from "FieldType.TEXT" to "text", a behavior change
# left for a separate commit.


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


class FieldOption(BaseModel):
    label: str
    value: Any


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
