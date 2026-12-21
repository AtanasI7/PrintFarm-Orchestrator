"""Endpoints for print jobs."""

from collections.abc import Sequence
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.params import IdPath, Limit, Offset, SessionDep
from app.models import JobStatus, PrintJob
from app.schemas import PrintJobCreate, PrintJobRead

router = APIRouter(prefix="/jobs", tags=["jobs"])


async def get_job_or_404(session: AsyncSession, job_id: int, lock: bool = False) -> PrintJob:
    job = await session.get(PrintJob, job_id, with_for_update=lock)
    if job is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Job not found")
    return job


@router.post("", response_model=PrintJobRead, status_code=status.HTTP_201_CREATED)
async def create_job(data: PrintJobCreate, session: SessionDep) -> PrintJob:
    job = PrintJob(**data.model_dump())
    session.add(job)
    await session.commit()
    return job


@router.get("", response_model=list[PrintJobRead])
async def list_jobs(
    session: SessionDep,
    # alias: in the URL it is ?status=queued; here "status" is already the FastAPI module.
    job_status: Annotated[JobStatus | None, Query(alias="status")] = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> Sequence[PrintJob]:
    query = select(PrintJob).order_by(PrintJob.id).limit(limit).offset(offset)
    if job_status is not None:
        query = query.where(PrintJob.status == job_status)
    return (await session.scalars(query)).all()


@router.get("/{job_id}", response_model=PrintJobRead)
async def get_job(job_id: IdPath, session: SessionDep) -> PrintJob:
    return await get_job_or_404(session, job_id)


@router.post("/{job_id}/cancel", response_model=PrintJobRead)
async def cancel_job(job_id: IdPath, session: SessionDep) -> PrintJob:
    """Cancel a job that is still waiting. The job stays in the database as history."""
    # lock: the dispatcher cannot assign this job while we are cancelling it.
    job = await get_job_or_404(session, job_id, lock=True)
    if job.status != JobStatus.QUEUED:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Only queued jobs can be cancelled, this one is {job.status}"
        )
    job.status = JobStatus.CANCELLED
    await session.commit()
    return job
