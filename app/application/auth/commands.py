"""Write side of the auth module: commands and their handler.

Input format (password strength, username characters, allowed scopes) is
validated by the API schemas; a command holds input that already passed.
"""

from dataclasses import dataclass
from datetime import timedelta
from secrets import token_urlsafe

from app.application.auth.results import AuthResult, CreatedAPIKey, TokenPair
from app.application.errors import (
    BusinessRuleError,
    ConflictError,
    InvalidCredentialsError,
    InvalidTokenError,
    NotFoundError,
    PermissionDeniedError,
)
from app.application.forms.access import can_author_forms
from app.application.interfaces.unit_of_work import IUnitOfWork
from app.application.interfaces.user_repository import IUserRepository
from app.core.passwords import get_password_hash, verify_password
from app.core.time import utcnow
from app.core.tokens import (
    TokenError,
    create_access_token,
    create_refresh_token,
    decode_token,
)
from app.domain.entities.api_key import (
    KEY_PREFIX_LENGTH,
    APIKey,
    APIKeyScope,
    hash_api_key,
)
from app.domain.entities.user import User, UserRole

# Scopes whose endpoints all author forms (create, update, delete), so a key
# with them is useless to a role that may not author forms.
AUTHORING_SCOPES: frozenset[APIKeyScope] = frozenset({"write", "delete"})


@dataclass(frozen=True, slots=True)
class RegisterUserCommand:
    email: str
    username: str
    password: str
    full_name: str | None = None


@dataclass(frozen=True, slots=True)
class LoginCommand:
    login: str  # email or username
    password: str


@dataclass(frozen=True, slots=True)
class RefreshTokenCommand:
    refresh_token: str


@dataclass(frozen=True, slots=True)
class ChangePasswordCommand:
    old_password: str
    new_password: str


@dataclass(frozen=True, slots=True)
class UpdateProfileCommand:
    """`None` means "keep the current value", so a name can't be cleared
    here; `username` can never be empty anyway."""

    full_name: str | None = None
    username: str | None = None


@dataclass(frozen=True, slots=True)
class CreateAPIKeyCommand:
    name: str
    scopes: tuple[APIKeyScope, ...]
    expires_in_days: int | None = None


@dataclass(frozen=True, slots=True)
class RevokeAPIKeyCommand:
    key_id: int


class AuthCommandHandler:
    def __init__(self, users: IUserRepository, uow: IUnitOfWork):
        self._users = users
        self._uow = uow

    # --- Registration & login ---

    async def register(self, cmd: RegisterUserCommand) -> AuthResult:
        if await self._users.get_by_email(cmd.email):
            raise ConflictError("Email already registered")
        if await self._users.get_by_username(cmd.username):
            raise ConflictError("Username already taken")

        user = await self._users.add(
            User(
                email=cmd.email,
                username=cmd.username,
                hashed_password=get_password_hash(cmd.password),
                full_name=cmd.full_name,
                role=UserRole.FORM_CREATOR,
                is_active=True,
                is_verified=False,
            )
        )
        await self._uow.commit()
        return AuthResult(user=user, tokens=self._issue_tokens(user))

    async def login(self, cmd: LoginCommand) -> AuthResult:
        user = await self._users.get_by_login(cmd.login)
        if not user or not verify_password(cmd.password, user.hashed_password):
            raise InvalidCredentialsError("Incorrect email/username or password")
        if not user.is_active:
            raise BusinessRuleError("User account is deactivated")

        user.last_login = utcnow()
        await self._users.save(user)
        await self._uow.commit()
        return AuthResult(user=user, tokens=self._issue_tokens(user))

    async def refresh(self, cmd: RefreshTokenCommand) -> TokenPair:
        """Issue a new token pair for a valid refresh token.

        Only token problems become InvalidTokenError; anything else (e.g. the
        database being down) propagates, so it isn't mistaken for an expired
        session.
        """
        try:
            payload = decode_token(cmd.refresh_token)
        except TokenError:
            raise InvalidTokenError("Invalid or expired refresh token") from None

        if payload.get("type") != "refresh":
            raise InvalidTokenError("Invalid token type")

        try:
            user_id = int(payload.get("sub"))
        except (TypeError, ValueError):
            raise InvalidTokenError("Invalid or expired refresh token") from None

        user = await self._users.get_by_id(user_id)
        if not user or not user.is_active:
            raise InvalidTokenError("Invalid token")
        return self._issue_tokens(user)

    # --- Profile ---

    async def change_password(self, cmd: ChangePasswordCommand, actor: User) -> None:
        if not verify_password(cmd.old_password, actor.hashed_password):
            raise BusinessRuleError("Incorrect password")
        actor.hashed_password = get_password_hash(cmd.new_password)
        await self._users.save(actor)
        await self._uow.commit()

    async def update_profile(self, cmd: UpdateProfileCommand, actor: User) -> User:
        if cmd.full_name is not None:
            actor.full_name = cmd.full_name

        if cmd.username is not None:
            existing = await self._users.get_by_username(cmd.username)
            if existing and existing.id != actor.id:
                raise ConflictError("Username already taken")
            actor.username = cmd.username

        actor = await self._users.save(actor)
        await self._uow.commit()
        return actor

    # --- API keys ---

    async def create_api_key(
        self, cmd: CreateAPIKeyCommand, actor: User
    ) -> CreatedAPIKey:
        """Raises PermissionDeniedError when the actor's role can't author
        forms and a requested scope only serves authoring: such a key would
        fail on every request that needs the scope."""
        authoring_scopes = [s for s in cmd.scopes if s in AUTHORING_SCOPES]
        if authoring_scopes and not can_author_forms(actor):
            raise PermissionDeniedError(
                "Your role does not allow API keys with the scope: "
                + ", ".join(f"'{s}'" for s in authoring_scopes)
            )

        key = f"ff_{token_urlsafe(32)}"
        expires_at = (
            utcnow() + timedelta(days=cmd.expires_in_days)
            if cmd.expires_in_days
            else None
        )
        api_key = await self._users.add_api_key(
            APIKey(
                key_hash=hash_api_key(key),
                key_prefix=key[:KEY_PREFIX_LENGTH],
                name=cmd.name,
                user_id=actor.id,
                scopes=list(cmd.scopes),
                expires_at=expires_at,
            )
        )
        await self._uow.commit()
        return CreatedAPIKey(api_key=api_key, plaintext_key=key)

    async def revoke_api_key(self, cmd: RevokeAPIKeyCommand, actor: User) -> None:
        api_key = await self._users.get_api_key_by_id(cmd.key_id)
        if not api_key:
            raise NotFoundError("API key not found")
        if api_key.user_id != actor.id:
            raise PermissionDeniedError("Access denied")

        api_key.is_active = False
        await self._users.save_api_key(api_key)
        await self._uow.commit()

    @staticmethod
    def _issue_tokens(user: User) -> TokenPair:
        subject = {"sub": str(user.id)}
        return TokenPair(
            access_token=create_access_token(data=subject),
            refresh_token=create_refresh_token(data=subject),
        )
