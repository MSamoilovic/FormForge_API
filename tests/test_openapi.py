"""
The HTTP contract: the OpenAPI schema must match the saved baseline.

A failure means the API changed for clients. If the change is intended,
regenerate the baseline and review its diff in the pull request:

    uv run pytest tests/test_openapi.py --update-openapi-baseline
"""

import difflib
import json
from pathlib import Path

import pytest

BASELINE = Path(__file__).parent / "openapi_baseline.json"


def _current_schema() -> str:
    from app.main import app

    return json.dumps(app.openapi(), indent=1, sort_keys=True) + "\n"


def test_openapi_matches_baseline(request: pytest.FixtureRequest):
    current = _current_schema()
    if request.config.getoption("--update-openapi-baseline"):
        BASELINE.write_text(current)
        pytest.skip(f"baseline written to {BASELINE.name}")

    expected = BASELINE.read_text()
    if current != expected:
        diff = difflib.unified_diff(
            expected.splitlines(),
            current.splitlines(),
            "baseline",
            "current",
            lineterm="",
        )
        pytest.fail(
            "OpenAPI differs from the baseline:\n" + "\n".join(list(diff)[:80]),
            pytrace=False,
        )
