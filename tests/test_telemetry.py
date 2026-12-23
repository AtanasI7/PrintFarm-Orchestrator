"""Tests for GET /printers/{id}/telemetry."""

from datetime import UTC, datetime

from app.db.mongo import telemetry_collection
from app.messaging.events import Telemetry

PRINTER = {"name": "Printer-01", "model": "Prusa MK4", "material": "PLA"}


def save_measurements(client, *measurements: tuple[int, int]) -> None:
    """Write directly to MongoDB. Each measurement is (printer_id, second)."""
    documents = [
        Telemetry(
            printer_id=printer_id,
            job_id=1,
            ts=datetime(2026, 12, 23, 10, 0, second, tzinfo=UTC),
            nozzle_temp=214.6,
            bed_temp=60.2,
            progress=second,
        ).model_dump()
        for printer_id, second in measurements
    ]
    client.portal.call(telemetry_collection.insert_many, documents)


def test_returns_only_the_latest_of_this_printer(client):
    client.post("/printers", json=PRINTER)
    save_measurements(client, (1, 2), (1, 6), (1, 4), (2, 8))  # not in order, and two printers

    response = client.get("/printers/1/telemetry", params={"limit": 2})

    assert response.status_code == 200
    assert response.json() == [
        {
            "printer_id": 1,
            "job_id": 1,
            "ts": f"2026-12-23T10:00:0{second}Z",
            "nozzle_temp": 214.6,
            "bed_temp": 60.2,
            "progress": second,
        }
        for second in (6, 4)
    ]


def test_printer_that_never_printed_has_no_telemetry(client):
    client.post("/printers", json=PRINTER)

    response = client.get("/printers/1/telemetry")

    assert response.status_code == 200
    assert response.json() == []


def test_missing_printer_returns_404(client):
    assert client.get("/printers/1/telemetry").status_code == 404
