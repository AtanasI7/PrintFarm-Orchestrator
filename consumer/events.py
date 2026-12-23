"""Saves the events from the printers in PostgreSQL."""

import logging

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.postgres import SessionLocal
from app.messaging.events import EventType, PrinterEvent
from app.models import JobStatus, Printer, PrinterStatus, PrintJob

logger = logging.getLogger(__name__)

MAX_ATTEMPTS = 3


async def handle_event(event: PrinterEvent) -> None:
    """Save one event, with its own database session."""
    async with SessionLocal() as session:
        await save_event(session, event)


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
