"""
Conditional rules: when conditions on field values hold, apply actions to
other fields (show, hide, require, set a value...).

The future server-side rule engine (roadmap D1) evaluates these types.
"""

from __future__ import annotations

from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel

# The enums stay `(str, Enum)` rather than `StrEnum` (ruff UP042): StrEnum
# changes `str(member)`, a behavior change left for a separate commit.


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


class RuleCondition(BaseModel):
    fieldId: str
    operator: RuleConditionOperator
    value: Any


class RuleConditionGroup(BaseModel):
    operator: Literal["and", "or"]
    # Recursive: a group may nest further groups.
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
