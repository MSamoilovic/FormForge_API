from abc import ABC, abstractmethod
from collections.abc import Sequence

from app.domain.entities.form import Form


class IFormRepository(ABC):
    @abstractmethod
    async def get_by_id(self, form_id: int) -> Form | None:
        pass

    @abstractmethod
    async def get_by_owner(self, owner_id: int) -> Sequence[Form]:
        """Return all forms owned by the given user."""

    @abstractmethod
    async def add(self, form: Form) -> Form:
        """Persist a new form and return it with its generated id."""

    @abstractmethod
    async def save(self, form: Form) -> Form:
        """Commit changes made to an existing form."""

    @abstractmethod
    async def delete(self, form: Form) -> None:
        """Delete the form (its submissions go with it)."""
