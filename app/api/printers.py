"""Endpoints for printers. A router is like urls.py and views.py in Django, in one place."""

from collections.abc import Sequence

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.params import IdPath, Limit, Offset, SessionDep
from app.db.mongo import telemetry_collection
from app.messaging.events import Telemetry
from app.models import Printer
from app.schemas import PrinterCreate, PrinterRead, PrinterUpdate

router = APIRouter(prefix="/printers", tags=["printers"])


async def get_printer_or_404(session: AsyncSession, printer_id: int) -> Printer:
    printer = await session.get(Printer, printer_id)
    if printer is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Printer not found")
    return printer


async def commit_or_409(session: AsyncSession, message: str) -> None:
    """Save the changes. If the database refuses them because of a rule, return 409 Conflict."""
    try:
        await session.commit()
    except IntegrityError as error:
        raise HTTPException(status.HTTP_409_CONFLICT, message) from error


# response_model: FastAPI turns the returned database object into this schema, then into JSON.
@router.post("", response_model=PrinterRead, status_code=status.HTTP_201_CREATED)
async def create_printer(data: PrinterCreate, session: SessionDep) -> Printer:
    printer = Printer(**data.model_dump())
    session.add(printer)
    await commit_or_409(session, "A printer with this name already exists")
    return printer


@router.get("", response_model=list[PrinterRead])
async def list_printers(
    session: SessionDep, limit: Limit = 50, offset: Offset = 0
) -> Sequence[Printer]:
    query = select(Printer).order_by(Printer.id).limit(limit).offset(offset)
    return (await session.scalars(query)).all()


@router.get("/{printer_id}", response_model=PrinterRead)
async def get_printer(printer_id: IdPath, session: SessionDep) -> Printer:
    return await get_printer_or_404(session, printer_id)


@router.get("/{printer_id}/telemetry", response_model=list[Telemetry])
async def get_telemetry(printer_id: IdPath, session: SessionDep, limit: Limit = 50) -> list[dict]:
    """The latest measurements of a printer, the newest first. Empty if it has never printed."""
    await get_printer_or_404(session, printer_id)  # the printers are in PostgreSQL
    # -1 = from the newest to the oldest, like order_by("-ts") in Django.
    query = telemetry_collection.find({"printer_id": printer_id}).sort("ts", -1).limit(limit)
    return await query.to_list()


@router.patch("/{printer_id}", response_model=PrinterRead)
async def update_printer(printer_id: IdPath, data: PrinterUpdate, session: SessionDep) -> Printer:
    printer = await get_printer_or_404(session, printer_id)
    # exclude_unset: only the fields the client really sent.
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(printer, field, value)
    await commit_or_409(session, "A printer with this name already exists")
    return printer


@router.delete("/{printer_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_printer(printer_id: IdPath, session: SessionDep) -> None:
    printer = await get_printer_or_404(session, printer_id)
    await session.delete(printer)
    await commit_or_409(session, "The printer has jobs and cannot be deleted")
