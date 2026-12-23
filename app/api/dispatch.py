"""Endpoints for the dispatcher: one round by hand, and the switch for the automatic one."""

from fastapi import APIRouter, Request
from pydantic import BaseModel

from app.api.params import SessionDep
from app.messaging.rabbitmq import RabbitDep
from app.services.dispatch_round import DispatchResult, run_dispatch_round

router = APIRouter(prefix="/dispatch", tags=["dispatch"])


class AutoDispatchStatus(BaseModel):
    enabled: bool


@router.post("")
async def dispatch(session: SessionDep, rabbitmq: RabbitDep) -> DispatchResult:
    """Give queued jobs to free printers, and explain why the others have to wait."""
    return await run_dispatch_round(session, rabbitmq)


@router.get("/auto")
async def get_auto_dispatch(request: Request) -> AutoDispatchStatus:
    """Is the automatic dispatch on?"""
    return AutoDispatchStatus(enabled=request.app.state.auto_dispatch)


@router.post("/auto/start")
async def start_auto_dispatch(request: Request) -> AutoDispatchStatus:
    """Turn it on: queued jobs go to free printers by themselves."""
    request.app.state.auto_dispatch = True
    return AutoDispatchStatus(enabled=True)


@router.post("/auto/stop")
async def stop_auto_dispatch(request: Request) -> AutoDispatchStatus:
    """Turn it off: jobs wait for POST /dispatch. Prints that have started continue."""
    request.app.state.auto_dispatch = False
    return AutoDispatchStatus(enabled=False)
