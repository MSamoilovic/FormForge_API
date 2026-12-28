"""Write side of the forms module: commands and their handler."""

from dataclasses import dataclass

from app.application.errors import NotFoundError, PermissionDeniedError
from app.application.forms.access import can_manage_form, ensure_can_author_forms
from app.application.interfaces.form_repository import IFormRepository
from app.application.interfaces.unit_of_work import IUnitOfWork
from app.application.json_storage import ensure_storable_json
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
    def __init__(self, forms: IFormRepository, uow: IUnitOfWork):
        self._forms = forms
        self._uow = uow

    async def create(self, cmd: CreateFormCommand, actor: User) -> Form:
        ensure_can_author_forms(actor)
        content = cmd.definition.model_dump()
        ensure_storable_json(content)
        form = await self._forms.add(Form(**content, owner_id=cmd.owner_id))
        await self._uow.commit()
        return form

    async def update(self, cmd: UpdateFormCommand, actor: User) -> Form:
        form = await self._get_managed_form(cmd.form_id, actor)
        changes = cmd.definition.model_dump(include=set(cmd.changed_fields))
        ensure_storable_json(changes)
        for key, value in changes.items():
            setattr(form, key, value)
        form = await self._forms.save(form)
        await self._uow.commit()
        return form

    async def delete(self, cmd: DeleteFormCommand, actor: User) -> None:
        form = await self._get_managed_form(cmd.form_id, actor)
        await self._forms.delete(form)
        await self._uow.commit()

    async def _get_managed_form(self, form_id: int, actor: User) -> Form:
        """Fetch a form the actor may modify.

        Raises PermissionDeniedError if the actor's role can't author forms,
        NotFoundError if the form doesn't exist, PermissionDeniedError if
        `can_manage_form` denies it.
        """
        ensure_can_author_forms(actor)
        form = await self._forms.get_by_id(form_id)
        if form is None:
            raise NotFoundError("Form not found")
        if not can_manage_form(form, actor):
            raise PermissionDeniedError("Not authorized to modify this form")
        return form
