"""Checks a response against its form before it is stored.

A basic check, until the rule engine evaluates rules on the server:

- the data must be storable (see `ensure_storable_json`);
- every key must be the id of a field of the form;
- every required field must have a value, unless a rule acts on it. The
  frontend disables a field that a rule hides, and a disabled field is left
  out of the response, so a hidden required field arrives missing. Without
  the rule engine there's no telling whether it was hidden, so a required
  field that any rule targets isn't checked.

"Required" is the field's `required` flag or a `{"type": "required"}` entry
in its `validations` (the Excel import writes the latter); the frontend
honors both. A value is missing when it is absent, `null`, `""` or `[]`, the
values Angular's `Validators.required` rejects (so `false` and `0` count).
"""

from collections.abc import Iterable, Mapping
from typing import Any

from app.application.errors import BusinessRuleError
from app.application.json_storage import ensure_storable_json

MAX_LISTED_IDS = 10


def validate_submission(
    fields: Iterable[Mapping[str, Any]],
    rules: Iterable[Mapping[str, Any]] | None,
    data: Mapping[str, Any],
) -> None:
    """Raise BusinessRuleError if `data` can't be stored, or naming its
    unknown keys and missing required fields; return if there are none."""
    ensure_storable_json(data)
    fields = [f for f in fields if isinstance(f, Mapping) and "id" in f]
    field_ids = {f["id"] for f in fields}
    rule_targets = _rule_targets(rules, fields)

    unknown = sorted(key for key in data if key not in field_ids)
    missing = [
        f["id"]
        for f in fields
        if _is_required(f)
        and f["id"] not in rule_targets
        and _is_missing(data.get(f["id"]))
    ]

    problems = []
    if unknown:
        problems.append(f"Unknown fields: {_list(unknown)}")
    if missing:
        problems.append(f"Missing required fields: {_list(missing)}")
    if problems:
        raise BusinessRuleError("; ".join(problems))


def _rule_targets(
    rules: Iterable[Mapping[str, Any]] | None, fields: list[Mapping[str, Any]]
) -> set[str]:
    """Ids of fields that a form-level or a field-level rule acts on."""
    all_rules = list(rules or [])
    for f in fields:
        all_rules.extend(f.get("rules") or [])
    return {
        action["targetFieldId"]
        for rule in all_rules
        if isinstance(rule, Mapping)
        for action in rule.get("actions") or []
        if isinstance(action, Mapping) and "targetFieldId" in action
    }


def _is_required(field: Mapping[str, Any]) -> bool:
    if field.get("required") is True:
        return True
    return any(
        isinstance(v, Mapping) and v.get("type") == "required"
        for v in field.get("validations") or []
    )


def _is_missing(value: Any) -> bool:
    return value is None or value == "" or value == []


def _list(ids: list[str]) -> str:
    shown = ", ".join(f"'{i}'" for i in ids[:MAX_LISTED_IDS])
    more = len(ids) - MAX_LISTED_IDS
    return shown + (f" and {more} more" if more > 0 else "")
