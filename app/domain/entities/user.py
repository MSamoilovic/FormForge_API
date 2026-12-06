import enum

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import ENUM as PgEnum
from sqlalchemy.orm import relationship

from .base import Base, TimestampMixin


class UserRole(str, enum.Enum):
    """User roles for RBAC."""

    SUPER_ADMIN = "super_admin"  # Full control of the system
    ORG_ADMIN = "org_admin"  # Organization admin
    FORM_CREATOR = "form_creator"  # Can create forms
    VIEWER = "viewer"  # Read-only access


userrole_enum = PgEnum(
    "super_admin",
    "org_admin",
    "form_creator",
    "viewer",
    name="userrole",
    create_type=False,
)


class User(Base, TimestampMixin):
    """System users."""

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String, unique=True, nullable=False, index=True)
    username = Column(String, unique=True, nullable=False, index=True)
    hashed_password = Column(String, nullable=False)
    full_name = Column(String, nullable=True)

    # Status
    is_active = Column(Boolean, default=True)
    is_verified = Column(Boolean, default=False)

    # Role - uses a PostgreSQL enum with string values
    role = Column(userrole_enum, default="form_creator")

    # Timestamps
    last_login = Column(DateTime, nullable=True)

    # Multi-tenancy - optional
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True)

    # Relations
    organization = relationship("Organization", back_populates="users")
    api_keys = relationship(
        "APIKey", back_populates="user", cascade="all, delete-orphan"
    )
    forms = relationship("Form", back_populates="owner")

    def __repr__(self):
        return f"<User {self.username} ({self.email})>"
