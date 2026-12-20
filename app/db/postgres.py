"""PostgreSQL connection.

Django opens connections for you based on settings.DATABASES.
Here we set up the same pieces explicitly.
"""

from collections.abc import AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.config import settings

# Engine: one per app. Holds a pool of open connections to the database.
# Creating it does not connect yet; the first query does.
engine = create_async_engine(settings.postgres_dsn)

# Session factory. A session is one short unit of work (usually one request):
# it borrows a connection from the engine, runs queries and tracks changed objects.
# expire_on_commit=False keeps objects readable after commit without a new query.
SessionLocal = async_sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    """Parent class for all models, like models.Model in Django."""


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: gives a request its own session and closes it afterwards."""
    async with SessionLocal() as session:
        yield session
