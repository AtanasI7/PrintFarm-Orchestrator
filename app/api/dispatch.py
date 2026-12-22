"""Endpoint that starts the dispatcher by hand."""

from fastapi import APIRouter

from app.api.params import SessionDep
from app.messaging.rabbitmq import RabbitDep
from app.services.dispatch_round import DispatchResult, run_dispatch_round

router = APIRouter(prefix="/dispatch", tags=["dispatch"])


@router.post("")
async def dispatch(session: SessionDep, rabbitmq: RabbitDep) -> DispatchResult:
    """Give queued jobs to free printers, and explain why the others have to wait."""
    return await run_dispatch_round(session, rabbitmq)
