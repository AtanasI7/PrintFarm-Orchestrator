from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.postgres import Base
from app.models.enums import Material, PrinterStatus, enum_column

if TYPE_CHECKING:  # only for the editor; avoids a circular import at runtime
    from app.models.print_job import PrintJob


class Printer(Base):
    __tablename__ = "printers"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100), unique=True)
    model: Mapped[str] = mapped_column(String(100))
    material: Mapped[Material] = mapped_column(enum_column(Material))
    filament_remaining_g: Mapped[int] = mapped_column(default=1000)
    status: Mapped[PrinterStatus] = mapped_column(
        enum_column(PrinterStatus), default=PrinterStatus.IDLE
    )
    # server_default: PostgreSQL fills in the time, not Python.
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    # Not a column: gives access to the printer's jobs, like related_name in Django.
    # passive_deletes="all": deleting a printer does not touch its jobs, so PostgreSQL
    # refuses the delete if there are any (like on_delete=PROTECT).
    jobs: Mapped[list["PrintJob"]] = relationship(back_populates="printer", passive_deletes="all")
