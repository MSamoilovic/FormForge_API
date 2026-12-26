"""
Auth API endpoints for registration, login, and user management.
"""

from fastapi import APIRouter, Depends, status

from app.api.auth_schema import (
    APIKeyCreate,
    APIKeyCreatedResponse,
    APIKeyResponse,
    MessageResponse,
    PasswordChange,
    TokenRefresh,
    TokenResponse,
    UserLogin,
    UserRegister,
    UserResponse,
    UserUpdate,
    UserWithTokenResponse,
)
from app.api.deps import get_auth_commands, get_auth_queries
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
from app.application.auth.results import AuthResult, CreatedAPIKey, TokenPair
from app.core.config import settings
from app.core.rate_limit import SlidingWindowLimiter, rate_limit_per_ip
from app.core.security import get_current_user
from app.domain.entities.user import User

router = APIRouter(prefix="/auth", tags=["Authentication"])

# Per client IP, one budget per route: password guessing on /login, mass
# sign-ups on /register. Every attempt counts, successful or not.
login_limiter = SlidingWindowLimiter(
    limit=settings.AUTH_RATE_LIMIT_REQUESTS,
    window_seconds=settings.AUTH_RATE_LIMIT_WINDOW_SECONDS,
)
register_limiter = SlidingWindowLimiter(
    limit=settings.AUTH_RATE_LIMIT_REQUESTS,
    window_seconds=settings.AUTH_RATE_LIMIT_WINDOW_SECONDS,
)


# --- Result -> response mapping ---


def _to_token_response(tokens: TokenPair) -> TokenResponse:
    return TokenResponse(
        access_token=tokens.access_token, refresh_token=tokens.refresh_token
    )


def _to_user_with_tokens(result: AuthResult) -> UserWithTokenResponse:
    return UserWithTokenResponse(
        access_token=result.tokens.access_token,
        refresh_token=result.tokens.refresh_token,
        user=UserResponse.model_validate(result.user),
    )


def _to_api_key_created(created: CreatedAPIKey) -> APIKeyCreatedResponse:
    api_key = created.api_key
    return APIKeyCreatedResponse(
        id=api_key.id,
        key=created.plaintext_key,
        key_prefix=api_key.key_prefix,
        name=api_key.name,
        scopes=api_key.scopes,
        expires_at=api_key.expires_at,
    )


# --- Registration & Login ---


@router.post(
    "/register",
    response_model=UserWithTokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register new user",
    description="Create a new user account and return authentication tokens.",
    dependencies=[Depends(rate_limit_per_ip(register_limiter))],
)
async def register(
    user_data: UserRegister,
    commands: AuthCommandHandler = Depends(get_auth_commands),
):
    """
    Register a new user.

    - **email**: Valid email address (must be unique)
    - **username**: 3-50 characters; letters, digits, and underscores only
    - **password**: Min 8 characters; must contain an uppercase letter, a lowercase letter, and a digit
    - **full_name**: Optional, the user's full name
    """
    result = await commands.register(
        RegisterUserCommand(
            email=user_data.email,
            username=user_data.username,
            password=user_data.password,
            full_name=user_data.full_name,
        )
    )
    return _to_user_with_tokens(result)


@router.post(
    "/login",
    response_model=UserWithTokenResponse,
    summary="Login user",
    description="Authenticate user with email or username and return access and refresh tokens.",
    dependencies=[Depends(rate_limit_per_ip(login_limiter))],
)
async def login(
    login_data: UserLogin,
    commands: AuthCommandHandler = Depends(get_auth_commands),
):
    """
    Log a user in with email/username and password.

    - **login**: Email address or username
    - **password**: The user's password

    Returns an access token (short-lived) and a refresh token (long-lived).
    """
    result = await commands.login(
        LoginCommand(login=login_data.login, password=login_data.password)
    )
    return _to_user_with_tokens(result)


@router.post(
    "/refresh",
    response_model=TokenResponse,
    summary="Refresh access token",
    description="Use refresh token to get a new access token.",
)
async def refresh_token(
    token_data: TokenRefresh,
    commands: AuthCommandHandler = Depends(get_auth_commands),
):
    """
    Refresh the access token using a refresh token.

    Used when the access token expires, to get a new one
    without re-entering the password.
    """
    tokens = await commands.refresh(
        RefreshTokenCommand(refresh_token=token_data.refresh_token)
    )
    return _to_token_response(tokens)


# --- Current User Profile ---


@router.get(
    "/me",
    response_model=UserResponse,
    summary="Get current user",
    description="Get the currently authenticated user's information.",
)
async def get_me(current_user: User = Depends(get_current_user)):
    """
    Return information about the currently logged-in user.

    Requires a valid access token in the Authorization header.
    """
    return current_user


@router.put(
    "/me",
    response_model=UserResponse,
    summary="Update current user",
    description="Update the currently authenticated user's profile.",
)
async def update_me(
    update_data: UserUpdate,
    current_user: User = Depends(get_current_user),
    commands: AuthCommandHandler = Depends(get_auth_commands),
):
    """
    Update the current user's profile.

    Editable fields:
    - **full_name**: Full name
    - **username**: Username (must be unique)
    """
    command = UpdateProfileCommand(
        full_name=update_data.full_name, username=update_data.username
    )
    return await commands.update_profile(command, actor=current_user)


@router.post(
    "/change-password",
    response_model=MessageResponse,
    summary="Change password",
    description="Change the current user's password.",
)
async def change_password(
    password_data: PasswordChange,
    current_user: User = Depends(get_current_user),
    commands: AuthCommandHandler = Depends(get_auth_commands),
):
    """
    Change the current user's password.

    - **old_password**: Current password, for verification
    - **new_password**: New password (min 8 characters; must contain an uppercase letter, a lowercase letter, and a digit)
    """
    command = ChangePasswordCommand(
        old_password=password_data.old_password,
        new_password=password_data.new_password,
    )
    await commands.change_password(command, actor=current_user)
    return MessageResponse(message="Password changed successfully")


# --- API Keys Management ---


@router.post(
    "/api-keys",
    response_model=APIKeyCreatedResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create API key",
    description="Create a new API key for programmatic access.",
)
async def create_api_key(
    key_data: APIKeyCreate,
    current_user: User = Depends(get_current_user),
    commands: AuthCommandHandler = Depends(get_auth_commands),
):
    """
    Create a new API key for programmatic access.

    ⚠️ **IMPORTANT**: The key is shown only once! Store it somewhere safe.

    - **name**: Description of what the key is used for
    - **scopes**: List of permissions (read, write, delete)
    - **expires_in_days**: Optional, how many days the key is valid (1-365)
    """
    command = CreateAPIKeyCommand(
        name=key_data.name,
        scopes=tuple(key_data.scopes),
        expires_in_days=key_data.expires_in_days,
    )
    created = await commands.create_api_key(command, actor=current_user)
    return _to_api_key_created(created)


@router.get(
    "/api-keys",
    response_model=list[APIKeyResponse],
    summary="List API keys",
    description="List all API keys for the current user.",
)
async def list_api_keys(
    current_user: User = Depends(get_current_user),
    queries: AuthQueryHandler = Depends(get_auth_queries),
):
    """
    List all API keys of the current user.

    Does not return the keys themselves, only their metadata.
    """
    return await queries.list_api_keys(current_user)


@router.delete(
    "/api-keys/{key_id}",
    response_model=MessageResponse,
    summary="Revoke API key",
    description="Deactivate an API key.",
)
async def revoke_api_key(
    key_id: int,
    current_user: User = Depends(get_current_user),
    commands: AuthCommandHandler = Depends(get_auth_commands),
):
    """
    Deactivate an API key.

    A deactivated key can no longer be used for authentication.
    """
    await commands.revoke_api_key(
        RevokeAPIKeyCommand(key_id=key_id), actor=current_user
    )
    return MessageResponse(message="API key revoked successfully")
