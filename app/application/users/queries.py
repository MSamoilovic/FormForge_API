"""Read side of the users module (administration of user accounts)."""

from collections.abc import Sequence

from app.application.errors import NotFoundError
from app.application.interfaces.user_repository import IUserRepository
from app.application.users.access import ensure_can_administer_users
from app.domain.entities.user import User


class UserQueryHandler:
    def __init__(self, users: IUserRepository):
        self._users = users

    async def list_all(self, actor: User) -> Sequence[User]:
        """Every user, oldest account first. Only for a super_admin."""
        ensure_can_administer_users(actor)
        return await self._users.get_all()

    async def get(self, user_id: int, actor: User) -> User:
        """Raise PermissionDeniedError for a non-admin actor (before looking
        the user up, so ids can't be probed) and NotFoundError for an
        unknown id."""
        ensure_can_administer_users(actor)
        user = await self._users.get_by_id(user_id)
        if user is None:
            raise NotFoundError("User not found")
        return user
