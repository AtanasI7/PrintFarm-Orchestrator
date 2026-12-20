"""Parameters that several endpoints share."""

from typing import Annotated

from fastapi import Depends, Path, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.postgres import get_session
from app.schemas.fields import MAX_INT

# An endpoint with "session: SessionDep" gets a database session from get_session.
SessionDep = Annotated[AsyncSession, Depends(get_session)]

IdPath = Annotated[int, Path(ge=1, le=MAX_INT)]

# Paging for lists: /printers?limit=10&offset=20 skips 20 rows and returns the next 10.
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=MAX_INT)]
