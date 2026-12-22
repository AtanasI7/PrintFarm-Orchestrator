from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.postgres import Base
from app.models.enums import JobStatus, Material, enum_column

if TYPE_CHECKING:  # only for the editor; avoids a circular import at runtime
    from app.models.printer import Printer


class PrintJob(Base):
    __tablename__ = "print_jobs"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(255))
    material: Mapped[Material] = mapped_column(enum_column(Material))
    estimated_minutes: Mapped[int]
    filament_g: Mapped[int]
    priority: Mapped[int] = mapped_column(default=0)
    status: Mapped[JobStatus] = mapped_column(enum_column(JobStatus), default=JobStatus.QUEUED)
    # "| None" makes a column nullable: a new job has no printer yet.
    printer_id: Mapped[int | None] = mapped_column(ForeignKey("printers.id"))
    attempts: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    printer: Mapped["Printer | None"] = relationship(back_populates="jobs")
