"""Messages from the printers back to the API. All printers share one queue."""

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


def events_queue_name() -> str:
    return f"{settings.queue_prefix}printer.events"


async def send_event(channel: AbstractChannel, event: PrinterEvent) -> None:
    queue = await channel.declare_queue(events_queue_name(), durable=True)
    message = Message(
        event.model_dump_json().encode(),
        content_type="application/json",
        delivery_mode=DeliveryMode.PERSISTENT,
    )
    await channel.default_exchange.publish(message, routing_key=queue.name)
