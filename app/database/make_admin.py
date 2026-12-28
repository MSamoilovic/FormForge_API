"""
Give an existing user the `super_admin` role, from the command line.

Bootstraps the first admin (registration always creates a `form_creator`);
from then on, roles change through the admin API (`/api/admin/users`).
Run: uv run make-admin <username or email>
"""

from app.domain.entities.user import User, UserRole
from app.infrastructure.database.session import SessionLocal
from app.infrastructure.repositories.user_repository import UserRepository


async def make_admin(login: str) -> User | None:
    """Make the user with this username or email a super_admin and return
    them, or return None if there is no such user."""
    async with SessionLocal() as db:
        users = UserRepository(db)
        user = await users.get_by_login(login)
        if user is None:
            return None
        user.role = UserRole.SUPER_ADMIN
        user = await users.save(user)
        await db.commit()
        return user
