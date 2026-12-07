from collections.abc import Sequence

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from app.application.interfaces.form_repository import IFormRepository
from app.domain.entities.form import Form


class FormRepository(IFormRepository):
    def __init__(self, db_session: AsyncSession):
        self.db = db_session

    async def get_by_id(self, form_id: int) -> Form | None:
        result = await self.db.execute(select(Form).filter(Form.id == form_id))
        return result.scalar_one_or_none()

    async def get_by_owner(self, owner_id: int) -> Sequence[Form]:
        result = await self.db.execute(select(Form).filter(Form.owner_id == owner_id))
        return result.scalars().all()

    async def add(self, form: Form) -> Form:
        self.db.add(form)
        await self.db.commit()
        await self.db.refresh(form)
        return form

    async def save(self, form: Form) -> Form:
        await self.db.commit()
        await self.db.refresh(form)
        return form

    async def delete(self, form: Form) -> None:
        await self.db.delete(form)
        await self.db.commit()
