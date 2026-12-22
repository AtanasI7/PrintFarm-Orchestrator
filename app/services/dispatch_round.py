"""One dispatch round: load from the database, decide with assign_jobs,
save the result and send the jobs to the printers."""

from dataclasses import dataclass
from datetime import UTC, datetime

from aio_pika.abc import AbstractRobustConnection
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.messaging.commands import send_start_jobs
from app.models import JobStatus, Printer, PrinterStatus, PrintJob
from app.services.dispatcher import (
    Assignment,
    UnassignedJob,
    assign_jobs,
    explain_unassigned,
)

# Any number works, it only has to be the same for every round.
DISPATCH_LOCK_ID = 1

# A printer with a job in one of these statuses is taken, even if it is still "idle".
ACTIVE_STATUSES = (JobStatus.ASSIGNED, JobStatus.PRINTING)


@dataclass(frozen=True)
class DispatchResult:
    message: str
    assigned: list[Assignment]
    unassigned: list[UnassignedJob]


async def run_dispatch_round(
    session: AsyncSession, rabbitmq: AbstractRobustConnection
) -> DispatchResult:
    # Only one round at a time: a second one waits here until the first one commits.
    # Otherwise two rounds could give two jobs to the same printer.
    await session.execute(select(func.pg_advisory_xact_lock(DISPATCH_LOCK_ID)))

    # with_for_update: nobody else can change these rows until we commit.
    result = await session.scalars(
        select(Printer)
        .where(
            Printer.status == PrinterStatus.IDLE,
            ~Printer.jobs.any(PrintJob.status.in_(ACTIVE_STATUSES)),
        )
        .with_for_update()
    )
    free_printers = result.all()
    queued_jobs = await session.scalars(
        select(PrintJob).where(PrintJob.status == JobStatus.QUEUED).with_for_update()
    )
    jobs_by_id = {job.id: job for job in queued_jobs}

    assignments = assign_jobs(jobs_by_id.values(), free_printers)
    now = datetime.now(UTC)  # one time for the whole round
    for assignment in assignments:
        job = jobs_by_id[assignment.job_id]
        job.status = JobStatus.ASSIGNED
        job.printer_id = assignment.printer_id
        job.assigned_at = now

    all_printers = (await session.scalars(select(Printer))).all()
    await session.commit()

    # Send only after the commit, so that a printer never gets a job that is not saved.
    assigned_jobs = [jobs_by_id[assignment.job_id] for assignment in assignments]
    sent_jobs = await send_start_jobs(rabbitmq, assigned_jobs)
    not_sent = [job for job in assigned_jobs if job not in sent_jobs]
    for job in not_sent:  # the printer does not know about it, so back to the queue
        job.status = JobStatus.QUEUED
        job.printer_id = None
        job.assigned_at = None
    await session.commit()

    # The rest only prepares the answer for the user.
    not_sent_ids = {job.id for job in not_sent}
    assignments = [a for a in assignments if a.job_id not in not_sent_ids]
    taken_ids = {assignment.printer_id for assignment in assignments}
    still_free = [printer for printer in free_printers if printer.id not in taken_ids]
    unassigned = [
        UnassignedJob(
            job.id,
            "Could not send the job to the printer, try again later"
            if job.id in not_sent_ids
            else explain_unassigned(job, all_printers, still_free),
        )
        for job in jobs_by_id.values()
        if job.status == JobStatus.QUEUED
    ]
    if jobs_by_id:
        message = f"Assigned {len(assignments)} of {len(jobs_by_id)} queued jobs"
    else:
        message = "There are no queued jobs to dispatch"
    return DispatchResult(message, assignments, unassigned)
