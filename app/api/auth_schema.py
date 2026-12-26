"""
Pydantic schemas for authentication and user operations.
"""

import re
from datetime import datetime

from pydantic import BaseModel, EmailStr, Field, field_validator

from app.core.passwords import MAX_PASSWORD_BYTES
from app.domain.entities.api_key import APIKeyScope
from app.domain.entities.user import UserRole

# Shared validators


def validate_password_strength(v: str) -> str:
    """Password must contain at least one uppercase letter, one lowercase, and
    one digit, and fit in bcrypt's 72 bytes (fewer characters than 72 when
    some take more than one byte in UTF-8)."""
    if len(v.encode("utf-8")) > MAX_PASSWORD_BYTES:
        raise ValueError(
            f"Password must be at most {MAX_PASSWORD_BYTES} bytes "
            "(characters outside ASCII take 2-4 bytes each)"
        )
    if not re.search(r"[A-Z]", v):
        raise ValueError("Password must contain at least one uppercase letter")
    if not re.search(r"[a-z]", v):
        raise ValueError("Password must contain at least one lowercase letter")
    if not re.search(r"\d", v):
        raise ValueError("Password must contain at least one digit")
    return v


def validate_username_format(v: str) -> str:
    """Username may only contain letters, numbers, and underscores (normalized to lowercase)."""
    if not re.match(r"^[a-zA-Z0-9_]+$", v):
        raise ValueError("Username can only contain letters, numbers, and underscores")
    return v.lower()


# Request Schemas


class UserRegister(BaseModel):
    """Schema for registering a new user."""

    email: EmailStr
    username: str = Field(..., min_length=3, max_length=50)
    password: str = Field(..., min_length=8, max_length=100)
    full_name: str | None = Field(None, max_length=100)

    @field_validator("username")
    @classmethod
    def _validate_username(cls, v: str) -> str:
        return validate_username_format(v)

    @field_validator("password")
    @classmethod
    def _validate_password(cls, v: str) -> str:
        return validate_password_strength(v)


class UserLogin(BaseModel):
    """Schema for login (email or username + password)."""

    login: str = Field(..., description="Email or username")
    password: str


class TokenRefresh(BaseModel):
    """Schema for a refresh token request."""

    refresh_token: str


class PasswordChange(BaseModel):
    """Schema for changing the password."""

    old_password: str
    new_password: str = Field(..., min_length=8, max_length=100)

    @field_validator("new_password")
    @classmethod
    def _validate_new_password(cls, v: str) -> str:
        return validate_password_strength(v)


class UserUpdate(BaseModel):
    """Schema for updating the user profile."""

    full_name: str | None = Field(None, max_length=100)
    username: str | None = Field(None, min_length=3, max_length=50)

    @field_validator("username")
    @classmethod
    def _validate_username(cls, v: str | None) -> str | None:
        return validate_username_format(v) if v is not None else v


# --- Response Schemas ---


class TokenResponse(BaseModel):
    """Response with access and refresh tokens."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class AccessTokenResponse(BaseModel):
    """Response with only an access token (for refresh)."""

    access_token: str
    token_type: str = "bearer"


class UserResponse(BaseModel):
    """Response schema for user data."""

    id: int
    email: str
    username: str
    full_name: str | None = None
    role: UserRole
    is_active: bool
    is_verified: bool
    created_at: datetime
    last_login: datetime | None = None
    organization_id: int | None = None

    model_config = {"from_attributes": True}


class UserWithTokenResponse(BaseModel):
    """Response for registration/login with tokens and user info."""

    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserResponse


class MessageResponse(BaseModel):
    """Generic response with a message."""

    message: str


# --- API Key Schemas ---


class APIKeyCreate(BaseModel):
    """Schema for creating an API key."""

    name: str = Field(..., min_length=1, max_length=100)
    scopes: list[APIKeyScope] = Field(default=["read"], min_length=1)
    expires_in_days: int | None = Field(None, ge=1, le=365)

    @field_validator("scopes")
    @classmethod
    def _dedupe_scopes(cls, v: list[str]) -> list[str]:
        return list(dict.fromkeys(v))


class APIKeyResponse(BaseModel):
    """Response for an API key (without the key itself)."""

    id: int
    name: str
    key_prefix: str  # e.g. "ff_AbCd1234", to tell keys apart
    scopes: list[str]
    is_active: bool
    created_at: datetime
    expires_at: datetime | None = None
    last_used_at: datetime | None = None

    model_config = {"from_attributes": True}


class APIKeyCreatedResponse(BaseModel):
    """Response when a new API key is created (includes the key itself)."""

    id: int
    key: str  # Shown only once!
    key_prefix: str
    name: str
    scopes: list[str]
    expires_at: datetime | None = None
    message: str = "Store this key securely. It won't be shown again."
