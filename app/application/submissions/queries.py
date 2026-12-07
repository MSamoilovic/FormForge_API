"""Read side of the submissions module.

Delegates to the write-side repository for now; Phase 6 of the
architecture refactor moves list reads to a dedicated read model.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from app.application.errors import NotFoundError, PermissionDeniedError
from app.application.forms.access import can_manage_form
from app.application.interfaces.form_repository import IFormRepository
from app.application.interfaces.submission_repository import ISubmissionRepository
from app.application.submissions.csv_export import to_csv
from app.domain.entities.form import Form
from app.domain.entities.submission import Submission
from app.domain.entities.user import User


@dataclass(frozen=True, slots=True)
class ListSubmissionsQuery:
    """`filters` may hold any keys: only those naming a field of the form are
    applied (a case-insensitive "contains" match), the rest are ignored."""

    form_id: int
    filters: Mapping[str, str] = field(default_factory=dict)


class SubmissionQueryHandler:
    def __init__(self, submissions: ISubmissionRepository, forms: IFormRepository):
        self._submissions = submissions
        self._forms = forms

    async def list(
        self, query: ListSubmissionsQuery, actor: User
    ) -> Sequence[Submission]:
        """Return the form's submissions, newest first."""
        form = await self._get_readable_form(query.form_id, actor)
        return await self._fetch(form, query)

    async def export_csv(self, query: ListSubmissionsQuery, actor: User) -> str:
        """Render the form's submissions as CSV.

        Raises NotFoundError when no submission matches, so the client
        doesn't download an empty file.
        """
        form = await self._get_readable_form(query.form_id, actor)
        submissions = await self._fetch(form, query)
        if not submissions:
            raise NotFoundError("No submissions found for the given criteria.")
        return to_csv(submissions, _field_ids(form))

    async def _get_readable_form(self, form_id: int, actor: User) -> Form:
        """Only the form's owner (or a super_admin) may read its submissions.

        Owner-less forms belong to no one, so only a super_admin can read them.
        """
        form = await self._forms.get_by_id(form_id)
        if form is None:
            raise NotFoundError("Form not found")
        if not can_manage_form(form, actor):
            raise PermissionDeniedError(
                "Not authorized to access this form's submissions"
            )
        return form

    async def _fetch(
        self, form: Form, query: ListSubmissionsQuery
    ) -> Sequence[Submission]:
        # Only filters that name an actual field of this form reach the
        # repository, so arbitrary keys can't be injected into the JSON lookup.
        allowed_keys = set(_field_ids(form))
        filters = {k: v for k, v in query.filters.items() if k in allowed_keys}
        return await self._submissions.get_all_by_form_id(form.id, filters)


def _field_ids(form: Form) -> list[str]:
    return [f["id"] for f in (form.fields or []) if "id" in f]
