"""MongoDB connection, the same idea as postgres.py. Used only for the telemetry."""

from pymongo import AsyncMongoClient

from app.config import settings

# One client per program. Like the PostgreSQL engine, it connects on the first query.
# tz_aware: times come back marked as UTC, the same way as from PostgreSQL.
client = AsyncMongoClient(settings.mongo_url, tz_aware=True)

# A collection is like a table, but without fixed columns: each document is like a JSON object.
# MongoDB creates the database and the collection by itself, on the first insert.
telemetry_collection = client[settings.mongo_db]["telemetry"]


async def create_telemetry_index() -> None:
    """Make "the latest telemetry of printer 14" fast. Does nothing if the index exists.

    unique: a printer cannot have two measurements for the same moment.
    """
    await telemetry_collection.create_index([("printer_id", 1), ("ts", -1)], unique=True)
