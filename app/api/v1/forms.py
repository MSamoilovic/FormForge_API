
from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import get_form_service
from app.api.form_schema import FormSchemaCreate, FormSchemaResponse
from app.application.services.form_service import FormService
from app.core.security import get_current_user_optional, require_scope
from app.domain.models.user import User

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
    service: FormService = Depends(get_form_service),
    current_user: User = Depends(require_scope("write")),
):
    """
    Create a new form.

    Requires authentication (JWT or an API key with the 'write' scope);
    the form is owned by the user who creates it.
    """
    return await service.create_form(form, owner_id=current_user.id)


@router.get("", response_model=list[FormSchemaResponse])
@router.get("/", response_model=list[FormSchemaResponse], include_in_schema=False)
async def read_forms(
    service: FormService = Depends(get_form_service),
    current_user: User | None = Depends(get_current_user_optional),
):
    """
    Return a list of forms.

    If the user is logged in, returns only their forms.
    Otherwise, returns all public forms.
    """
    if current_user:
        return await service.get_forms_by_owner(current_user.id)
    return await service.get_all_forms()


@router.get("/{form_id}", response_model=FormSchemaResponse)
async def read_form(form_id: int, service: FormService = Depends(get_form_service)):
    """
    Return a form by ID.

    Forms are publicly readable (needed so they can be filled in).
    """
    db_form = await service.get_form_by_id(form_id)
    if db_form is None:
        raise HTTPException(status_code=404, detail="Form not found")
    return db_form


@router.put("/{form_id}", response_model=FormSchemaResponse, status_code=200)
async def update_form(
    form_id: int,
    form: FormSchemaCreate,
    service: FormService = Depends(get_form_service),
    current_user: User = Depends(require_scope("write")),
):
    """
    Update an existing form.

    Requires authentication (JWT or an API key with the 'write' scope);
    only the form's owner can update it.
    """
    return await service.update_form(
        form_id=form_id, form_data=form, user_id=current_user.id
    )


@router.delete("/{form_id}", status_code=204)
async def delete_form_endpoint(
    form_id: int,
    service: FormService = Depends(get_form_service),
    current_user: User = Depends(require_scope("delete")),
):
    """
    Delete a form.

    Requires authentication (JWT or an API key with the 'delete' scope);
    only the form's owner can delete it.
    """
    await service.delete_form(form_id=form_id, user_id=current_user.id)
