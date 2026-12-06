from fastapi import HTTPException, status

from app.api.form_schema import FormSchemaCreate
from app.application.interfaces.form_repository import IFormRepository
from app.domain.entities.form import Form
from app.domain.entities.user import User, UserRole


def can_manage_form(form: Form, user: User) -> bool:
    """Whether `user` may modify the form or read its submissions.

    The owner may; a `super_admin` may manage any form. Owner-less forms
    belong to no one, so only a `super_admin` can manage them.
    """
    if user.role == UserRole.SUPER_ADMIN:
        return True
    return form.owner_id is not None and form.owner_id == user.id


class FormService:
    def __init__(self, form_repo: IFormRepository):
        self.form_repo = form_repo

    async def get_form_by_id(self, form_id: int) -> Form | None:
        return await self.form_repo.get_by_id(form_id)

    async def get_all_forms(self) -> list[Form]:
        return await self.form_repo.get_all()

    async def get_forms_by_owner(self, owner_id: int) -> list[Form]:
        """Return all forms owned by the given user."""
        return await self.form_repo.get_by_owner(owner_id)

    async def create_form(
        self, form_data: FormSchemaCreate, owner_id: int | None = None
    ) -> Form:
        """Create a new form, optionally with an owner_id."""
        return await self.form_repo.create(form_data, owner_id=owner_id)

    async def _get_managed_form(self, form_id: int, user: User) -> Form:
        """Fetch a form and assert the given user is allowed to modify it.

        Raises 404 if the form does not exist, 403 if `can_manage_form` denies it.
        """
        form = await self.form_repo.get_by_id(form_id)
        if form is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, detail="Form not found"
            )
        if not can_manage_form(form, user):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Not authorized to modify this form",
            )
        return form

    async def update_form(
        self, form_id: int, form_data: FormSchemaCreate, user: User
    ) -> Form | None:
        """Update a form after verifying the user may manage it."""
        await self._get_managed_form(form_id, user)
        return await self.form_repo.update(form_id, form_data)

    async def delete_form(self, form_id: int, user: User) -> None:
        """Delete a form after verifying the user may manage it."""
        await self._get_managed_form(form_id, user)
        await self.form_repo.delete(form_id)
