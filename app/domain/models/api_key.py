import hashlib
from typing import Literal

from sqlalchemy import JSON, Boolean, Column, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import relationship

from app.core.time import utcnow

from .base import Base

APIKeyScope = Literal["read", "write", "delete"]

# Characters of the key kept in plaintext for display, e.g. "ff_AbCd1234"
KEY_PREFIX_LENGTH = 11


def hash_api_key(key: str) -> str:
    """SHA-256 hex digest of an API key.

    Keys are 256-bit random tokens, so a fast unsalted hash is enough: there is
    nothing to brute-force, and a deterministic hash allows an indexed lookup.
    """
    return hashlib.sha256(key.encode()).hexdigest()


class APIKey(Base):
    """API keys (programmatic access)."""

    __tablename__ = "api_keys"

    id = Column(Integer, primary_key=True, index=True)
    # Only the hash is stored; the plaintext key is shown once, at creation.
    key_hash = Column(String(64), unique=True, nullable=False, index=True)
    key_prefix = Column(String(KEY_PREFIX_LENGTH), nullable=False)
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
