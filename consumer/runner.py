"""Reads the queues with messages from the printers, and gives each message to be saved."""

import asyncio
import logging
from collections.abc import Awaitable, Callable

from aio_pika.abc import AbstractRobustConnection
from aio_pika.exceptions import CONNECTION_EXCEPTIONS
from pydantic import BaseModel, ValidationError

from app.db.mongo import create_telemetry_index
from app.messaging.events import (
    PrinterEvent,
    Telemetry,
    events_queue_name,
    telemetry_queue_name,
)
from consumer.events import handle_event
from consumer.telemetry import save_telemetry

logger = logging.getLogger(__name__)


async def run_consumer(rabbitmq: AbstractRobustConnection) -> None:
    """Read both queues at the same time, forever."""
    await create_telemetry_index()
    async with asyncio.TaskGroup() as tasks:
        tasks.create_task(read_queue(rabbitmq, events_queue_name(), PrinterEvent, handle_event))
        tasks.create_task(read_queue(rabbitmq, telemetry_queue_name(), Telemetry, save_telemetry))


async def read_queue[T: BaseModel](
    rabbitmq: AbstractRobustConnection,
    queue_name: str,
    message_type: type[T],
    save: Callable[[T], Awaitable[None]],
) -> None:
    """Wait for messages, forever, and save them one by one, in the order they came."""
    async with rabbitmq.channel() as channel:
        await channel.set_qos(prefetch_count=1)
        queue = await channel.declare_queue(queue_name, durable=True)
        logger.info("Waiting for messages in %s", queue_name)

        async for message in queue:
            try:
                data = message_type.model_validate_json(message.body)
            except ValidationError:  # it will never become readable
                logger.exception("Deleted an unreadable message from %s", queue_name)
                await message.reject()
                continue

            # If the database is down, this line stops the program before the ack below.
            # The message stays in the queue and we read it again on the next start.
            await save(data)
            try:
                await message.ack()
            except CONNECTION_EXCEPTIONS:  # it comes again, and saving it again is safe
                logger.warning("Lost RabbitMQ before confirming a message from %s", queue_name)
