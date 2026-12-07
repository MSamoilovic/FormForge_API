from collections.abc import Mapping, Sequence

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.application.interfaces.submission_repository import ISubmissionRepository
from app.domain.entities.submission import Submission


def _escape_like(value: str) -> str:
    """Escape LIKE wildcards so the filter matches the value literally."""
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class SubmissionRepository(ISubmissionRepository):
    def __init__(self, db_session: AsyncSession):
        self.session = db_session

    async def add(self, submission: Submission) -> Submission:
        self.session.add(submission)
        await self.session.commit()
        await self.session.refresh(submission)
        return submission

    async def get_all_by_form_id(
        self, form_id: int, filters: Mapping[str, str] | None = None
    ) -> Sequence[Submission]:
        query = select(Submission).filter(Submission.form_id == form_id)

        if filters:
            for key, value in filters.items():
                if value:
                    # `as_string()` is the portable JSON comparator (compiles to
                    # PostgreSQL's `->>` text extraction). `.astext` is a
                    # JSONB-only property and does not exist on this generic
                    # JSON column.
                    query = query.filter(
                        Submission.data[key]
                        .as_string()
                        .ilike(f"%{_escape_like(str(value))}%", escape="\\")
                    )

        query = query.order_by(Submission.submitted_at.desc())
        result = await self.session.execute(query)
        return result.scalars().all()
