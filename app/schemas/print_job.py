from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models import JobStatus, Material
from app.schemas.fields import NonNegativeInt, PositiveInt, Str255


class PrintJobCreate(BaseModel):
    """What the client sends to add a job. The server sets the status, printer and times."""

    name: Str255
    material: Material
    estimated_minutes: PositiveInt
    filament_g: PositiveInt
    priority: NonNegativeInt = 0


class PrintJobRead(BaseModel):
    """What the API returns for a job."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    material: Material
    estimated_minutes: int
    filament_g: int
    priority: int
    status: JobStatus
    printer_id: int | None
    attempts: int
    created_at: datetime
    assigned_at: datetime | None
    started_at: datetime | None
    finished_at: datetime | None
