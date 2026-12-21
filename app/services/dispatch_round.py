"""One dispatch round: load from the database, decide with assign_jobs, save the result."""

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import JobStatus, Printer, PrinterStatus, PrintJob
from app.services.dispatcher import Assignment, assign_jobs

# Any number works, it only has to be the same for every round.
DISPATCH_LOCK_ID = 1

# A printer with a job in one of these statuses is taken, even if it is still "idle".
ACTIVE_STATUSES = (JobStatus.ASSIGNED, JobStatus.PRINTING)


async def run_dispatch_round(session: AsyncSession) -> list[Assignment]:
    # Only one round at a time: a second one waits here until the first one commits.
    # Otherwise two rounds could give two jobs to the same printer.
    await session.execute(select(func.pg_advisory_xact_lock(DISPATCH_LOCK_ID)))

    # with_for_update: nobody else can change these rows until we commit.
    printers = await session.scalars(
        select(Printer)
        .where(
            Printer.status == PrinterStatus.IDLE,
            ~Printer.jobs.any(PrintJob.status.in_(ACTIVE_STATUSES)),
        )
        .with_for_update()
    )
    queued_jobs = await session.scalars(
        select(PrintJob).where(PrintJob.status == JobStatus.QUEUED).with_for_update()
    )
    jobs_by_id = {job.id: job for job in queued_jobs}

    assignments = assign_jobs(jobs_by_id.values(), printers)
    for assignment in assignments:
        job = jobs_by_id[assignment.job_id]
        job.status = JobStatus.ASSIGNED
        job.printer_id = assignment.printer_id

    await session.commit()
    return assignments
