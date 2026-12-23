"""Shared test setup. pytest loads this file by itself, before the tests.

Like Django, the tests use their own database (printfarm_test), never the real one.
"""

import asyncio
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import settings

# Switch to the test database before app.db.postgres is imported and creates the engine.
MAIN_URL = make_url(settings.postgres_dsn)
TEST_URL = MAIN_URL.set(database=f"{MAIN_URL.database}_test")
settings.postgres_dsn = TEST_URL.render_as_string(hide_password=False)
os.environ["POSTGRES_DSN"] = settings.postgres_dsn  # for the alembic command below
settings.mongo_db = f"{settings.mongo_db}_test"
settings.auto_dispatch_seconds = 0.05  # do not make the tests wait
settings.queue_prefix = "test."  # the same for RabbitMQ: test.printer.1, not printer.1

from app.db.mongo import client as mongo_client  # noqa: E402
from app.db.mongo import telemetry_collection  # noqa: E402
from app.db.postgres import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.messaging.commands import printer_queue_name  # noqa: E402
from app.messaging.events import events_queue_name, telemetry_queue_name  # noqa: E402


def run_alembic(*args: str) -> None:
    subprocess.run(
        [sys.executable, "-m", "alembic", *args], cwd=Path(__file__).parent.parent, check=True
    )


async def recreate_test_database() -> None:
    # CREATE DATABASE does not work inside a transaction, so AUTOCOMMIT.
    main_engine = create_async_engine(MAIN_URL, isolation_level="AUTOCOMMIT")
    async with main_engine.connect() as connection:
        await connection.execute(text(f'DROP DATABASE IF EXISTS "{TEST_URL.database}"'))
        await connection.execute(text(f'CREATE DATABASE "{TEST_URL.database}"'))
    await main_engine.dispose()


async def empty_tables() -> None:
    tables = ", ".join(Base.metadata.tables)
    async with engine.begin() as connection:
        await connection.execute(text(f"TRUNCATE {tables} RESTART IDENTITY"))
    await telemetry_collection.delete_many({})  # the same for MongoDB


async def delete_queues() -> None:
    async with app.state.rabbitmq.channel() as channel:
        for printer_id in range(1, 6):  # no test needs more than 5 printers
            await channel.queue_delete(printer_queue_name(printer_id))
        await channel.queue_delete(events_queue_name())
        await channel.queue_delete(telemetry_queue_name())


@pytest.fixture(scope="session")
def test_database() -> None:
    """Once per run: a new database, with tables created by our migrations."""
    asyncio.run(recreate_test_database())
    run_alembic("upgrade", "head")


@pytest.fixture(scope="session")
def running_client(test_database: None) -> Iterator[TestClient]:
    with TestClient(app) as client:
        yield client
        client.portal.call(delete_queues)
        client.portal.call(engine.dispose)
        client.portal.call(mongo_client.close)


@pytest.fixture
def client(running_client: TestClient) -> TestClient:
    """What the tests use: an API client that starts with empty databases and no queues."""
    app.state.auto_dispatch = False
    running_client.portal.call(empty_tables)
    running_client.portal.call(delete_queues)
    return running_client
