from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.orm import sessionmaker

from app.core.config import settings

engine = create_async_engine(settings.DATABASE_URL, echo=settings.DB_ECHO)

SessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def get_db():
    """
    Dependency injection function. FastAPI calls it for every request.
    It opens a new database session, hands it to the endpoint to use,
    and always closes it at the end, even if an error occurs.
    """
    async with SessionLocal() as session:
        yield session
