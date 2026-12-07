from abc import ABC, abstractmethod
from collections.abc import Mapping, Sequence

from app.domain.entities.submission import Submission


class ISubmissionRepository(ABC):
    @abstractmethod
    async def add(self, submission: Submission) -> Submission:
        """Persist a new submission and return it with its id and timestamp."""

    @abstractmethod
    async def get_all_by_form_id(
        self, form_id: int, filters: Mapping[str, str] | None = None
    ) -> Sequence[Submission]:
        """Return the form's submissions, newest first.

        Each filter is a case-insensitive "contains" match on that key of
        `data`; empty values are skipped. The caller decides which keys are
        allowed.
        """
