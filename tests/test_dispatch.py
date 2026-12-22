"""Tests for POST /dispatch, together with the database."""

import asyncio
import json

from app.db.postgres import SessionLocal
from app.main import app
from app.messaging.commands import printer_queue_name
from app.messaging.rabbitmq import get_rabbitmq
from app.models import JobStatus, Printer, PrintJob
from app.services.dispatch_round import DispatchResult, run_dispatch_round

PRINTER = {"name": "Printer-01", "model": "Prusa MK4", "material": "PLA"}
JOB = {"name": "Phone stand", "material": "PLA", "estimated_minutes": 90, "filament_g": 45}


def test_dispatch_saves_the_assignment(client):
    client.post("/printers", json=PRINTER)
    client.post("/jobs", json=JOB)

    response = client.post("/dispatch")

    assert response.status_code == 200
    assert response.json() == {
        "message": "Assigned 1 of 1 queued jobs",
        "assigned": [{"job_id": 1, "printer_id": 1}],
        "unassigned": [],
    }
    job = client.get("/jobs/1").json()
    assert job["status"] == "assigned"
    assert job["printer_id"] == 1
    assert job["assigned_at"] is not None
    assert job["started_at"] is None  # assigned, but not printing yet


def test_dispatch_sends_the_job_to_the_printer_queue(client):
    client.post("/printers", json=PRINTER)
    client.post("/jobs", json=JOB)

    client.post("/dispatch")

    async def read_message() -> bytes:
        async with app.state.rabbitmq.channel() as channel:
            queue = await channel.get_queue(printer_queue_name(1))
            message = await queue.get(no_ack=True)
            return message.body

    assert json.loads(client.portal.call(read_message)) == {
        "id": 1,
        "name": "Phone stand",
        "estimated_minutes": 90,
        "filament_g": 45,
    }


def test_job_goes_back_to_the_queue_if_rabbitmq_is_down(client):
    class BrokenRabbitMQ:
        def channel(self):
            raise ConnectionError("RabbitMQ is down")

    client.post("/printers", json=PRINTER)
    client.post("/jobs", json=JOB)

    app.dependency_overrides[get_rabbitmq] = BrokenRabbitMQ
    try:
        response = client.post("/dispatch")
    finally:
        app.dependency_overrides.clear()

    assert response.json() == {
        "message": "Assigned 0 of 1 queued jobs",
        "assigned": [],
        "unassigned": [
            {"job_id": 1, "reason": "Could not send the job to the printer, try again later"}
        ],
    }
    job = client.get("/jobs/1").json()
    assert job["status"] == "queued"
    assert job["printer_id"] is None
    assert job["assigned_at"] is None


def test_dispatch_without_jobs_says_so(client):
    response = client.post("/dispatch")

    assert response.status_code == 200
    assert response.json() == {
        "message": "There are no queued jobs to dispatch",
        "assigned": [],
        "unassigned": [],
    }


def test_job_without_suitable_printer_stays_queued(client):
    client.post("/printers", json=PRINTER)
    client.post("/jobs", json=JOB | {"material": "ABS"})

    assert client.post("/dispatch").json() == {
        "message": "Assigned 0 of 1 queued jobs",
        "assigned": [],
        "unassigned": [{"job_id": 1, "reason": "There is no printer with ABS"}],
    }
    job = client.get("/jobs/1").json()
    assert job["status"] == "queued"
    assert job["assigned_at"] is None


def test_printer_gets_next_job_only_after_the_first_is_done(client):
    client.post("/printers", json=PRINTER)
    client.post("/jobs", json=JOB)
    client.post("/jobs", json=JOB)

    first = client.post("/dispatch").json()
    second = client.post("/dispatch").json()

    reason = "All printers with PLA are busy or not available"
    assert first["assigned"] == [{"job_id": 1, "printer_id": 1}]
    assert first["unassigned"] == [{"job_id": 2, "reason": reason}]
    assert second["assigned"] == []
    assert second["unassigned"] == [{"job_id": 2, "reason": reason}]

    # The API cannot complete a job yet, so change it directly in the database.
    async def complete_first_job() -> None:
        async with SessionLocal() as session:
            job = await session.get(PrintJob, 1)
            job.status = JobStatus.COMPLETED
            await session.commit()

    client.portal.call(complete_first_job)

    assert client.post("/dispatch").json()["assigned"] == [{"job_id": 2, "printer_id": 1}]


def test_two_rounds_at_the_same_time_do_not_share_a_printer(client):
    client.post("/printers", json=PRINTER)
    for _ in range(5):
        client.post("/jobs", json=JOB)

    async def one_round() -> DispatchResult:
        async with SessionLocal() as session:
            return await run_dispatch_round(session, app.state.rabbitmq)

    async def five_rounds() -> list[DispatchResult]:
        # Hold the printer's row until all rounds have started, so that they really overlap.
        async with SessionLocal() as session:
            await session.get(Printer, 1, with_for_update=True)
            rounds = [asyncio.create_task(one_round()) for _ in range(5)]
            await asyncio.sleep(0.5)
            await session.rollback()
        return await asyncio.gather(*rounds)

    results = client.portal.call(five_rounds)

    assert sum(len(result.assigned) for result in results) == 1
