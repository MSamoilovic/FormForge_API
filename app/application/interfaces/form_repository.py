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
        """Stage a new form and return it with its generated id."""

    @abstractmethod
    async def save(self, form: Form) -> Form:
        """Flush changes made to an existing form and return it refreshed."""

    @abstractmethod
    async def delete(self, form: Form) -> None:
        """Stage the form's deletion (its submissions go with it)."""
