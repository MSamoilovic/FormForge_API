"""JWT access and refresh tokens. No web framework, no database.

Callers catch `TokenError` rather than the JWT library's own exception, so
the library can be replaced without touching them.
"""

from datetime import timedelta

import jwt

from app.core.config import settings
from app.core.time import utcnow

# Raised by `decode_token` for a malformed, tampered or expired token (the
# base class of every PyJWT error).
TokenError = jwt.PyJWTError


def create_access_token(data: dict, expires_delta: timedelta | None = None) -> str:
    """
    Creates a JWT access token.

    Args:
        data: Payload encoded into the token (usually {"sub": user_id})
        expires_delta: Optional custom expiration time

    Returns:
        Encoded JWT token string
    """
    to_encode = data.copy()

    if expires_delta:
        expire = utcnow() + expires_delta
    else:
        expire = utcnow() + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)

    to_encode.update({"exp": expire, "type": "access", "iat": utcnow()})

    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def create_refresh_token(data: dict) -> str:
    """
    Creates a JWT refresh token with a longer expiration time.

    Args:
        data: Payload encoded into the token

    Returns:
        Encoded JWT refresh token string
    """
    to_encode = data.copy()
    expire = utcnow() + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    to_encode.update({"exp": expire, "type": "refresh", "iat": utcnow()})

    return jwt.encode(to_encode, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_token(token: str) -> dict:
    """
    Decodes and validates a JWT token.

    Args:
        token: JWT token string

    Returns:
        Decoded payload

    Raises:
        TokenError: If the token is invalid or expired, is signed with another
            algorithm than `settings.ALGORITHM`, or lacks `exp`
    """
    return jwt.decode(
        token,
        settings.SECRET_KEY,
        algorithms=[settings.ALGORITHM],
        # Every token this app issues expires: one without `exp` isn't ours.
        options={"require": ["exp"]},
    )
