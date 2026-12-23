"""Saves the telemetry from the printers in MongoDB."""

from pymongo.errors import DuplicateKeyError

from app.db.mongo import telemetry_collection
from app.messaging.events import Telemetry


async def save_telemetry(telemetry: Telemetry) -> None:
    """Save one measurement as one document. Safe to call again with the same one."""
    try:
        await telemetry_collection.insert_one(telemetry.model_dump())
    except DuplicateKeyError:  # the same message came twice, it is already saved
        pass
