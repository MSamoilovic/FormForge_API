"""ensure_storable_json: refuses what JSONB can't store."""

import pytest

from app.application.errors import BusinessRuleError
from app.application.json_storage import ensure_storable_json


@pytest.mark.parametrize(
    "value",
    [
        "a\0b",
        "\ud800",
        float("nan"),
        float("inf"),
        {"a\0": 1},
        {"a": [{"b": "\0"}]},
    ],
    ids=["null-char", "surrogate", "nan", "infinity", "in-key", "nested"],
)
def test_unstorable_values_are_refused(value):
    with pytest.raises(BusinessRuleError):
        ensure_storable_json(value)


def test_ordinary_values_pass():
    ensure_storable_json(
        {"a": ["š 😀 \n", 1, -2.5, True, None], "b": {"c": "\\u0000"}, "d": []}
    )


def test_deep_nesting_does_not_hit_the_recursion_limit():
    value: list = []
    for _ in range(100_000):
        value = [value]
    ensure_storable_json(value)
