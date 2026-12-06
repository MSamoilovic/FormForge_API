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
from app.api.deps import get_auth_service
from app.application.services.auth_service import AuthService
from app.core.security import get_current_user
from app.domain.entities.user import User

router = APIRouter(prefix="/auth", tags=["Authentication"])


# --- Registration & Login ---


@router.post(
    "/register",
    response_model=UserWithTokenResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Register new user",
    description="Create a new user account and return authentication tokens.",
)
async def register(
    user_data: UserRegister, service: AuthService = Depends(get_auth_service)
):
    """
    Register a new user.

    - **email**: Valid email address (must be unique)
    - **username**: 3-50 characters; letters, digits, and underscores only
    - **password**: Min 8 characters; must contain an uppercase letter, a lowercase letter, and a digit
    - **full_name**: Optional, the user's full name
    """
    return await service.register_user(user_data)


@router.post(
    "/login",
    response_model=UserWithTokenResponse,
    summary="Login user",
    description="Authenticate user with email or username and return access and refresh tokens.",
)
async def login(
    login_data: UserLogin, service: AuthService = Depends(get_auth_service)
):
    """
    Log a user in with email/username and password.

    - **login**: Email address or username
    - **password**: The user's password

    Returns an access token (short-lived) and a refresh token (long-lived).
    """
    return await service.login_user(login_data)


@router.post(
    "/refresh",
    response_model=TokenResponse,
    summary="Refresh access token",
    description="Use refresh token to get a new access token.",
)
async def refresh_token(
    token_data: TokenRefresh, service: AuthService = Depends(get_auth_service)
):
    """
    Refresh the access token using a refresh token.

    Used when the access token expires, to get a new one
    without re-entering the password.
    """
    return await service.refresh_access_token(token_data.refresh_token)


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
    service: AuthService = Depends(get_auth_service),
):
    """
    Update the current user's profile.

    Editable fields:
    - **full_name**: Full name
    - **username**: Username (must be unique)
    """
    return await service.update_profile(
        user=current_user,
        full_name=update_data.full_name,
        username=update_data.username,
    )


@router.post(
    "/change-password",
    response_model=MessageResponse,
    summary="Change password",
    description="Change the current user's password.",
)
async def change_password(
    password_data: PasswordChange,
    current_user: User = Depends(get_current_user),
    service: AuthService = Depends(get_auth_service),
):
    """
    Change the current user's password.

    - **old_password**: Current password, for verification
    - **new_password**: New password (min 8 characters; must contain an uppercase letter, a lowercase letter, and a digit)
    """
    await service.change_password(
        user=current_user,
        old_password=password_data.old_password,
        new_password=password_data.new_password,
    )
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
    service: AuthService = Depends(get_auth_service),
):
    """
    Create a new API key for programmatic access.

    ⚠️ **IMPORTANT**: The key is shown only once! Store it somewhere safe.

    - **name**: Description of what the key is used for
    - **scopes**: List of permissions (read, write, delete)
    - **expires_in_days**: Optional, how many days the key is valid (1-365)
    """
    return await service.create_api_key(current_user, key_data)


@router.get(
    "/api-keys",
    response_model=list[APIKeyResponse],
    summary="List API keys",
    description="List all API keys for the current user.",
)
async def list_api_keys(
    current_user: User = Depends(get_current_user),
    service: AuthService = Depends(get_auth_service),
):
    """
    List all API keys of the current user.

    Does not return the keys themselves, only their metadata.
    """
    return await service.list_api_keys(current_user)


@router.delete(
    "/api-keys/{key_id}",
    response_model=MessageResponse,
    summary="Revoke API key",
    description="Deactivate an API key.",
)
async def revoke_api_key(
    key_id: int,
    current_user: User = Depends(get_current_user),
    service: AuthService = Depends(get_auth_service),
):
    """
    Deactivate an API key.

    A deactivated key can no longer be used for authentication.
    """
    await service.revoke_api_key(current_user, key_id)
    return MessageResponse(message="API key revoked successfully")
