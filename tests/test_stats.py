"""Tests for GET /stats."""

from app.db.postgres import SessionLocal
from app.models import JobStatus, Material, Printer, PrinterStatus, PrintJob


def test_stats_without_data_are_zeros(client):
    response = client.get("/stats")

    assert response.status_code == 200
    assert response.json() == {
        "printers_total": 0,
        "printers_busy_percent": 0,
        "printers": {"idle": 0, "printing": 0, "error": 0, "offline": 0},
        "jobs_total": 0,
        "jobs": {
            "queued": 0,
            "assigned": 0,
            "printing": 0,
            "completed": 0,
            "failed": 0,
            "cancelled": 0,
        },
    }


def test_stats_count_printers_and_jobs_by_status(client):
    printers = [PrinterStatus.PRINTING, PrinterStatus.IDLE, PrinterStatus.ERROR]
    jobs = [JobStatus.COMPLETED, JobStatus.COMPLETED, JobStatus.FAILED, JobStatus.QUEUED]

    # The API cannot create a completed job, so write directly to the database.
    async def add_rows() -> None:
        async with SessionLocal() as session:
            for number, status in enumerate(printers):
                session.add(
                    Printer(name=f"P{number}", model="MK4", material=Material.PLA, status=status)
                )
            for status in jobs:
                session.add(
                    PrintJob(
                        name="Stand",
                        material=Material.PLA,
                        estimated_minutes=1,
                        filament_g=1,
                        status=status,
                    )
                )
            await session.commit()

    client.portal.call(add_rows)

    stats = client.get("/stats").json()

    assert stats["printers_total"] == 3
    assert stats["printers_busy_percent"] == 33
    assert stats["printers"] == {"idle": 1, "printing": 1, "error": 1, "offline": 0}
    assert stats["jobs_total"] == 4
    assert stats["jobs"] == {
        "queued": 1,
        "assigned": 0,
        "printing": 0,
        "completed": 2,
        "failed": 1,
        "cancelled": 0,
    }
