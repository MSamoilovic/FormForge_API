from fastapi import APIRouter, Depends, status

from app.api.deps import get_form_commands, get_form_queries
from app.api.form_schema import FormSchemaCreate, FormSchemaResponse
from app.application.forms.commands import (
    CreateFormCommand,
    DeleteFormCommand,
    FormCommandHandler,
    UpdateFormCommand,
)
from app.application.forms.queries import FormQueryHandler
from app.core.security import require_scope
from app.domain.entities.user import User

router = APIRouter()


@router.post("", response_model=FormSchemaResponse, status_code=status.HTTP_201_CREATED)
@router.post(
    "/",
    response_model=FormSchemaResponse,
    status_code=status.HTTP_201_CREATED,
    include_in_schema=False,
)
async def create_form(
    form: FormSchemaCreate,
    commands: FormCommandHandler = Depends(get_form_commands),
    current_user: User = Depends(require_scope("write")),
):
    """
    Create a new form.

    Requires authentication (JWT or an API key with the 'write' scope) and
    a role other than `viewer`; the form is owned by the user who creates it.
    """
    return await commands.create(
        CreateFormCommand(definition=form, owner_id=current_user.id),
        actor=current_user,
    )


@router.get("", response_model=list[FormSchemaResponse])
@router.get("/", response_model=list[FormSchemaResponse], include_in_schema=False)
async def read_forms(
    queries: FormQueryHandler = Depends(get_form_queries),
    current_user: User = Depends(require_scope("read")),
):
    """
    Return the current user's forms.

    Requires authentication (JWT or an API key with the 'read' scope).
    """
    return await queries.list_owned_by(current_user)


@router.get("/{form_id}", response_model=FormSchemaResponse)
async def read_form(
    form_id: int, queries: FormQueryHandler = Depends(get_form_queries)
):
    """
    Return a form by ID.

    Forms are publicly readable (needed so they can be filled in).
    """
    return await queries.get(form_id)


@router.put("/{form_id}", response_model=FormSchemaResponse, status_code=200)
async def update_form(
    form_id: int,
    form: FormSchemaCreate,
    commands: FormCommandHandler = Depends(get_form_commands),
    current_user: User = Depends(require_scope("write")),
):
    """
    Update an existing form.

    Requires authentication (JWT or an API key with the 'write' scope);
    only the form's owner can update it, and not with the `viewer` role.
    """
    command = UpdateFormCommand(
        form_id=form_id,
        definition=form,
        changed_fields=frozenset(form.model_fields_set),
    )
    return await commands.update(command, actor=current_user)


@router.delete("/{form_id}", status_code=204)
async def delete_form_endpoint(
    form_id: int,
    commands: FormCommandHandler = Depends(get_form_commands),
    current_user: User = Depends(require_scope("delete")),
):
    """
    Delete a form.

    Requires authentication (JWT or an API key with the 'delete' scope);
    only the form's owner can delete it, and not with the `viewer` role.
    """
    await commands.delete(DeleteFormCommand(form_id=form_id), actor=current_user)
