"""Write side of the submissions module: commands and their handler."""

from dataclasses import dataclass
from typing import Any

from app.application.errors import NotFoundError
from app.application.interfaces.form_repository import IFormRepository
from app.application.interfaces.submission_repository import ISubmissionRepository
from app.domain.entities.submission import Submission


@dataclass(frozen=True, slots=True)
class SubmitResponseCommand:
    form_id: int
    data: dict[str, Any]


class SubmissionCommandHandler:
    def __init__(self, submissions: ISubmissionRepository, forms: IFormRepository):
        self._submissions = submissions
        self._forms = forms

    async def submit(self, cmd: SubmitResponseCommand) -> Submission:
        """Store a response to a form. Anyone may submit, so there is no actor."""
        if await self._forms.get_by_id(cmd.form_id) is None:
            raise NotFoundError("Form not found")
        return await self._submissions.add(
            Submission(form_id=cmd.form_id, data=cmd.data)
        )
