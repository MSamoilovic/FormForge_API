"""Access rules for user administration."""

from app.application.errors import PermissionDeniedError
from app.domain.entities.user import User, UserRole

# Roles an administrator may assign. `org_admin` has no rights of its own
# until organizations arrive (roadmap Phase H), so it can't be handed out yet.
ASSIGNABLE_ROLES: frozenset[UserRole] = frozenset(
    {UserRole.SUPER_ADMIN, UserRole.FORM_CREATOR, UserRole.VIEWER}
)


def can_administer_users(user: User) -> bool:
    """Whether `user` may list users, change their roles and (de)activate them."""
    return user.role == UserRole.SUPER_ADMIN


def ensure_can_administer_users(user: User) -> None:
    """Raise PermissionDeniedError unless `can_administer_users(user)`."""
    if not can_administer_users(user):
        raise PermissionDeniedError("Only a super_admin can manage users")
