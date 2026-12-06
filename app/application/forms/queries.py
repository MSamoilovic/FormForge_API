"""Read side of the forms module.

Delegates to the write-side repository for now; Phase 6 of the
architecture refactor moves list reads to a dedicated read model.
"""

from collections.abc import Sequence

from app.application.errors import NotFoundError
from app.application.interfaces.form_repository import IFormRepository
from app.domain.entities.form import Form
from app.domain.entities.user import User


class FormQueryHandler:
    def __init__(self, forms: IFormRepository):
        self._forms = forms

    async def get(self, form_id: int) -> Form:
        """Return the form; raise NotFoundError if it doesn't exist."""
        form = await self._forms.get_by_id(form_id)
        if form is None:
            raise NotFoundError("Form not found")
        return form

    async def list_owned_by(self, user: User) -> Sequence[Form]:
        return await self._forms.get_by_owner(user.id)
