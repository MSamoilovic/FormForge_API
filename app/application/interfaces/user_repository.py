from abc import ABC, abstractmethod
from collections.abc import Sequence

from app.domain.entities.api_key import APIKey
from app.domain.entities.user import User


class IUserRepository(ABC):
    @abstractmethod
    async def get_by_id(self, user_id: int) -> User | None:
        pass

    @abstractmethod
    async def get_all(self) -> Sequence[User]:
        """Every user, ordered by id (oldest account first)."""

    @abstractmethod
    async def get_by_email(self, email: str) -> User | None:
        pass

    @abstractmethod
    async def get_by_username(self, username: str) -> User | None:
        pass

    @abstractmethod
    async def get_by_login(self, login: str) -> User | None:
        """Find a user by email OR username (for login)."""

    @abstractmethod
    async def add(self, user: User) -> User:
        """Stage a new user and return it with its generated id."""

    @abstractmethod
    async def save(self, user: User) -> User:
        """Flush changes to an existing user and return it refreshed."""

    @abstractmethod
    async def get_api_key_by_id(self, key_id: int) -> APIKey | None:
        pass

    @abstractmethod
    async def get_api_keys_by_user_id(self, user_id: int) -> Sequence[APIKey]:
        pass

    @abstractmethod
    async def add_api_key(self, api_key: APIKey) -> APIKey:
        """Stage a new API key and return it with its generated id."""

    @abstractmethod
    async def save_api_key(self, api_key: APIKey) -> None:
        """Flush changes to an existing API key."""
