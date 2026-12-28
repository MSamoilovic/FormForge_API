"""Write side of the users module: a super_admin manages user accounts.

A role or status change takes effect on the user's next request, with the
tokens and API keys they already have: both are checked against the user's
current role and status on every request.

An admin can't change their own role or deactivate themselves, so the
acting admin always remains: the system can't be left without an active
super_admin through the API.
"""

from dataclasses import dataclass

from app.application.errors import BusinessRuleError, NotFoundError
from app.application.interfaces.unit_of_work import IUnitOfWork
from app.application.interfaces.user_repository import IUserRepository
from app.application.users.access import (
    ASSIGNABLE_ROLES,
    ensure_can_administer_users,
)
from app.domain.entities.user import User, UserRole


@dataclass(frozen=True, slots=True)
class ChangeUserRoleCommand:
    user_id: int
    role: UserRole


@dataclass(frozen=True, slots=True)
class DeactivateUserCommand:
    """The user can no longer log in, refresh tokens or use API keys; their
    keys and data are kept, so `ActivateUserCommand` restores the account."""

    user_id: int


@dataclass(frozen=True, slots=True)
class ActivateUserCommand:
    user_id: int


class UserCommandHandler:
    def __init__(self, users: IUserRepository, uow: IUnitOfWork):
        self._users = users
        self._uow = uow

    async def change_role(self, cmd: ChangeUserRoleCommand, actor: User) -> User:
        user = await self._get_other_user(
            cmd.user_id, actor, "You cannot change your own role"
        )
        if cmd.role not in ASSIGNABLE_ROLES:
            raise BusinessRuleError(
                f"The '{cmd.role}' role can't be assigned until organizations exist"
            )
        user.role = cmd.role
        return await self._save(user)

    async def deactivate(self, cmd: DeactivateUserCommand, actor: User) -> User:
        user = await self._get_other_user(
            cmd.user_id, actor, "You cannot deactivate your own account"
        )
        user.is_active = False
        return await self._save(user)

    async def activate(self, cmd: ActivateUserCommand, actor: User) -> User:
        # Activating oneself is harmless (an inactive admin can't get here),
        # so this doesn't use _get_other_user.
        ensure_can_administer_users(actor)
        user = await self._get_user(cmd.user_id)
        user.is_active = True
        return await self._save(user)

    async def _save(self, user: User) -> User:
        user = await self._users.save(user)
        await self._uow.commit()
        return user

    async def _get_other_user(
        self, user_id: int, actor: User, self_message: str
    ) -> User:
        """Fetch a user other than the actor, for an admin actor.

        Raises PermissionDeniedError for a non-admin actor, NotFoundError for
        an unknown id and BusinessRuleError (`self_message`) if the target is
        the actor.
        """
        ensure_can_administer_users(actor)
        user = await self._get_user(user_id)
        if user.id == actor.id:
            raise BusinessRuleError(self_message)
        return user

    async def _get_user(self, user_id: int) -> User:
        user = await self._users.get_by_id(user_id)
        if user is None:
            raise NotFoundError("User not found")
        return user
