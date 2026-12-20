from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.models import Material, Printer, PrinterStatus
from app.schemas import PrinterCreate, PrinterRead, PrinterUpdate, PrintJobCreate

PRINTER = {"name": "Printer-01", "model": "Prusa MK4", "material": "PLA"}
JOB = {"name": "Phone stand", "material": "PLA", "estimated_minutes": 90, "filament_g": 45}


def test_create_schemas_fill_in_defaults():
    assert PrinterCreate(**PRINTER).filament_remaining_g == 1000
    assert PrintJobCreate(**JOB).priority == 0


@pytest.mark.parametrize(
    "change", [{"name": "  "}, {"material": "WOOD"}, {"filament_remaining_g": -1}]
)
def test_printer_create_rejects_bad_data(change):
    with pytest.raises(ValidationError):
        PrinterCreate(**PRINTER | change)


@pytest.mark.parametrize(
    "change", [{"estimated_minutes": 0}, {"filament_g": "a lot"}, {"priority": -1}]
)
def test_job_create_rejects_bad_data(change):
    with pytest.raises(ValidationError):
        PrintJobCreate(**JOB | change)


def test_printer_update_keeps_only_sent_fields():
    update = PrinterUpdate(status="offline")

    assert update.model_dump(exclude_unset=True) == {"status": PrinterStatus.OFFLINE}


def test_printer_update_rejects_null():
    with pytest.raises(ValidationError):
        PrinterUpdate(name=None)


def test_printer_read_accepts_a_database_object():
    printer = Printer(
        id=1,
        name="Printer-01",
        model="Prusa MK4",
        material=Material.PLA,
        filament_remaining_g=1000,
        status=PrinterStatus.IDLE,
        created_at=datetime.now(UTC),
    )

    assert PrinterRead.model_validate(printer).name == "Printer-01"
