"""CSV rendering of submissions and neutralization of spreadsheet formulas."""

import csv
import io
from datetime import timedelta

import pytest

from app.application.submissions.csv_export import _sanitize_cell, to_csv
from app.core.time import utcnow
from app.domain.entities.submission import Submission


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("=1+1", "'=1+1"),
        ("+1", "'+1"),
        ("-1", "'-1"),  # a string, so it could be a formula
        ("@SUM(A1)", "'@SUM(A1)"),
        ("\tx", "'\tx"),
        ("\rx", "'\rx"),
        ("   =1+1", "'   =1+1"),  # leading spaces don't hide a formula
        ("plain", "plain"),
        ("a=b", "a=b"),  # only a leading trigger matters
        ("", ""),
        (-5, -5),  # numbers can't be formulas
        (3.5, 3.5),
        (None, None),
        (True, True),
    ],
)
def test_sanitize_cell(value, expected):
    assert _sanitize_cell(value) == expected


def _submission(sid: int, data: dict) -> Submission:
    return Submission(
        id=sid, form_id=1, data=data, submitted_at=utcnow() + timedelta(seconds=sid)
    )


def _parse(text: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(text)))


def test_columns_follow_the_form_then_extra_keys():
    rows = _parse(
        to_csv(
            [_submission(1, {"b": "2", "extra": "x"}), _submission(2, {"a": "1"})],
            ["a", "b"],
        )
    )
    assert rows[0] == ["id", "submitted_at", "a", "b", "extra"]
    # A field missing from a submission becomes an empty cell, not a shift.
    assert rows[1][2:] == ["", "2", "x"]
    assert rows[2][2:] == ["1", "", ""]


def test_header_cells_are_sanitized_too():
    # Extra column names come from submitted keys, so they are user input.
    rows = _parse(to_csv([_submission(1, {"=evil()": "y"})], []))
    assert rows[0] == ["id", "submitted_at", "'=evil()"]


def test_no_submissions_gives_just_the_header():
    assert _parse(to_csv([], ["a"])) == [["id", "submitted_at", "a"]]
