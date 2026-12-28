"""Write side of the submissions module: commands and their handler."""

from dataclasses import dataclass
from typing import Any

from app.application.errors import NotFoundError
from app.application.interfaces.form_repository import IFormRepository
from app.application.interfaces.submission_repository import ISubmissionRepository
from app.application.interfaces.unit_of_work import IUnitOfWork
from app.application.submissions.validation import validate_submission
from app.domain.entities.submission import Submission


@dataclass(frozen=True, slots=True)
class SubmitResponseCommand:
    form_id: int
    data: dict[str, Any]


class SubmissionCommandHandler:
    def __init__(
        self,
        submissions: ISubmissionRepository,
        forms: IFormRepository,
        uow: IUnitOfWork,
    ):
        self._submissions = submissions
        self._forms = forms
        self._uow = uow

    async def submit(self, cmd: SubmitResponseCommand) -> Submission:
        """Store a response to a form. Anyone may submit, so there is no actor.

        Raises NotFoundError for an unknown form and BusinessRuleError when
        the data doesn't fit the form (`validate_submission`).
        """
        form = await self._forms.get_by_id(cmd.form_id)
        if form is None:
            raise NotFoundError("Form not found")
        validate_submission(form.fields or [], form.rules, cmd.data)
        submission = await self._submissions.add(
            Submission(form_id=cmd.form_id, data=cmd.data)
        )
        await self._uow.commit()
        return submission
