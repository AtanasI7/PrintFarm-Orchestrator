from typing import Annotated

from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api import dispatch, print_jobs, printers
from app.config import settings
from app.db.postgres import get_session

app = FastAPI(title=settings.app_name)
app.include_router(printers.router)
app.include_router(print_jobs.router)
app.include_router(dispatch.router)


@app.get("/health")
def health() -> dict[str, str]:
    """Simple check that the API process is up."""
    return {"status": "ok"}


@app.get("/health/db")
async def health_db(session: Annotated[AsyncSession, Depends(get_session)]) -> dict[str, str]:
    """Check that the API can reach PostgreSQL."""
    await session.execute(text("SELECT 1"))
    return {"database": "ok"}
