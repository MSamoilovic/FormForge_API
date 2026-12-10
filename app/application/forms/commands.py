"""Write side of the forms module: commands and their handler."""

from dataclasses import dataclass

from app.application.errors import NotFoundError, PermissionDeniedError
from app.application.forms.access import can_author_forms, can_manage_form
from app.application.interfaces.form_repository import IFormRepository
from app.domain.entities.form import Form
from app.domain.entities.user import User
from app.domain.form_definition import FormDefinition


@dataclass(frozen=True, slots=True)
class CreateFormCommand:
    definition: FormDefinition
    owner_id: int | None


@dataclass(frozen=True, slots=True)
class UpdateFormCommand:
    """Partial update: only the top-level fields named in `changed_fields`
    are applied; the rest of `definition` is ignored."""

    form_id: int
    definition: FormDefinition
    changed_fields: frozenset[str]


@dataclass(frozen=True, slots=True)
class DeleteFormCommand:
    form_id: int


class FormCommandHandler:
    def __init__(self, forms: IFormRepository):
        self._forms = forms

    async def create(self, cmd: CreateFormCommand, actor: User) -> Form:
        _ensure_can_author(actor)
        form = Form(**cmd.definition.model_dump(), owner_id=cmd.owner_id)
        return await self._forms.add(form)

    async def update(self, cmd: UpdateFormCommand, actor: User) -> Form:
        form = await self._get_managed_form(cmd.form_id, actor)
        changes = cmd.definition.model_dump(include=set(cmd.changed_fields))
        for key, value in changes.items():
            setattr(form, key, value)
        return await self._forms.save(form)

    async def delete(self, cmd: DeleteFormCommand, actor: User) -> None:
        form = await self._get_managed_form(cmd.form_id, actor)
        await self._forms.delete(form)

    async def _get_managed_form(self, form_id: int, actor: User) -> Form:
        """Fetch a form the actor may modify.

        Raises PermissionDeniedError if the actor's role can't author forms,
        NotFoundError if the form doesn't exist, PermissionDeniedError if
        `can_manage_form` denies it.
        """
        _ensure_can_author(actor)
        form = await self._forms.get_by_id(form_id)
        if form is None:
            raise NotFoundError("Form not found")
        if not can_manage_form(form, actor):
            raise PermissionDeniedError("Not authorized to modify this form")
        return form


def _ensure_can_author(actor: User) -> None:
    if not can_author_forms(actor):
        raise PermissionDeniedError(
            "Your role does not allow creating or modifying forms"
        )
