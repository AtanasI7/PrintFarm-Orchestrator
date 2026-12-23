"""Messages from the printers back to us: events and telemetry.

Each kind has its own queue, shared by all printers.
"""

from datetime import UTC, datetime
from enum import StrEnum

from aio_pika import DeliveryMode, Message
from aio_pika.abc import AbstractChannel
from pydantic import BaseModel, Field

from app.config import settings


class EventType(StrEnum):
    STARTED = "started"
    PROGRESS = "progress"
    COMPLETED = "completed"
    FAILED = "failed"


class PrinterEvent(BaseModel):
    """The message "this happened", sent as JSON."""

    type: EventType
    printer_id: int
    job_id: int
    percent: int  # how much of the job is printed
    error: str | None = None  # only for "failed"
    # When it happened. The API may read the message much later.
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class Telemetry(BaseModel):
    """One measurement from a printer, sent as JSON every 2 seconds during a print."""

    printer_id: int
    job_id: int
    ts: datetime = Field(default_factory=lambda: datetime.now(UTC))  # when it was measured
    nozzle_temp: float  # in °C, like bed_temp
    bed_temp: float
    progress: int  # percent


def events_queue_name() -> str:
    return f"{settings.queue_prefix}printer.events"


def telemetry_queue_name() -> str:
    return f"{settings.queue_prefix}printer.telemetry"


async def send_event(channel: AbstractChannel, event: PrinterEvent) -> None:
    await _send(channel, events_queue_name(), event)


async def send_telemetry(channel: AbstractChannel, telemetry: Telemetry) -> None:
    await _send(channel, telemetry_queue_name(), telemetry)


async def _send(channel: AbstractChannel, queue_name: str, data: BaseModel) -> None:
    queue = await channel.declare_queue(queue_name, durable=True)
    message = Message(
        data.model_dump_json().encode(),
        content_type="application/json",
        delivery_mode=DeliveryMode.PERSISTENT,
    )
    await channel.default_exchange.publish(message, routing_key=queue.name)
