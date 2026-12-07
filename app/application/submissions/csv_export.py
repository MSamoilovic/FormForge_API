"""CSV rendering of submissions, with spreadsheet formula injection neutralized."""

import csv
import io
from collections.abc import Iterable, Sequence
from typing import Any

from app.domain.entities.submission import Submission

# A cell starting with one of these is evaluated as a formula by Excel,
# LibreOffice and Google Sheets (OWASP "CSV Injection").
_FORMULA_TRIGGERS = ("=", "+", "-", "@", "\t", "\r")


def _sanitize_cell(value: Any) -> Any:
    """Neutralize spreadsheet formulas by prefixing a `'` to risky strings.

    Only strings are touched: numbers (including negative ones) are written
    as-is, since a spreadsheet can't treat them as formulas.
    """
    if isinstance(value, str) and value.lstrip(" ").startswith(_FORMULA_TRIGGERS):
        return "'" + value
    return value


def to_csv(submissions: Sequence[Submission], field_ids: Iterable[str]) -> str:
    """Render submissions as a CSV string.

    Columns are driven by the form's field ids (stable order), so fields
    that happen to be absent from the first submission are not dropped.
    Any extra keys present in the data but not in the form definition are
    appended after the known columns.
    """
    columns: list[str] = list(field_ids)
    seen = set(columns)
    for submission in submissions:
        for key in submission.data:
            if key not in seen:
                seen.add(key)
                columns.append(key)

    output = io.StringIO()
    writer = csv.writer(output)

    writer.writerow(["id", "submitted_at", *map(_sanitize_cell, columns)])
    for submission in submissions:
        writer.writerow(
            [submission.id, submission.submitted_at]
            + [_sanitize_cell(submission.data.get(col, "")) for col in columns]
        )
    output.seek(0)
    return output.getvalue()
