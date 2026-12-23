"""Reads the events from the printers and saves what happened in PostgreSQL."""

import logging

from aio_pika.abc import AbstractRobustConnection
from aio_pika.exceptions import CONNECTION_EXCEPTIONS
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.postgres import SessionLocal
from app.messaging.events import EventType, PrinterEvent, events_queue_name
from app.models import JobStatus, Printer, PrinterStatus, PrintJob

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3


async def save_event(session: AsyncSession, event: PrinterEvent) -> None:
    """Change the job and its printer. Safe to call again with the same event."""
    # Lock both rows, so that the API cannot change them at the same time.
    job = await session.get(PrintJob, event.job_id, with_for_update=True)
    if (
        job is None
        or job.printer_id != event.printer_id
        or job.status not in (JobStatus.ASSIGNED, JobStatus.PRINTING)
    ):
        # For example, the same "completed" came twice: the job is already completed.
        logger.warning("Job %s: skipped old event %s", event.job_id, event.type)
        return
    printer = await session.get(Printer, event.printer_id, with_for_update=True)

    match event.type:
        case EventType.STARTED:
            # A print can start again after a lost connection. That is still the same attempt.
            if job.status == JobStatus.ASSIGNED:
                job.attempts += 1
            job.status = JobStatus.PRINTING
            job.started_at = event.created_at
            new_printer_status = PrinterStatus.PRINTING
        case EventType.PROGRESS:
            return  # nothing to change in PostgreSQL
        case EventType.COMPLETED:
            job.status = JobStatus.COMPLETED
            job.finished_at = event.created_at
            new_printer_status = PrinterStatus.IDLE
        case EventType.FAILED:
            if job.attempts < MAX_ATTEMPTS:  # back to the queue, for the next /dispatch
                job.status = JobStatus.QUEUED
                job.printer_id = None
                job.assigned_at = None
                job.started_at = None
            else:
                job.status = JobStatus.FAILED
                job.finished_at = event.created_at
            new_printer_status = PrinterStatus.ERROR  # until someone "repairs" it

    # If someone set the printer to offline during the print, it stays offline.
    if printer.status != PrinterStatus.OFFLINE:
        printer.status = new_printer_status
    await session.commit()
    logger.info(
        "Job %s: %s on printer %s (attempt %s of %s), now it is %s",
        job.id,
        event.type,
        printer.id,
        job.attempts,
        MAX_ATTEMPTS,
        job.status,
    )


async def run_consumer(rabbitmq: AbstractRobustConnection) -> None:
    """Wait for events, forever, and save them one by one, in the order they came."""
    async with rabbitmq.channel() as channel:
        await channel.set_qos(prefetch_count=1)
        queue = await channel.declare_queue(events_queue_name(), durable=True)
        logger.info("Waiting for events")

        async for message in queue:
            try:
                event = PrinterEvent.model_validate_json(message.body)
            except ValidationError:  # not a real event, it will never become readable
                logger.exception("Deleted a message that is not an event")
                await message.reject()
                continue

            # If the database is down, this line stops the program before the ack below.
            # The event stays in the queue and we read it again on the next start.
            async with SessionLocal() as session:
                await save_event(session, event)
            try:
                await message.ack()
            except CONNECTION_EXCEPTIONS:  # the event comes again, save_event will skip it
                logger.warning("Lost RabbitMQ before confirming an event")
