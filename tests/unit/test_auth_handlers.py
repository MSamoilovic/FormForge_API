"""AuthCommandHandler and AuthQueryHandler with an in-memory repository."""

import pytest

from app.application.auth.commands import (
    AuthCommandHandler,
    ChangePasswordCommand,
    CreateAPIKeyCommand,
    LoginCommand,
    RefreshTokenCommand,
    RegisterUserCommand,
    RevokeAPIKeyCommand,
    UpdateProfileCommand,
)
from app.application.auth.queries import AuthQueryHandler
from app.application.errors import (
    BusinessRuleError,
    ConflictError,
    InvalidCredentialsError,
    InvalidTokenError,
    NotFoundError,
    PermissionDeniedError,
)
from app.core.passwords import get_password_hash, verify_password
from app.core.tokens import create_access_token, create_refresh_token, decode_token
from app.domain.entities.api_key import KEY_PREFIX_LENGTH, APIKey, hash_api_key
from app.domain.entities.user import UserRole
from tests.support import make_password
from tests.unit.factories import build_user
from tests.unit.fakes import InMemoryUnitOfWork, InMemoryUserRepository

PASSWORD = make_password()
PASSWORD_HASH = get_password_hash(PASSWORD)  # hashed once: bcrypt is slow


@pytest.fixture
def users() -> InMemoryUserRepository:
    return InMemoryUserRepository(
        build_user(1, username="alice", hashed_password=PASSWORD_HASH),
        build_user(
            2, username="inactive", hashed_password=PASSWORD_HASH, is_active=False
        ),
    )


@pytest.fixture
def uow() -> InMemoryUnitOfWork:
    return InMemoryUnitOfWork()


@pytest.fixture
def handler(users, uow) -> AuthCommandHandler:
    return AuthCommandHandler(users, uow)


def _subject(token: str) -> str:
    return decode_token(token)["sub"]


# --- Register ---


async def test_register_creates_a_form_creator_with_a_hashed_password(
    handler, users, uow
):
    password = make_password()
    result = await handler.register(
        RegisterUserCommand(
            email="bob@example.com", username="bob", password=password, full_name="Bob"
        )
    )

    user = result.user
    assert users.users[user.id] is user
    assert user.role == UserRole.FORM_CREATOR
    assert user.is_active is True
    assert user.is_verified is False
    assert uow.commits == 1
    assert user.hashed_password != password
    assert verify_password(password, user.hashed_password)
    assert _subject(result.tokens.access_token) == str(user.id)
    assert decode_token(result.tokens.refresh_token)["type"] == "refresh"


@pytest.mark.parametrize(
    ("email", "username", "message"),
    [
        ("alice@example.com", "new_name", "Email already registered"),
        ("new@example.com", "alice", "Username already taken"),
    ],
    ids=["email", "username"],
)
async def test_register_rejects_duplicates(handler, users, email, username, message):
    with pytest.raises(ConflictError, match=message):
        await handler.register(
            RegisterUserCommand(email=email, username=username, password=PASSWORD)
        )
    assert len(users.users) == 2


# --- Login ---


@pytest.mark.parametrize("login", ["alice", "ALICE", "alice@example.com"])
async def test_login_by_username_or_email(handler, users, login, uow):
    result = await handler.login(LoginCommand(login=login, password=PASSWORD))
    assert result.user.id == 1
    assert result.user.last_login is not None
    assert users.saved_users == 1
    assert uow.commits == 1


@pytest.mark.parametrize(
    ("login", "password"),
    [("alice", make_password()), ("nobody", make_password())],
    ids=["wrong-password", "unknown-user"],
)
async def test_login_with_bad_credentials(handler, login, password):
    # Same error for both, so the response doesn't reveal which users exist.
    with pytest.raises(
        InvalidCredentialsError, match="Incorrect email/username or password"
    ):
        await handler.login(LoginCommand(login=login, password=password))


async def test_login_to_a_deactivated_account(handler):
    with pytest.raises(BusinessRuleError, match="deactivated"):
        await handler.login(LoginCommand(login="inactive", password=PASSWORD))


# --- Refresh ---


async def test_refresh_issues_a_new_pair(handler):
    tokens = await handler.refresh(
        RefreshTokenCommand(refresh_token=create_refresh_token({"sub": "1"}))
    )
    assert _subject(tokens.access_token) == "1"
    assert decode_token(tokens.access_token)["type"] == "access"


@pytest.mark.parametrize(
    ("token", "message"),
    [
        ("not.a.jwt", "Invalid or expired refresh token"),
        (create_access_token({"sub": "1"}), "Invalid token type"),
        (create_refresh_token({}), "Invalid or expired refresh token"),
        (create_refresh_token({"sub": "abc"}), "Invalid or expired refresh token"),
        (create_refresh_token({"sub": "42"}), "Invalid token"),
        (create_refresh_token({"sub": "2"}), "Invalid token"),
    ],
    ids=[
        "garbage",
        "access-token",
        "no-subject",
        "non-numeric-subject",
        "unknown-user",
        "inactive-user",
    ],
)
async def test_refresh_rejects_bad_tokens(handler, token, message):
    with pytest.raises(InvalidTokenError, match=f"^{message}$"):
        await handler.refresh(RefreshTokenCommand(refresh_token=token))


async def test_refresh_lets_infrastructure_errors_through(users):
    # A database failure must not look like an expired session (a 401).
    async def broken(user_id):
        raise RuntimeError("database down")

    users.get_by_id = broken
    with pytest.raises(RuntimeError, match="database down"):
        await AuthCommandHandler(users, InMemoryUnitOfWork()).refresh(
            RefreshTokenCommand(refresh_token=create_refresh_token({"sub": "1"}))
        )


# --- Profile ---


async def test_change_password(handler, users, uow):
    alice, new_password = users.users[1], make_password()
    await handler.change_password(
        ChangePasswordCommand(old_password=PASSWORD, new_password=new_password),
        actor=alice,
    )
    assert verify_password(new_password, alice.hashed_password)
    assert users.saved_users == 1
    assert uow.commits == 1


async def test_change_password_with_a_wrong_old_password(handler, users, uow):
    alice = users.users[1]
    before = alice.hashed_password
    with pytest.raises(BusinessRuleError, match="Incorrect password"):
        await handler.change_password(
            ChangePasswordCommand(
                old_password=make_password(), new_password=make_password()
            ),
            actor=alice,
        )
    assert alice.hashed_password == before
    assert uow.commits == 0


async def test_update_profile_none_keeps_the_current_value(handler, users):
    alice = users.users[1]
    alice.full_name = "Alice A."
    user = await handler.update_profile(
        UpdateProfileCommand(full_name=None, username="alice_new"), actor=alice
    )
    assert user.full_name == "Alice A."
    assert user.username == "alice_new"


async def test_update_profile_keeping_own_username_is_fine(handler, users):
    alice = users.users[1]
    user = await handler.update_profile(
        UpdateProfileCommand(username="alice"), actor=alice
    )
    assert user.username == "alice"


async def test_update_profile_rejects_a_taken_username(handler, users):
    alice = users.users[1]
    with pytest.raises(ConflictError, match="Username already taken"):
        await handler.update_profile(
            UpdateProfileCommand(username="inactive"), actor=alice
        )
    assert alice.username == "alice"


# --- API keys ---


async def test_create_api_key_stores_only_the_hash(handler, users, uow):
    alice = users.users[1]
    created = await handler.create_api_key(
        CreateAPIKeyCommand(name="ci", scopes=("read", "write"), expires_in_days=30),
        actor=alice,
    )

    key, stored = created.plaintext_key, created.api_key
    assert key.startswith("ff_")
    assert stored.key_hash == hash_api_key(key)
    assert stored.key_prefix == key[:KEY_PREFIX_LENGTH]
    assert key not in vars(stored).values()  # the plaintext is not on the entity
    assert stored.user_id == alice.id
    assert stored.scopes == ["read", "write"]
    assert stored.expires_at is not None
    assert uow.commits == 1


async def test_create_api_key_without_expiry(handler, users):
    created = await handler.create_api_key(
        CreateAPIKeyCommand(name="ci", scopes=("read",)), actor=users.users[1]
    )
    assert created.api_key.expires_at is None


@pytest.mark.parametrize(
    ("scopes", "denied"),
    [
        (("read", "write"), "'write'"),
        (("delete",), "'delete'"),
        (("write", "delete"), "'write', 'delete'"),
    ],
    ids=["write", "delete", "both"],
)
async def test_viewer_cannot_create_keys_with_authoring_scopes(
    handler, users, scopes, denied
):
    # write/delete only serve form authoring, which a viewer may not do: the
    # key would fail on every request that needs the scope.
    viewer = await users.add(build_user(3, role=UserRole.VIEWER))
    with pytest.raises(PermissionDeniedError, match=f"scope: {denied}$"):
        await handler.create_api_key(
            CreateAPIKeyCommand(name="ci", scopes=scopes), actor=viewer
        )
    assert users.api_keys == {}


async def test_viewer_can_create_a_read_key(handler, users):
    viewer = await users.add(build_user(3, role=UserRole.VIEWER))
    created = await handler.create_api_key(
        CreateAPIKeyCommand(name="ci", scopes=("read",)), actor=viewer
    )
    assert created.api_key.scopes == ["read"]


async def test_revoke_api_key(handler, users, uow):
    key = users.add_key(APIKey(user_id=1, name="k", is_active=True))
    await handler.revoke_api_key(
        RevokeAPIKeyCommand(key_id=key.id), actor=users.users[1]
    )
    assert key.is_active is False
    assert users.saved_keys == 1
    assert uow.commits == 1


async def test_revoke_someone_elses_key(handler, users):
    key = users.add_key(APIKey(user_id=1, name="k", is_active=True))
    with pytest.raises(PermissionDeniedError, match="Access denied"):
        await handler.revoke_api_key(
            RevokeAPIKeyCommand(key_id=key.id), actor=users.users[2]
        )
    assert key.is_active is True


async def test_revoke_missing_key(handler, users):
    with pytest.raises(NotFoundError, match="API key not found"):
        await handler.revoke_api_key(
            RevokeAPIKeyCommand(key_id=99), actor=users.users[1]
        )


async def test_list_api_keys_returns_only_the_users_keys(users):
    users.add_key(APIKey(user_id=1, name="mine"))
    users.add_key(APIKey(user_id=2, name="theirs"))
    keys = await AuthQueryHandler(users).list_api_keys(users.users[1])
    assert [k.name for k in keys] == ["mine"]
