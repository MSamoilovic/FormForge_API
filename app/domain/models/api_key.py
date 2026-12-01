from sqlalchemy import JSON, Boolean, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from app.core.time import utcnow

from .base import Base


class APIKey(Base):
    """API keys (programmatic access)."""

    __tablename__ = "api_keys"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String, unique=True, nullable=False, index=True)
    name = Column(String, nullable=False)  # What the key is used for

    # Owner
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)

    # Permissions
    scopes = Column(JSON, default=["read"])  # read, write, delete

    # Status
    is_active = Column(Boolean, default=True)
    expires_at = Column(DateTime, nullable=True)
    last_used_at = Column(DateTime, nullable=True)

    # Timestamps
    created_at = Column(DateTime, default=utcnow)

    # Relations
    user = relationship("User", back_populates="api_keys")

    def __repr__(self):
        return f"<APIKey {self.name} (user_id={self.user_id})>"

    @property
    def is_expired(self) -> bool:
        """Whether the key has expired."""
        if self.expires_at is None:
            return False
        return utcnow() > self.expires_at

    @property
    def is_valid(self) -> bool:
        """Whether the key is usable (active and not expired)."""
        return self.is_active and not self.is_expired
