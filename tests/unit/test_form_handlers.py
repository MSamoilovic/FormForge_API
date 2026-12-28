"""FormCommandHandler and FormQueryHandler with an in-memory repository."""

import pytest

from app.application.errors import NotFoundError, PermissionDeniedError
from app.application.forms.commands import (
    CreateFormCommand,
    DeleteFormCommand,
    FormCommandHandler,
    UpdateFormCommand,
)
from app.application.forms.queries import FormQueryHandler
from app.domain.entities.user import UserRole
from app.domain.form_definition import FormDefinition
from tests.unit.factories import build_form, build_user
from tests.unit.fakes import InMemoryFormRepository, InMemoryUnitOfWork

OWNER = build_user(1)
STRANGER = build_user(2)
ADMIN = build_user(3, role=UserRole.SUPER_ADMIN)
# A viewer that owns form 1 in the tests below: ownership alone is not enough.
VIEWER = build_user(4, role=UserRole.VIEWER)


def _commands(
    repo: InMemoryFormRepository, uow: InMemoryUnitOfWork | None = None
) -> FormCommandHandler:
    return FormCommandHandler(repo, uow or InMemoryUnitOfWork())


def _definition(**values) -> FormDefinition:
    return FormDefinition.model_validate(
        {"name": "New", "fields": [{"id": "a", "type": "text", "label": "A"}], **values}
    )


def _partial(**values) -> tuple[FormDefinition, frozenset[str]]:
    """A definition plus the fields "sent", like a partial PUT body."""
    definition = _definition(**values)
    return definition, frozenset(definition.model_fields_set)


# --- Create ---


async def test_create_stores_the_definition_with_its_owner():
    repo, uow = InMemoryFormRepository(), InMemoryUnitOfWork()
    definition = _definition(description="D", theme={"primaryColor": "#000"})

    form = await _commands(repo, uow).create(
        CreateFormCommand(definition=definition, owner_id=OWNER.id), actor=OWNER
    )

    assert form.id in repo.forms
    assert form.owner_id == OWNER.id
    assert form.name == "New"
    assert form.description == "D"
    assert form.fields[0]["id"] == "a"
    assert form.theme["primaryColor"] == "#000"
    assert uow.commits == 1


async def test_create_normalizes_legacy_field_types():
    repo = InMemoryFormRepository()
    definition = FormDefinition.model_validate(
        {"name": "x", "fields": [{"id": "a", "type": "TEXT_AREA", "label": "A"}]}
    )
    form = await _commands(repo).create(
        CreateFormCommand(definition=definition, owner_id=OWNER.id), actor=OWNER
    )
    assert form.fields[0]["type"] == "textArea"


async def test_viewer_cannot_create_a_form():
    repo = InMemoryFormRepository()
    with pytest.raises(PermissionDeniedError, match="role does not allow"):
        await _commands(repo).create(
            CreateFormCommand(definition=_definition(), owner_id=VIEWER.id),
            actor=VIEWER,
        )
    assert repo.forms == {}


# --- Update ---


async def test_update_applies_only_the_changed_fields():
    form = build_form(1, owner_id=OWNER.id)
    repo, uow = InMemoryFormRepository(form), InMemoryUnitOfWork()
    definition, changed = _partial(name="Renamed")
    assert changed == {"name", "fields"}  # both are required in the body

    updated = await _commands(repo, uow).update(
        UpdateFormCommand(form_id=1, definition=definition, changed_fields=changed),
        actor=OWNER,
    )

    assert updated.name == "Renamed"
    assert [f["id"] for f in updated.fields] == ["a"]
    # Not sent, so not touched (a full replace would have reset them):
    assert updated.description == "A description"
    assert updated.submitMessage == "Thanks"
    assert updated.theme == {"primaryColor": "#123456"}
    assert repo.saved == 1
    assert uow.commits == 1


async def test_update_can_clear_a_field_that_was_sent_as_null():
    repo = InMemoryFormRepository(build_form(1, owner_id=OWNER.id))
    definition, changed = _partial(theme=None)

    updated = await _commands(repo).update(
        UpdateFormCommand(form_id=1, definition=definition, changed_fields=changed),
        actor=OWNER,
    )
    assert updated.theme is None


async def test_super_admin_may_update_any_form():
    repo = InMemoryFormRepository(build_form(1, owner_id=OWNER.id))
    definition, changed = _partial()
    updated = await _commands(repo).update(
        UpdateFormCommand(form_id=1, definition=definition, changed_fields=changed),
        actor=ADMIN,
    )
    assert updated.name == "New"


async def test_update_by_another_user_is_denied_and_changes_nothing():
    form = build_form(1, owner_id=OWNER.id)
    repo, uow = InMemoryFormRepository(form), InMemoryUnitOfWork()
    definition, changed = _partial(name="Hijacked")

    with pytest.raises(PermissionDeniedError, match="Not authorized to modify"):
        await _commands(repo, uow).update(
            UpdateFormCommand(form_id=1, definition=definition, changed_fields=changed),
            actor=STRANGER,
        )
    assert form.name == "Form"
    assert repo.saved == 0
    assert uow.commits == 0


async def test_viewer_cannot_update_even_its_own_form():
    form = build_form(1, owner_id=VIEWER.id)
    repo = InMemoryFormRepository(form)
    definition, changed = _partial(name="Changed")

    with pytest.raises(PermissionDeniedError, match="role does not allow"):
        await _commands(repo).update(
            UpdateFormCommand(form_id=1, definition=definition, changed_fields=changed),
            actor=VIEWER,
        )
    assert form.name == "Form"
    assert repo.saved == 0


async def test_update_missing_form():
    definition, changed = _partial()
    with pytest.raises(NotFoundError, match="Form not found"):
        await _commands(InMemoryFormRepository()).update(
            UpdateFormCommand(form_id=9, definition=definition, changed_fields=changed),
            actor=OWNER,
        )


# --- Delete ---


async def test_owner_deletes_the_form():
    repo, uow = (
        InMemoryFormRepository(build_form(1, owner_id=OWNER.id)),
        InMemoryUnitOfWork(),
    )
    await _commands(repo, uow).delete(DeleteFormCommand(form_id=1), actor=OWNER)
    assert repo.forms == {}
    assert uow.commits == 1


async def test_delete_by_another_user_is_denied():
    repo = InMemoryFormRepository(build_form(1, owner_id=OWNER.id))
    with pytest.raises(PermissionDeniedError):
        await _commands(repo).delete(DeleteFormCommand(form_id=1), actor=STRANGER)
    assert 1 in repo.forms


async def test_ownerless_form_can_only_be_deleted_by_super_admin():
    repo = InMemoryFormRepository(build_form(1, owner_id=None))
    handler = _commands(repo)
    with pytest.raises(PermissionDeniedError):
        await handler.delete(DeleteFormCommand(form_id=1), actor=OWNER)
    await handler.delete(DeleteFormCommand(form_id=1), actor=ADMIN)
    assert repo.forms == {}


async def test_viewer_cannot_delete_even_its_own_form():
    repo = InMemoryFormRepository(build_form(1, owner_id=VIEWER.id))
    with pytest.raises(PermissionDeniedError, match="role does not allow"):
        await _commands(repo).delete(DeleteFormCommand(form_id=1), actor=VIEWER)
    assert 1 in repo.forms


async def test_delete_missing_form():
    with pytest.raises(NotFoundError):
        await _commands(InMemoryFormRepository()).delete(
            DeleteFormCommand(form_id=9), actor=OWNER
        )


# --- Queries ---


async def test_get_returns_the_form_or_raises():
    queries = FormQueryHandler(InMemoryFormRepository(build_form(1, owner_id=None)))
    assert (await queries.get(1)).id == 1
    with pytest.raises(NotFoundError, match="Form not found"):
        await queries.get(2)


async def test_list_owned_by_returns_only_the_users_forms():
    repo = InMemoryFormRepository(
        build_form(1, owner_id=OWNER.id),
        build_form(2, owner_id=STRANGER.id),
        build_form(3, owner_id=OWNER.id),
        build_form(4, owner_id=None),
    )
    forms = await FormQueryHandler(repo).list_owned_by(OWNER)
    assert sorted(f.id for f in forms) == [1, 3]
