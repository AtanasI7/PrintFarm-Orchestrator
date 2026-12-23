"""Tests for the consumer, together with RabbitMQ and both databases."""

import asyncio
from datetime import datetime

import pytest
from aio_pika import Message

from app.db.mongo import telemetry_collection
from app.main import app
from app.messaging.events import (
    PrinterEvent,
    Telemetry,
    events_queue_name,
    send_event,
    send_telemetry,
    telemetry_queue_name,
)
from consumer.runner import run_consumer

PRINTER = {"name": "Printer-01", "model": "Prusa MK4", "material": "PLA"}
JOB = {"name": "Phone stand", "material": "PLA", "estimated_minutes": 90, "filament_g": 45}


@pytest.fixture
def assigned_job(client) -> None:
    """Job 1 is assigned to printer 1."""
    client.post("/printers", json=PRINTER)
    client.post("/jobs", json=JOB)
    client.post("/dispatch")


def event(event_type: str, minute: int = 0, printer_id: int = 1) -> PrinterEvent:
    return PrinterEvent(
        type=event_type,
        printer_id=printer_id,
        job_id=1,
        percent=0,
        created_at=f"2026-12-23T10:{minute:02}:00Z",
    )


def consume(client, *messages: PrinterEvent | Telemetry) -> None:
    """Put the messages in their queues and run the consumer until it has read them all."""

    async def send_and_consume() -> None:
        async with app.state.rabbitmq.channel() as channel:
            for message in messages:
                send = send_event if isinstance(message, PrinterEvent) else send_telemetry
                await send(channel, message)
        await run_consumer_until_queues_are_empty()

    client.portal.call(send_and_consume)


async def run_consumer_until_queues_are_empty() -> None:
    consumer = asyncio.create_task(run_consumer(app.state.rabbitmq))
    await asyncio.sleep(0.5)
    assert not consumer.done()  # it must keep waiting for the next message, not crash
    consumer.cancel()
    await asyncio.wait([consumer])
    async with app.state.rabbitmq.channel() as channel:
        for name in (events_queue_name(), telemetry_queue_name()):
            queue = await channel.declare_queue(name, durable=True)
            assert queue.declaration_result.message_count == 0


def get_statuses(client) -> tuple[str, str]:
    return client.get("/jobs/1").json()["status"], client.get("/printers/1").json()["status"]


def test_started_job_is_printing(client, assigned_job):
    consume(client, event("started", minute=1), event("progress", minute=2))

    assert get_statuses(client) == ("printing", "printing")
    job = client.get("/jobs/1").json()
    assert datetime.fromisoformat(job["started_at"]) == event("started", minute=1).created_at
    assert job["finished_at"] is None


def test_completed_job_frees_the_printer(client, assigned_job):
    consume(client, event("started", minute=1), event("completed", minute=5))

    assert get_statuses(client) == ("completed", "idle")
    job = client.get("/jobs/1").json()
    assert datetime.fromisoformat(job["finished_at"]) == event("completed", minute=5).created_at

    client.post("/jobs", json=JOB)
    assert client.post("/dispatch").json()["assigned"] == [{"job_id": 2, "printer_id": 1}]


def test_failed_job_goes_back_to_the_queue(client, assigned_job):
    consume(client, event("started", minute=1), event("failed", minute=3))

    assert get_statuses(client) == ("queued", "error")
    job = client.get("/jobs/1").json()
    assert job["attempts"] == 1
    for field in ("printer_id", "assigned_at", "started_at", "finished_at"):
        assert job[field] is None


def test_printer_gets_no_jobs_until_it_is_repaired(client, assigned_job):
    consume(client, event("started"), event("failed"))

    assert client.post("/dispatch").json()["assigned"] == []
    client.patch("/printers/1", json={"status": "idle"})
    assert client.post("/dispatch").json()["assigned"] == [{"job_id": 1, "printer_id": 1}]


def test_job_fails_for_good_after_three_attempts(client, assigned_job):
    for attempt in (1, 2, 3):
        consume(client, event("started"), event("failed"))
        assert client.get("/jobs/1").json()["attempts"] == attempt
        client.patch("/printers/1", json={"status": "idle"})
        client.post("/dispatch")  # after the third attempt there is nothing to dispatch

    job = client.get("/jobs/1").json()
    assert job["status"] == "failed"
    assert job["finished_at"] is not None


def test_job_can_succeed_on_the_second_attempt(client, assigned_job):
    consume(client, event("started"), event("failed"))
    client.patch("/printers/1", json={"status": "idle"})
    client.post("/dispatch")

    consume(client, event("started"), event("completed"))

    assert get_statuses(client) == ("completed", "idle")
    assert client.get("/jobs/1").json()["attempts"] == 2


def test_print_that_starts_again_is_the_same_attempt(client, assigned_job):
    consume(client, event("started", minute=1), event("started", minute=4))

    assert client.get("/jobs/1").json()["attempts"] == 1


def test_same_events_again_change_nothing(client, assigned_job):
    consume(client, event("started", minute=1), event("completed", minute=5))
    before = client.get("/jobs/1").json()

    consume(client, event("started", minute=7), event("completed", minute=9))

    assert client.get("/jobs/1").json() == before
    assert get_statuses(client) == ("completed", "idle")


def test_event_from_another_printer_is_skipped(client, assigned_job):
    consume(client, event("started", printer_id=2))

    assert get_statuses(client) == ("assigned", "idle")


def test_offline_printer_stays_offline_after_the_print(client, assigned_job):
    consume(client, event("started"))
    client.patch("/printers/1", json={"status": "offline"})

    consume(client, event("completed"))

    assert get_statuses(client) == ("completed", "offline")


def test_unreadable_message_does_not_stop_the_consumer(client, assigned_job):
    async def send_garbage() -> None:
        async with app.state.rabbitmq.channel() as channel:
            await channel.declare_queue(events_queue_name(), durable=True)
            await channel.default_exchange.publish(
                Message(b"not json"), routing_key=events_queue_name()
            )

    client.portal.call(send_garbage)
    consume(client, event("started"))

    assert get_statuses(client) == ("printing", "printing")


def test_telemetry_is_saved_once_in_mongodb(client):
    measurement = Telemetry(
        printer_id=1,
        job_id=1,
        ts="2026-12-23T10:00:02Z",
        nozzle_temp=214.6,
        bed_temp=60.2,
        progress=5,
    )
    later = measurement.model_copy(update={"ts": datetime(2026, 12, 23, 10, 0, 4), "progress": 10})

    consume(client, measurement, measurement, later)  # the first one comes twice

    async def read_documents() -> list[dict]:
        return await telemetry_collection.find({}, {"_id": False}).sort("ts").to_list()

    # MongoDB returns the time in UTC, but without a time zone.
    assert client.portal.call(read_documents) == [
        measurement.model_dump() | {"ts": datetime(2026, 12, 23, 10, 0, 2)},
        later.model_dump(),
    ]
