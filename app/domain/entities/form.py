from sqlalchemy import JSON, Column, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from .base import Base, TimestampMixin


class Form(Base, TimestampMixin):
    __tablename__ = "forms"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, index=True)
    description = Column(String, nullable=True)

    submitMessage = Column("submit_message", String, nullable=True)
    fields = Column(JSONB, nullable=False)
    rules = Column(JSONB, nullable=True, default=[])
    theme = Column(JSON, nullable=True)

    # Ownership
    owner_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    organization_id = Column(Integer, ForeignKey("organizations.id"), nullable=True)

    # Relations
    # Submissions are deleted by the DB (ON DELETE CASCADE on submissions.form_id);
    # passive_deletes stops the ORM from loading them and nulling form_id first.
    submissions = relationship(
        "Submission",
        back_populates="form",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    owner = relationship("User", back_populates="forms")
    organization = relationship("Organization", back_populates="forms")
