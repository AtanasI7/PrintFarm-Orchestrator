"""One simulated printer: takes jobs from its own queue, "prints" them and reports back."""

import asyncio
import logging
import random

from aio_pika.abc import AbstractChannel, AbstractRobustConnection
from aio_pika.exceptions import CONNECTION_EXCEPTIONS

from app.config import settings
from app.messaging.commands import StartJob, printer_queue_name
from app.messaging.events import EventType, PrinterEvent, send_event

logger = logging.getLogger(__name__)

ERRORS = ("Filament jam", "Nozzle too hot", "Print came off the bed")


async def print_job(channel: AbstractChannel, printer_id: int, job: StartJob) -> None:
    """Pretend to print: only wait, and send an event for everything that happens."""

    async def report(event_type: EventType, percent: int, error: str | None = None) -> None:
        logger.info("Printer %s: job %s %s, %s%%", printer_id, job.id, event_type, percent)
        event = PrinterEvent(
            type=event_type, printer_id=printer_id, job_id=job.id, percent=percent, error=error
        )
        await send_event(channel, event)

    seconds = job.estimated_minutes * settings.simulator_seconds_per_minute
    # Decide now if this print will fail, and after which part of it.
    will_fail = random.random() < settings.simulator_failure_rate
    fails_at = random.choice((25, 50, 75)) if will_fail else None

    await report(EventType.STARTED, 0)
    for percent in (25, 50, 75):
        await asyncio.sleep(seconds / 4)
        if percent == fails_at:
            await report(EventType.FAILED, percent, random.choice(ERRORS))
            return
        await report(EventType.PROGRESS, percent)
    await asyncio.sleep(seconds / 4)
    await report(EventType.COMPLETED, 100)


async def run_printer(rabbitmq: AbstractRobustConnection, printer_id: int) -> None:
    """Wait for messages in the printer's queue, forever, and print them one by one."""
    async with rabbitmq.channel() as channel:
        # Give us only 1 message at a time. The next one comes after we confirm this one.
        await channel.set_qos(prefetch_count=1)
        queue = await channel.declare_queue(printer_queue_name(printer_id), durable=True)
        logger.info("Printer %s: waiting for jobs", printer_id)

        async for message in queue:  # when the queue is empty, this line waits
            job = StartJob.model_validate_json(message.body)
            try:
                await print_job(channel, printer_id, job)
                # Confirm only now, also for a failed print: the printer is done with the message.
                # If we stop before this line, RabbitMQ gives us the message again next time.
                await message.ack()
            except CONNECTION_EXCEPTIONS:  # RabbitMQ stopped while we were printing
                logger.warning("Printer %s: lost RabbitMQ, job %s starts again", printer_id, job.id)
