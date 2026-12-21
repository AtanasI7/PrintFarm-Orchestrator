"""Tests for POST /dispatch, together with the database."""

import asyncio

from app.db.postgres import SessionLocal
from app.models import JobStatus, Printer, PrintJob
from app.services.dispatch_round import run_dispatch_round

PRINTER = {"name": "Printer-01", "model": "Prusa MK4", "material": "PLA"}
JOB = {"name": "Phone stand", "material": "PLA", "estimated_minutes": 90, "filament_g": 45}


def test_dispatch_saves_the_assignment(client):
    client.post("/printers", json=PRINTER)
    client.post("/jobs", json=JOB)

    response = client.post("/dispatch")

    assert response.status_code == 200
    assert response.json() == [{"job_id": 1, "printer_id": 1}]
    job = client.get("/jobs/1").json()
    assert job["status"] == "assigned"
    assert job["printer_id"] == 1


def test_dispatch_with_nothing_to_do(client):
    response = client.post("/dispatch")

    assert response.status_code == 200
    assert response.json() == []


def test_job_without_suitable_printer_stays_queued(client):
    client.post("/printers", json=PRINTER)
    client.post("/jobs", json=JOB | {"material": "ABS"})

    assert client.post("/dispatch").json() == []
    assert client.get("/jobs/1").json()["status"] == "queued"


def test_printer_gets_next_job_only_after_the_first_is_done(client):
    client.post("/printers", json=PRINTER)
    client.post("/jobs", json=JOB)
    client.post("/jobs", json=JOB)
    client.post("/dispatch")

    assert client.post("/dispatch").json() == []

    # The API cannot complete a job yet, so change it directly in the database.
    async def complete_first_job() -> None:
        async with SessionLocal() as session:
            job = await session.get(PrintJob, 1)
            job.status = JobStatus.COMPLETED
            await session.commit()

    client.portal.call(complete_first_job)

    assert client.post("/dispatch").json() == [{"job_id": 2, "printer_id": 1}]


def test_two_rounds_at_the_same_time_do_not_share_a_printer(client):
    client.post("/printers", json=PRINTER)
    for _ in range(5):
        client.post("/jobs", json=JOB)

    async def one_round() -> list:
        async with SessionLocal() as session:
            return await run_dispatch_round(session)

    async def five_rounds() -> list:
        # Hold the printer's row until all rounds have started, so that they really overlap.
        async with SessionLocal() as session:
            await session.get(Printer, 1, with_for_update=True)
            rounds = [asyncio.create_task(one_round()) for _ in range(5)]
            await asyncio.sleep(0.5)
            await session.rollback()
        return await asyncio.gather(*rounds)

    results = client.portal.call(five_rounds)

    assert sum(len(result) for result in results) == 1
