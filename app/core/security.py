"""
Security module for authentication and authorization.

Contains the FastAPI dependencies for route protection (JWT and API key).
Password hashing lives in `app.core.passwords`, JWT handling in
`app.core.tokens`.
"""

from dataclasses import dataclass, field

from fastapi import Depends, HTTPException, status
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.core.time import utcnow
from app.core.tokens import TokenError, decode_token
from app.domain.entities.api_key import APIKey, APIKeyScope, hash_api_key
from app.domain.entities.user import User, UserRole
from app.infrastructure.database.session import get_db

# HTTP Bearer security scheme
security = HTTPBearer()

# Same scheme, but a missing header yields None instead of a 401
optional_security = HTTPBearer(auto_error=False)

# API key security scheme (M2M authentication via the X-API-Key header)
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


# --- FastAPI Dependencies ---


async def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(security),
    db: AsyncSession = Depends(get_db),
) -> User:
    """
    FastAPI dependency that returns the currently logged-in user.

    Used as: current_user: User = Depends(get_current_user)

    Raises:
        HTTPException 401: If the token is invalid
        HTTPException 401: If the user does not exist
        HTTPException 400: If the user is inactive
    """
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    token = credentials.credentials

    try:
        payload = decode_token(token)

        # Make sure this is an access token
        if payload.get("type") != "access":
            raise credentials_exception

        user_id: str = payload.get("sub")
        if user_id is None:
            raise credentials_exception

    except TokenError:
        raise credentials_exception from None

    result = await db.execute(select(User).filter(User.id == int(user_id)))
    user = result.scalar_one_or_none()

    if user is None:
        raise credentials_exception

    if not user.is_active:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Inactive user"
        )

    return user


def require_role(allowed_roles: list[UserRole]):
    """
    Factory function that builds a dependency requiring a specific role.

    Used as: current_user: User = Depends(require_role([UserRole.ADMIN]))

    Args:
        allowed_roles: List of allowed roles

    Returns:
        FastAPI dependency function
    """

    async def role_checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient permissions"
            )
        return current_user

    return role_checker


# --- API Key / M2M Authentication ---


@dataclass
class AuthContext:
    """Result of authenticating a request.

    `via_api_key` distinguishes an M2M call (authenticated with an API key)
    from a human session (JWT). `scopes` is only meaningful for API keys —
    JWT users act with the full authority of their account.
    """

    user: User
    via_api_key: bool = False
    scopes: list[str] = field(default_factory=list)


async def _authenticate_api_key(
    api_key: str, db: AsyncSession
) -> tuple[User, APIKey] | None:
    """Resolve an API key string to its (user, key) pair, or None if invalid."""
    result = await db.execute(
        select(APIKey).filter(APIKey.key_hash == hash_api_key(api_key))
    )
    key_obj = result.scalar_one_or_none()

    # is_valid covers both is_active and expiry (see APIKey model)
    if key_obj is None or not key_obj.is_valid:
        return None

    result = await db.execute(select(User).filter(User.id == key_obj.user_id))
    user = result.scalar_one_or_none()
    if user is None or not user.is_active:
        return None

    return user, key_obj


async def get_auth_context(
    bearer: HTTPAuthorizationCredentials | None = Depends(optional_security),
    api_key: str | None = Depends(api_key_header),
    db: AsyncSession = Depends(get_db),
) -> AuthContext:
    """
    Authenticate a request via either a JWT Bearer token or an API key.

    A Bearer token takes precedence when both are present. Raises 401 if
    neither credential resolves to an active user.
    """
    # --- JWT Bearer ---
    if bearer is not None:
        try:
            payload = decode_token(bearer.credentials)
            if payload.get("type") == "access":
                user_id = payload.get("sub")
                if user_id is not None:
                    result = await db.execute(
                        select(User).filter(User.id == int(user_id))
                    )
                    user = result.scalar_one_or_none()
                    if user and user.is_active:
                        return AuthContext(user=user)
        except TokenError:
            pass

    # --- API key ---
    if api_key:
        auth = await _authenticate_api_key(api_key, db)
        if auth is not None:
            user, key_obj = auth
            key_obj.last_used_at = utcnow()
            await db.commit()
            return AuthContext(
                user=user,
                via_api_key=True,
                scopes=list(key_obj.scopes or []),
            )

    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


def require_scope(scope: APIKeyScope):
    """
    Factory that builds a dependency requiring a given scope.

    JWT-authenticated users always pass (scopes are an API-key concept).
    API-key requests must carry the scope in their granted list.

    Used as: current_user: User = Depends(require_scope("write"))
    """

    async def scope_checker(ctx: AuthContext = Depends(get_auth_context)) -> User:
        if ctx.via_api_key and scope not in ctx.scopes:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"API key is missing the required scope: '{scope}'",
            )
        return ctx.user

    return scope_checker


# --- Optional Auth Dependency ---


async def get_current_user_optional(
    credentials: HTTPAuthorizationCredentials | None = Depends(optional_security),
    db: AsyncSession = Depends(get_db),
) -> User | None:
    """
    Optional dependency - returns the user if logged in, None otherwise.

    Useful for endpoints that work both with and without authentication.
    """
    if credentials is None:
        return None

    try:
        payload = decode_token(credentials.credentials)

        if payload.get("type") != "access":
            return None

        user_id = payload.get("sub")
        if user_id is None:
            return None

        result = await db.execute(select(User).filter(User.id == int(user_id)))
        user = result.scalar_one_or_none()

        if user and user.is_active:
            return user

        return None

    except TokenError:
        return None
