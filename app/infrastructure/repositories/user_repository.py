from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.application.interfaces.user_repository import IUserRepository
from app.domain.entities.api_key import APIKey
from app.domain.entities.user import User


class UserRepository(IUserRepository):
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_by_id(self, user_id: int) -> User | None:
        result = await self.db.execute(select(User).filter(User.id == user_id))
        return result.scalar_one_or_none()

    async def get_all(self) -> Sequence[User]:
        result = await self.db.execute(select(User).order_by(User.id))
        return result.scalars().all()

    async def get_by_email(self, email: str) -> User | None:
        result = await self.db.execute(select(User).filter(User.email == email))
        return result.scalar_one_or_none()

    async def get_by_username(self, username: str) -> User | None:
        result = await self.db.execute(select(User).filter(User.username == username))
        return result.scalar_one_or_none()

    async def get_by_login(self, login: str) -> User | None:
        login_lower = login.lower()
        result = await self.db.execute(
            select(User).filter((User.email == login) | (User.username == login_lower))
        )
        return result.scalar_one_or_none()

    async def add(self, user: User) -> User:
        self.db.add(user)
        await self.db.commit()
        await self.db.refresh(user)
        return user

    async def save(self, user: User) -> User:
        await self.db.commit()
        await self.db.refresh(user)
        return user

    async def get_api_key_by_id(self, key_id: int) -> APIKey | None:
        result = await self.db.execute(select(APIKey).filter(APIKey.id == key_id))
        return result.scalar_one_or_none()

    async def get_api_keys_by_user_id(self, user_id: int) -> Sequence[APIKey]:
        result = await self.db.execute(select(APIKey).filter(APIKey.user_id == user_id))
        return result.scalars().all()

    async def add_api_key(self, api_key: APIKey) -> APIKey:
        self.db.add(api_key)
        await self.db.commit()
        await self.db.refresh(api_key)
        return api_key

    async def save_api_key(self, api_key: APIKey) -> None:
        await self.db.commit()
