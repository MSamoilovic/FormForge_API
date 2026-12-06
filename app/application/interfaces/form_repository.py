from abc import ABC, abstractmethod

from app.api.form_schema import FormSchemaCreate
from app.domain.entities.form import Form


class IFormRepository(ABC):
    @abstractmethod
    async def get_by_id(self, form_id: int) -> Form | None:
        pass

    @abstractmethod
    async def get_all(self) -> list[Form]:
        pass

    @abstractmethod
    async def get_by_owner(self, owner_id: int) -> list[Form]:
        """Return all forms owned by the given user."""

    @abstractmethod
    async def create(
        self, form_data: FormSchemaCreate, owner_id: int | None = None
    ) -> Form:
        """Create a new form."""

    @abstractmethod
    async def update(self, form_id: int, form_data: FormSchemaCreate) -> Form | None:
        """Update an existing form."""

    @abstractmethod
    async def delete(self, form_id: int) -> bool:
        """Delete the form; return True on success, False if the form does not exist."""
