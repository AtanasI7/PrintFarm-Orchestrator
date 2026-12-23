"""One simulated printer: takes jobs from its own queue, "prints" them and reports back."""

import asyncio
import logging
import random

from aio_pika.abc import AbstractChannel, AbstractRobustConnection
from aio_pika.exceptions import CONNECTION_EXCEPTIONS

from app.config import settings
from app.messaging.commands import StartJob, printer_queue_name
from app.messaging.events import (
    EventType,
    PrinterEvent,
    Telemetry,
    send_event,
    send_telemetry,
)

logger = logging.getLogger(__name__)

TELEMETRY_SECONDS = 2  # real seconds between two measurements

ERRORS = ("Filament jam", "Nozzle too hot", "Print came off the bed")


async def print_job(channel: AbstractChannel, printer_id: int, job: StartJob) -> None:
    """Pretend to print: only wait, and send events and telemetry about it."""
    seconds = job.estimated_minutes * settings.simulator_seconds_per_minute

    async def report(event_type: EventType, percent: int, error: str | None = None) -> None:
        logger.info("Printer %s: job %s %s, %s%%", printer_id, job.id, event_type, percent)
        event = PrinterEvent(
            type=event_type, printer_id=printer_id, job_id=job.id, percent=percent, error=error
        )
        await send_event(channel, event)

    async def print_quarter(start_percent: int) -> None:
        """Wait for 25% of the print time and send a measurement every 2 seconds."""
        quarter = seconds / 4
        elapsed = 0
        while elapsed < quarter:
            telemetry = Telemetry(
                printer_id=printer_id,
                job_id=job.id,
                # Around 215 °C and 60 °C, a little different every time, like a real printer.
                nozzle_temp=round(random.uniform(213, 217), 1),
                bed_temp=round(random.uniform(59, 61), 1),
                progress=start_percent + int(25 * elapsed / quarter),
            )
            await send_telemetry(channel, telemetry)
            pause = min(TELEMETRY_SECONDS, quarter - elapsed)
            await asyncio.sleep(pause)
            elapsed += pause

    # Decide now if this print will fail, and after which part of it.
    will_fail = random.random() < settings.simulator_failure_rate
    fails_at = random.choice((25, 50, 75)) if will_fail else None

    await report(EventType.STARTED, 0)
    for percent in (25, 50, 75):
        await print_quarter(percent - 25)
        if percent == fails_at:
            await report(EventType.FAILED, percent, random.choice(ERRORS))
            return
        await report(EventType.PROGRESS, percent)
    await print_quarter(75)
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
