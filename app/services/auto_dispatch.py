"""Automatic dispatch: does the same as POST /dispatch, again and again, while it is on."""

import asyncio
import logging

from fastapi import FastAPI

from app.config import settings
from app.db.postgres import SessionLocal
from app.services.dispatch_round import run_dispatch_round

logger = logging.getLogger(__name__)


async def run_auto_dispatch(app: FastAPI) -> None:
    """Runs as long as the API runs. The switch is app.state.auto_dispatch."""
    while True:
        if app.state.auto_dispatch:
            try:
                async with SessionLocal() as session:
                    result = await run_dispatch_round(session, app.state.rabbitmq)
                for assignment in result.assigned:
                    logger.info(
                        "Auto dispatch: job %s goes to printer %s",
                        assignment.job_id,
                        assignment.printer_id,
                    )
            except Exception:  # for example, the database is down: the next round tries again
                logger.exception("Auto dispatch round failed")
        await asyncio.sleep(settings.auto_dispatch_seconds)
