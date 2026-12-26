"""validate_submission: a response must fit its form."""

from typing import Any

import pytest

from app.application.errors import BusinessRuleError
from app.application.submissions.validation import validate_submission

FIELDS: list[dict[str, Any]] = [
    {"id": "name", "type": "text", "label": "Name", "required": True},
    {"id": "age", "type": "number", "label": "Age"},
    # Required the way the Excel import writes it.
    {
        "id": "email",
        "type": "email",
        "label": "Email",
        "validations": [{"type": "required", "value": True}],
    },
    {"id": "agree", "type": "checkbox", "label": "Agree", "required": True},
]
VALID = {"name": "Ana", "email": "ana@example.com", "agree": False}


def _error(data: dict, fields=FIELDS, rules=None) -> str:
    with pytest.raises(BusinessRuleError) as exc:
        validate_submission(fields, rules, data)
    return exc.value.message


def test_a_valid_response_passes():
    validate_submission(FIELDS, None, VALID)
    validate_submission(FIELDS, [], VALID | {"age": 30})


def test_unknown_keys_are_rejected():
    assert _error(VALID | {"zip": "1", "admin": True}) == (
        "Unknown fields: 'admin', 'zip'"
    )


@pytest.mark.parametrize("empty", [None, "", []], ids=["null", "empty", "empty-list"])
def test_required_fields_need_a_value(empty):
    assert _error(VALID | {"name": empty}) == "Missing required fields: 'name'"


@pytest.mark.parametrize("value", [False, 0, "  "], ids=["false", "zero", "spaces"])
def test_values_angular_accepts_as_present(value):
    # Same as Validators.required: only null, "" and [] are missing.
    validate_submission(FIELDS, None, VALID | {"agree": value})


def test_required_via_validations_and_absent_keys():
    data = {k: v for k, v in VALID.items() if k != "email"}
    assert _error(data) == "Missing required fields: 'email'"


def test_both_problems_are_reported_together():
    assert _error({"zip": "1"}) == (
        "Unknown fields: 'zip'; Missing required fields: 'name', 'email', 'agree'"
    )


def test_required_fields_targeted_by_a_rule_are_not_checked():
    # The frontend leaves a hidden (disabled) field out of the response.
    rules = [
        {
            "id": "r1",
            "conditions": [{"fieldId": "age", "operator": "lessThan", "value": 18}],
            "actions": [{"targetFieldId": "email", "type": "hide"}],
        }
    ]
    fields = [
        *FIELDS[:3],
        FIELDS[3]
        | {
            # A field-level rule counts too.
            "rules": [
                {
                    "id": "r2",
                    "conditions": [],
                    "actions": [{"targetFieldId": "name", "type": "show"}],
                }
            ]
        },
    ]
    validate_submission(fields, rules, {"agree": True})


def test_a_long_list_of_ids_is_shortened():
    fields = [{"id": f"f{i}", "required": True} for i in range(12)]
    message = _error({}, fields=fields)
    assert message.endswith("'f9' and 2 more")


def test_malformed_stored_definitions_are_skipped():
    # Old or hand-edited rows in the JSON columns must not crash the check.
    fields = [{"label": "no id"}, "not a dict", {"id": "a", "validations": ["x"]}]
    rules = ["not a dict", {"actions": [{"type": "hide"}, "x"]}]
    validate_submission(fields, rules, {"a": "1"})
