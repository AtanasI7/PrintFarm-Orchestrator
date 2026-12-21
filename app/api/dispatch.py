"""Endpoint that starts the dispatcher by hand."""

from fastapi import APIRouter

from app.api.params import SessionDep
from app.services.dispatch_round import run_dispatch_round
from app.services.dispatcher import Assignment

router = APIRouter(prefix="/dispatch", tags=["dispatch"])


@router.post("")
async def dispatch(session: SessionDep) -> list[Assignment]:
    """Give waiting jobs to free printers. Returns only the new assignments."""
    return await run_dispatch_round(session)
