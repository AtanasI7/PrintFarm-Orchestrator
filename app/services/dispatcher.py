"""Decides which job goes to which printer.

The functions here are pure: they only read their arguments and return a result.
They do not touch the database, so they are easy to test and to reason about.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from app.models import JobStatus, Printer, PrinterStatus, PrintJob


@dataclass(frozen=True)
class Assignment:
    job_id: int
    printer_id: int


@dataclass(frozen=True)
class UnassignedJob:
    job_id: int
    reason: str


def can_print(printer: Printer, job: PrintJob) -> bool:
    return printer.material == job.material and printer.filament_remaining_g >= job.filament_g


def assign_jobs(jobs: Iterable[PrintJob], printers: Iterable[Printer]) -> list[Assignment]:
    """Match queued jobs with idle printers. Each printer gets at most one job."""
    # Highest priority first; with equal priority, the oldest job first.
    queue = sorted(
        (job for job in jobs if job.status == JobStatus.QUEUED),
        key=lambda job: (-job.priority, job.created_at, job.id),
    )
    free_printers = [printer for printer in printers if printer.status == PrinterStatus.IDLE]

    assignments = []
    for job in queue:
        suitable = [printer for printer in free_printers if can_print(printer, job)]
        if not suitable:
            continue  # the job stays in the queue; the next one may still fit

        # Take the printer with the least filament that is still enough,
        # so that the fuller printers stay free for bigger jobs.
        printer = min(suitable, key=lambda printer: (printer.filament_remaining_g, printer.id))
        free_printers.remove(printer)
        assignments.append(Assignment(job_id=job.id, printer_id=printer.id))

    return assignments


def explain_unassigned(
    job: PrintJob, all_printers: Iterable[Printer], free_printers: Iterable[Printer]
) -> str:
    """Say why a job got no printer. free_printers: those still without a job after the round."""
    if not any(printer.material == job.material for printer in all_printers):
        return f"There is no printer with {job.material}"
    if not any(printer.material == job.material for printer in free_printers):
        return f"All printers with {job.material} are busy or not available"
    return f"No free printer has enough {job.material} (the job needs {job.filament_g} g)"
