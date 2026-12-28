"""UserCommandHandler and UserQueryHandler (user administration) with an
in-memory repository."""

import pytest

from app.application.errors import (
    BusinessRuleError,
    NotFoundError,
    PermissionDeniedError,
)
from app.application.users.access import can_administer_users
from app.application.users.commands import (
    ActivateUserCommand,
    ChangeUserRoleCommand,
    DeactivateUserCommand,
    UserCommandHandler,
)
from app.application.users.queries import UserQueryHandler
from app.domain.entities.user import UserRole
from tests.unit.factories import build_user
from tests.unit.fakes import InMemoryUnitOfWork, InMemoryUserRepository

ADMIN, CREATOR, VIEWER = 1, 2, 3


@pytest.fixture
def users() -> InMemoryUserRepository:
    return InMemoryUserRepository(
        build_user(VIEWER, role=UserRole.VIEWER),
        build_user(ADMIN, role=UserRole.SUPER_ADMIN),
        build_user(CREATOR),
    )


@pytest.fixture
def uow() -> InMemoryUnitOfWork:
    return InMemoryUnitOfWork()


@pytest.fixture
def commands(users, uow) -> UserCommandHandler:
    return UserCommandHandler(users, uow)


@pytest.fixture
def queries(users) -> UserQueryHandler:
    return UserQueryHandler(users)


@pytest.mark.parametrize(
    ("role", "allowed"),
    [
        (UserRole.SUPER_ADMIN, True),
        (UserRole.ORG_ADMIN, False),  # no rights of its own until Phase H
        (UserRole.FORM_CREATOR, False),
        (UserRole.VIEWER, False),
    ],
)
def test_can_administer_users(role: UserRole, allowed: bool):
    assert can_administer_users(build_user(1, role=role)) is allowed


# --- Queries ---


async def test_list_all_is_ordered_by_id(queries, users):
    listed = await queries.list_all(actor=users.users[ADMIN])
    assert [u.id for u in listed] == [ADMIN, CREATOR, VIEWER]


async def test_get(queries, users):
    user = await queries.get(VIEWER, actor=users.users[ADMIN])
    assert user is users.users[VIEWER]


async def test_get_missing_user(queries, users):
    with pytest.raises(NotFoundError, match="User not found"):
        await queries.get(99, actor=users.users[ADMIN])


@pytest.mark.parametrize("actor_id", [CREATOR, VIEWER])
async def test_queries_need_a_super_admin(queries, users, actor_id):
    actor = users.users[actor_id]
    with pytest.raises(PermissionDeniedError, match="super_admin"):
        await queries.list_all(actor=actor)
    # Checked before the lookup, so an unknown id gives the same answer.
    with pytest.raises(PermissionDeniedError):
        await queries.get(99, actor=actor)


# --- Change role ---


@pytest.mark.parametrize(
    "role", [UserRole.VIEWER, UserRole.FORM_CREATOR, UserRole.SUPER_ADMIN]
)
async def test_change_role(commands, users, role, uow):
    user = await commands.change_role(
        ChangeUserRoleCommand(user_id=CREATOR, role=role), actor=users.users[ADMIN]
    )
    assert user is users.users[CREATOR]
    assert user.role == role
    assert users.saved_users == 1
    assert uow.commits == 1


async def test_org_admin_cannot_be_assigned_yet(commands, users):
    with pytest.raises(BusinessRuleError, match="'org_admin'"):
        await commands.change_role(
            ChangeUserRoleCommand(user_id=CREATOR, role=UserRole.ORG_ADMIN),
            actor=users.users[ADMIN],
        )
    assert users.users[CREATOR].role == UserRole.FORM_CREATOR


async def test_admin_cannot_change_own_role(commands, users, uow):
    admin = users.users[ADMIN]
    with pytest.raises(BusinessRuleError, match="your own role"):
        await commands.change_role(
            ChangeUserRoleCommand(user_id=ADMIN, role=UserRole.VIEWER), actor=admin
        )
    assert admin.role == UserRole.SUPER_ADMIN
    assert users.saved_users == 0
    assert uow.commits == 0


async def test_change_role_of_missing_user(commands, users):
    with pytest.raises(NotFoundError, match="User not found"):
        await commands.change_role(
            ChangeUserRoleCommand(user_id=99, role=UserRole.VIEWER),
            actor=users.users[ADMIN],
        )


# --- Deactivate / activate ---


async def test_deactivate_and_activate(commands, users, uow):
    admin, user = users.users[ADMIN], users.users[CREATOR]

    result = await commands.deactivate(
        DeactivateUserCommand(user_id=CREATOR), actor=admin
    )
    assert result is user
    assert user.is_active is False

    await commands.activate(ActivateUserCommand(user_id=CREATOR), actor=admin)
    assert user.is_active is True
    assert users.saved_users == 2
    assert uow.commits == 2


async def test_admin_cannot_deactivate_themselves(commands, users):
    admin = users.users[ADMIN]
    with pytest.raises(BusinessRuleError, match="your own account"):
        await commands.deactivate(DeactivateUserCommand(user_id=ADMIN), actor=admin)
    assert admin.is_active is True


@pytest.mark.parametrize(
    ("method", "command"),
    [
        ("deactivate", DeactivateUserCommand(user_id=99)),
        ("activate", ActivateUserCommand(user_id=99)),
    ],
    ids=["deactivate", "activate"],
)
async def test_status_change_of_missing_user(commands, users, method, command):
    with pytest.raises(NotFoundError, match="User not found"):
        await getattr(commands, method)(command, actor=users.users[ADMIN])


@pytest.mark.parametrize("actor_id", [CREATOR, VIEWER])
async def test_commands_need_a_super_admin(commands, users, actor_id, uow):
    actor, target = users.users[actor_id], users.users[ADMIN]
    with pytest.raises(PermissionDeniedError, match="super_admin"):
        await commands.change_role(
            ChangeUserRoleCommand(user_id=ADMIN, role=UserRole.VIEWER), actor=actor
        )
    with pytest.raises(PermissionDeniedError):
        await commands.deactivate(DeactivateUserCommand(user_id=ADMIN), actor=actor)
    with pytest.raises(PermissionDeniedError):
        await commands.activate(ActivateUserCommand(user_id=ADMIN), actor=actor)
    assert target.role == UserRole.SUPER_ADMIN
    assert target.is_active is True
    assert users.saved_users == 0
    assert uow.commits == 0
