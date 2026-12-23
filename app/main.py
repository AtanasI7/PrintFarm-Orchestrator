import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import dispatch, print_jobs, printers, stats
from app.config import settings
from app.db.postgres import get_session
from app.messaging.rabbitmq import RabbitDep, connect_rabbitmq
from app.services.auto_dispatch import run_auto_dispatch

# Show our own INFO messages too, next to those of uvicorn.
logging.basicConfig(level=logging.INFO, format="%(levelname)s:     %(message)s")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Before yield: runs once when the API starts. After yield: once when it stops."""
    async with await connect_rabbitmq() as connection:  # closes the connection at the end
        app.state.rabbitmq = connection
        app.state.auto_dispatch = False  # off until POST /dispatch/auto/start
        auto_dispatch = asyncio.create_task(run_auto_dispatch(app))
        yield
        auto_dispatch.cancel()


app = FastAPI(title=settings.app_name, lifespan=lifespan)
app.include_router(printers.router)
app.include_router(print_jobs.router)
app.include_router(dispatch.router)
app.include_router(stats.router)


@app.get("/health")
def health() -> dict[str, str]:
    """Simple check that the API process is up."""
    return {"status": "ok"}


@app.get("/health/db")
async def health_db(session: Annotated[AsyncSession, Depends(get_session)]) -> dict[str, str]:
    """Check that the API can reach PostgreSQL."""
    await session.execute(text("SELECT 1"))
    return {"database": "ok"}


@app.get("/health/rabbitmq")
async def health_rabbitmq(rabbitmq: RabbitDep) -> dict[str, str]:
    """Check that the API can reach RabbitMQ."""
    try:
        # A channel is a light "line" inside the connection. If one opens, RabbitMQ answers.
        async with asyncio.timeout(3), rabbitmq.channel():
            return {"rabbitmq": "ok"}
    except Exception as error:  # whatever went wrong, the answer is the same: not available
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "RabbitMQ is not available"
        ) from error
