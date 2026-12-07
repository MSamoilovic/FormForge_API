"""Read side of the auth module."""

from collections.abc import Sequence

from app.application.interfaces.user_repository import IUserRepository
from app.domain.entities.api_key import APIKey
from app.domain.entities.user import User


class AuthQueryHandler:
    def __init__(self, users: IUserRepository):
        self._users = users

    async def list_api_keys(self, user: User) -> Sequence[APIKey]:
        """The user's API keys (metadata only: the database has no plaintext)."""
        return await self._users.get_api_keys_by_user_id(user.id)
