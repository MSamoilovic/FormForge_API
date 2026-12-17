"""Pydantic schemas for user administration (super_admin only)."""

from pydantic import BaseModel

from app.domain.entities.user import UserRole


class UserRoleUpdate(BaseModel):
    """Schema for changing a user's role."""

    role: UserRole
