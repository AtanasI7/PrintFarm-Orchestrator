"""Allowed values for the status and material columns."""

from enum import StrEnum

from sqlalchemy import Enum


class Material(StrEnum):
    PLA = "PLA"
    PETG = "PETG"
    ABS = "ABS"


class PrinterStatus(StrEnum):
    IDLE = "idle"
    PRINTING = "printing"
    ERROR = "error"
    OFFLINE = "offline"


class JobStatus(StrEnum):
    QUEUED = "queued"
    ASSIGNED = "assigned"
    PRINTING = "printing"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


def enum_column(enum_class: type[StrEnum]) -> Enum:
    """Store the enum value ("idle") as plain text, like CharField(choices=...) in Django."""
    return Enum(
        enum_class,
        native_enum=False,
        length=20,
        values_callable=lambda members: [member.value for member in members],
    )
