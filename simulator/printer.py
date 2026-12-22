"""One simulated printer: takes jobs from its own queue and "prints" them."""

import asyncio
import logging

from aio_pika.abc import AbstractRobustConnection
from aio_pika.exceptions import ChannelInvalidStateError

from app.config import settings
from app.messaging.commands import StartJob, printer_queue_name

logger = logging.getLogger(__name__)


async def print_job(printer_id: int, job: StartJob) -> None:
    """Pretend to print: only wait, and say how far we are."""
    seconds = job.estimated_minutes * settings.simulator_seconds_per_minute
    logger.info("Printer %s: started job %s (%s)", printer_id, job.id, job.name)
    for percent in (25, 50, 75, 100):
        await asyncio.sleep(seconds / 4)
        logger.info("Printer %s: job %s is at %s%%", printer_id, job.id, percent)


async def run_printer(rabbitmq: AbstractRobustConnection, printer_id: int) -> None:
    """Wait for messages in the printer's queue, forever, and print them one by one."""
    async with rabbitmq.channel() as channel:
        # Give us only 1 message at a time. The next one comes after we confirm this one.
        await channel.set_qos(prefetch_count=1)
        queue = await channel.declare_queue(printer_queue_name(printer_id), durable=True)
        logger.info("Printer %s: waiting for jobs", printer_id)

        async for message in queue:  # when the queue is empty, this line waits
            job = StartJob.model_validate_json(message.body)
            await print_job(printer_id, job)
            # Confirm only now. If we stop before this line, RabbitMQ keeps the message
            # and gives it to us again the next time.
            try:
                await message.ack()
            except ChannelInvalidStateError:  # the connection was lost while we were printing
                logger.warning("Printer %s: could not confirm job %s", printer_id, job.id)
