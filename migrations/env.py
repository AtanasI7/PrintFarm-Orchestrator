"""Alembic runs this file on every command. It connects Alembic to our database and models."""

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy.engine import Connection

import app.models  # noqa: F401  (importing the models registers their tables in Base)
from app.db.postgres import Base, engine

fileConfig(context.config.config_file_name)


def run_migrations(connection: Connection) -> None:
    # target_metadata: Alembic compares our models with the real database
    # to find what has changed (like makemigrations in Django).
    context.configure(connection=connection, target_metadata=Base.metadata)

    with context.begin_transaction():
        context.run_migrations()


async def main() -> None:
    async with engine.connect() as connection:
        # Alembic itself is not async, so run_sync runs it over our async connection.
        await connection.run_sync(run_migrations)
    await engine.dispose()


asyncio.run(main())
