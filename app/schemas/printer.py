from datetime import datetime

from pydantic import BaseModel, ConfigDict, field_validator

from app.models import Material, PrinterStatus
from app.schemas.fields import NonNegativeInt, Str100


class PrinterCreate(BaseModel):
    """What the client sends to add a printer. The server sets id, status and created_at."""

    name: Str100
    model: Str100
    material: Material
    filament_remaining_g: NonNegativeInt = 1000


class PrinterUpdate(BaseModel):
    """What the client sends to change a printer. Only the fields that are sent will change."""

    name: Str100 | None = None
    model: Str100 | None = None
    material: Material | None = None
    filament_remaining_g: NonNegativeInt | None = None
    status: PrinterStatus | None = None

    @field_validator("*")
    @classmethod
    def reject_null(cls, value: object) -> object:
        # Runs only for fields the client sent. Leaving a field out is fine,
        # but sending null is not: these columns cannot be empty.
        if value is None:
            raise ValueError("must not be null")
        return value


class PrinterRead(BaseModel):
    """What the API returns for a printer."""

    # Lets Pydantic read the values from a SQLAlchemy object (printer.name), not only from a dict.
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    model: str
    material: Material
    filament_remaining_g: int
    status: PrinterStatus
    created_at: datetime
