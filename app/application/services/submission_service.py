import csv
import io
from collections.abc import Iterable, Sequence
from typing import Any

from app.api.submission_schema import SubmissionCreate
from app.application.interfaces.submission_repository import ISubmissionRepository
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


class SubmissionService:
    def __init__(self, submission_repository: ISubmissionRepository):
        self.submission_repository = submission_repository

    async def create_submission(
        self, form_id: int, submission_data: SubmissionCreate
    ) -> Submission:
        return await self.submission_repository.create(form_id, submission_data)

    async def get_submissions_by_form_id(
        self, form_id: int, filters: dict[str, Any] = None
    ) -> list[type[Submission]]:
        return await self.submission_repository.get_all_by_form_id(form_id, filters)

    @staticmethod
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
            for key in submission.data.keys():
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
