from sqlalchemy import Column, DateTime, ForeignKey, Index, Integer
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from app.core.time import utcnow

from .base import Base


class Submission(Base):
    __tablename__ = "submissions"
    # Submissions are always read per form, newest first.
    __table_args__ = (
        Index("ix_submissions_form_id_submitted_at", "form_id", "submitted_at"),
    )

    id = Column(Integer, primary_key=True, index=True)
    submitted_at = Column(DateTime, default=utcnow)
    data = Column(JSONB, nullable=False)
    form_id = Column(
        Integer, ForeignKey("forms.id", ondelete="CASCADE"), nullable=False
    )
    form = relationship("Form", back_populates="submissions")
