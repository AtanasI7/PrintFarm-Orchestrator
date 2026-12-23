"""Endpoint for the statistics: how busy the printers are and how the jobs are going."""

from enum import StrEnum

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.params import SessionDep
from app.models import JobStatus, Printer, PrinterStatus, PrintJob

router = APIRouter(prefix="/stats", tags=["stats"])


class Stats(BaseModel):
    printers_total: int
    printers_busy_percent: int  # how many of all printers are printing right now
    printers: dict[PrinterStatus, int]
    jobs_total: int
    jobs: dict[JobStatus, int]


async def count_by_status[S: StrEnum](
    session: AsyncSession, model: type[Printer] | type[PrintJob], statuses: type[S]
) -> dict[S, int]:
    """For example {"idle": 2, "printing": 1, "error": 0, "offline": 0}."""
    # Like Printer.objects.values("status").annotate(Count("id")) in Django.
    query = select(model.status, func.count()).group_by(model.status)
    counts = {status: count for status, count in await session.execute(query)}
    # The database returns only the statuses that it found, so add the others with 0.
    return {status: counts.get(status, 0) for status in statuses}


@router.get("")
async def get_stats(session: SessionDep) -> Stats:
    """Count the printers and the jobs by status, at this moment."""
    printers = await count_by_status(session, Printer, PrinterStatus)
    jobs = await count_by_status(session, PrintJob, JobStatus)
    printers_total = sum(printers.values())
    busy = printers[PrinterStatus.PRINTING]
    return Stats(
        printers_total=printers_total,
        # Without printers we would divide by zero.
        printers_busy_percent=round(100 * busy / printers_total) if printers_total else 0,
        printers=printers,
        jobs_total=sum(jobs.values()),
        jobs=jobs,
    )
