"""
Admin API endpoints: user management for a `super_admin`.

JWT only (`require_role`): an API key can't administer users. The handlers
check the role again, so the rule doesn't depend on the route.
"""

from fastapi import APIRouter, Depends

from app.api.admin_schema import UserRoleUpdate
from app.api.auth_schema import UserResponse
from app.api.deps import get_user_commands, get_user_queries
from app.application.users.commands import (
    ActivateUserCommand,
    ChangeUserRoleCommand,
    DeactivateUserCommand,
    UserCommandHandler,
)
from app.application.users.queries import UserQueryHandler
from app.core.security import require_role
from app.domain.entities.user import User, UserRole

router = APIRouter(prefix="/admin/users", tags=["Admin"])

require_super_admin = require_role([UserRole.SUPER_ADMIN])


@router.get(
    "",
    response_model=list[UserResponse],
    summary="List users",
)
@router.get("/", response_model=list[UserResponse], include_in_schema=False)
async def list_users(
    current_user: User = Depends(require_super_admin),
    queries: UserQueryHandler = Depends(get_user_queries),
):
    """
    List all users, oldest account first.

    Requires a JWT of a `super_admin`.
    """
    return await queries.list_all(actor=current_user)


@router.get(
    "/{user_id}",
    response_model=UserResponse,
    summary="Get user",
)
async def get_user(
    user_id: int,
    current_user: User = Depends(require_super_admin),
    queries: UserQueryHandler = Depends(get_user_queries),
):
    """
    Get one user.

    Requires a JWT of a `super_admin`.
    """
    return await queries.get(user_id, actor=current_user)


@router.put(
    "/{user_id}/role",
    response_model=UserResponse,
    summary="Change user role",
)
async def change_user_role(
    user_id: int,
    body: UserRoleUpdate,
    current_user: User = Depends(require_super_admin),
    commands: UserCommandHandler = Depends(get_user_commands),
):
    """
    Change another user's role. It applies from the user's next request,
    to the tokens and API keys they already have.

    Requires a JWT of a `super_admin`.

    - **role**: `super_admin`, `form_creator` or `viewer`. `org_admin` is
      refused (400) until organizations exist.

    An admin can't change their own role (400).
    """
    return await commands.change_role(
        ChangeUserRoleCommand(user_id=user_id, role=body.role), actor=current_user
    )


@router.post(
    "/{user_id}/deactivate",
    response_model=UserResponse,
    summary="Deactivate user",
)
async def deactivate_user(
    user_id: int,
    current_user: User = Depends(require_super_admin),
    commands: UserCommandHandler = Depends(get_user_commands),
):
    """
    Deactivate another user's account. From the next request the user can't
    log in, refresh a token or use an API key. Keys, forms and submissions
    are kept, so activating the account restores everything.

    Requires a JWT of a `super_admin`.

    An admin can't deactivate themselves (400).
    """
    return await commands.deactivate(
        DeactivateUserCommand(user_id=user_id), actor=current_user
    )


@router.post(
    "/{user_id}/activate",
    response_model=UserResponse,
    summary="Activate user",
)
async def activate_user(
    user_id: int,
    current_user: User = Depends(require_super_admin),
    commands: UserCommandHandler = Depends(get_user_commands),
):
    """
    Reactivate a deactivated account (no effect on an active one).

    Requires a JWT of a `super_admin`.
    """
    return await commands.activate(
        ActivateUserCommand(user_id=user_id), actor=current_user
    )
