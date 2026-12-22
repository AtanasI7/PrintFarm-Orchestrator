"""Messages from the API to the printers. Each printer has its own queue."""

import asyncio
import logging
from collections.abc import Iterable

from aio_pika import DeliveryMode, Message
from aio_pika.abc import AbstractRobustConnection
from pydantic import BaseModel, ConfigDict

from app.config import settings
from app.models import PrintJob

logger = logging.getLogger(__name__)


class StartJob(BaseModel):
    """The message "start this job": what the printer needs to know, sent as JSON."""

    model_config = ConfigDict(from_attributes=True)  # can be filled from a PrintJob

    id: int
    name: str
    estimated_minutes: int
    filament_g: int


def printer_queue_name(printer_id: int) -> str:
    return f"{settings.queue_prefix}printer.{printer_id}"


async def send_start_jobs(
    rabbitmq: AbstractRobustConnection, jobs: Iterable[PrintJob]
) -> list[PrintJob]:
    """Send each job to the queue of its printer. Returns the jobs that were really sent."""
    sent = []
    try:
        async with asyncio.timeout(5), rabbitmq.channel() as channel:
            for job in jobs:
                # Creates the queue if it does not exist yet.
                # durable + PERSISTENT: the queue and the message survive a RabbitMQ restart.
                queue = await channel.declare_queue(
                    printer_queue_name(job.printer_id), durable=True
                )
                message = Message(
                    StartJob.model_validate(job).model_dump_json().encode(),
                    content_type="application/json",
                    delivery_mode=DeliveryMode.PERSISTENT,
                )
                # Waits until RabbitMQ confirms that it has the message.
                await channel.default_exchange.publish(message, routing_key=queue.name)
                sent.append(job)
    except Exception:  # RabbitMQ is down or too slow: the caller decides about the rest
        logger.exception("Could not send all jobs to the printers")
    return sent
